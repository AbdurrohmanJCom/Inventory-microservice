from __future__ import annotations
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload

from app.db.sessions import get_async_session
from app.models.models import (
    Campus, RoomType, EquipmentCategory, EquipmentStatus, Vendor,
    Building, Room, Equipment, EquipmentLocationHistory, MaintenanceTicket,
)
from app.schemas.schemas import (
    BuildingOut, BuildingIn, RoomOut, RoomIn,
    EquipmentOut, EquipmentIn, EquipmentWithBuildingOut,
    MoveEquipmentIn, MaintenanceTicketIn,
)

router = APIRouter()

# ---------- Buildings ----------
@router.post("/buildings", response_model=BuildingOut, status_code=201)
async def create_building(payload: BuildingIn, session: AsyncSession = Depends(get_async_session)):
    b = Building(name=payload.name, campus_id=payload.campus_id, floors=payload.floors)
    session.add(b); await session.commit(); await session.refresh(b)
    await session.refresh(b, attribute_names=["campus"])
    return b

@router.get("/buildings", response_model=List[BuildingOut])
async def list_buildings(session: AsyncSession = Depends(get_async_session)):
    q = select(Building).options(selectinload(Building.campus)).order_by(Building.name)
    return (await session.execute(q)).scalars().all()


# ---------- Rooms ----------
@router.post("/rooms", response_model=RoomOut, status_code=201)
async def create_room(payload: RoomIn, session: AsyncSession = Depends(get_async_session)):
    if not await session.get(Building, payload.building_id):
        raise HTTPException(400, "Building does not exist")
    r = Room(
        building_id=payload.building_id, name=payload.name, floor=payload.floor,
        type_id=payload.type_id, capacity=payload.capacity, custodian_name=payload.custodian_name,
    )
    session.add(r); await session.commit(); await session.refresh(r)
    await session.refresh(r, attribute_names=["type"])
    return r

@router.get("/rooms", response_model=List[RoomOut])
async def list_rooms(
    building_id: Optional[int] = Query(None),
    session: AsyncSession = Depends(get_async_session),
):
    q = select(Room).options(selectinload(Room.type))
    if building_id is not None:
        q = q.where(Room.building_id == building_id)
    q = q.order_by(Room.name)
    return (await session.execute(q)).scalars().all()


# ---------- Equipment ----------
@router.post("/equipment", response_model=EquipmentOut, status_code=201)
async def create_equipment(payload: EquipmentIn, session: AsyncSession = Depends(get_async_session)):
    if payload.room_id and not await session.get(Room, payload.room_id):
        raise HTTPException(400, "Room does not exist")
    if not await session.get(EquipmentStatus, payload.status_id):
        raise HTTPException(400, "Status does not exist")

    e = Equipment(**payload.model_dump())
    session.add(e); await session.commit(); await session.refresh(e)
    await session.refresh(e, attribute_names=["category", "status", "vendor", "room"])
    return e

@router.get("/equipment", response_model=List[EquipmentWithBuildingOut])
async def list_equipment(
    building_id: Optional[int] = Query(None),
    room_id: Optional[int] = Query(None),
    status_code: Optional[str] = Query(None, description="Фильтр по коду статуса (IN_USE, REPAIR, ...)"),
    search: Optional[str] = Query(None, description="Поиск по имени/инв.номеру/серийному"),
    session: AsyncSession = Depends(get_async_session),
):
    q = (
        select(Equipment)
        .options(
            joinedload(Equipment.room).joinedload(Room.building),
            selectinload(Equipment.category),
            selectinload(Equipment.status),
            selectinload(Equipment.vendor),
        )
        .order_by(Equipment.name)
    )
    if room_id is not None:
        q = q.where(Equipment.room_id == room_id)
    if building_id is not None:
        # фильтр по зданию через присоединённые опции
        q = q.where(Equipment.room_id.is_not(None)).where(Room.building_id == building_id)
    if status_code is not None:
        sub = select(EquipmentStatus.id).where(EquipmentStatus.code == status_code)
        q = q.where(Equipment.status_id.in_(sub))
    if search:
        like = f"%{search}%"
        q = q.where(
            or_(
                Equipment.name.ilike(like),
                Equipment.inventory_tag.ilike(like),
                Equipment.serial_no.ilike(like),
            )
        )

    items = (await session.execute(q)).scalars().all()

    out: List[EquipmentWithBuildingOut] = []
    for e in items:
        b = e.room.building if e.room else None
        out.append(EquipmentWithBuildingOut.model_validate(
            {**EquipmentOut.model_validate(e).model_dump(), "building": b}
        ))
    return out

@router.post("/equipment/move", status_code=204)
async def move_equipment(payload: MoveEquipmentIn, session: AsyncSession = Depends(get_async_session)):
    e = await session.get(Equipment, payload.equipment_id)
    if not e:
        raise HTTPException(404, "Equipment not found")
    to_room = await session.get(Room, payload.to_room_id)
    if not to_room:
        raise HTTPException(400, "Target room does not exist")

    hist = EquipmentLocationHistory(
        equipment_id=e.id, from_room_id=e.room_id, to_room_id=to_room.id,
        moved_by_name=payload.moved_by_name,
    )
    e.room_id = to_room.id
    session.add(hist)
    await session.commit()
    return None


# ---------- Tickets ----------
@router.post("/tickets", status_code=201)
async def create_ticket(payload: MaintenanceTicketIn, session: AsyncSession = Depends(get_async_session)):
    if not await session.get(Equipment, payload.equipment_id):
        raise HTTPException(400, "Equipment does not exist")
    t = MaintenanceTicket(
        equipment_id=payload.equipment_id, room_id=payload.room_id,
        title=payload.title, description=payload.description, priority=payload.priority,
        requester_name=payload.requester_name, assignee_name=payload.assignee_name,
    )
    session.add(t); await session.commit(); await session.refresh(t)
    return {"id": t.id, "status": t.status}

@router.get("/tickets/open")
async def list_open_tickets(session: AsyncSession = Depends(get_async_session)):
    q = select(MaintenanceTicket).where(MaintenanceTicket.status.in_(("OPEN", "IN_PROGRESS"))).order_by(
        MaintenanceTicket.priority.desc(), MaintenanceTicket.created_at.desc()
    )
    rows = (await session.execute(q)).scalars().all()
    return [
        {
            "id": t.id, "title": t.title, "status": t.status, "priority": t.priority,
            "equipment_id": t.equipment_id, "room_id": t.room_id, "created_at": t.created_at,
        }
        for t in rows
    ]
