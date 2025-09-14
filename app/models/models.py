from __future__ import annotations
from typing import List, Optional
from datetime import datetime, date
from sqlalchemy import (
    Integer, String, ForeignKey, UniqueConstraint, Text, Date, DateTime,
    Boolean, Numeric, Index
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.sessions import Base


# ===== Общий миксин =====
class TimeStampedMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow,
                                                 onupdate=datetime.utcnow, nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


# ===== Справочники =====
class Campus(Base, TimeStampedMixin):
    __tablename__ = "campuses"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    address: Mapped[Optional[str]] = mapped_column(String(255))
    latitude: Mapped[Optional[str]] = mapped_column(String(32))
    longitude: Mapped[Optional[str]] = mapped_column(String(32))
    buildings: Mapped[list["Building"]] = relationship(back_populates="campus")


class RoomType(Base):
    __tablename__ = "room_types"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)  # Аудитория, Лаба, Склад, Кабинет


class EquipmentCategory(Base):
    __tablename__ = "equipment_categories"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    parent_id: Mapped[Optional[int]] = mapped_column(ForeignKey("equipment_categories.id"))
    parent: Mapped[Optional["EquipmentCategory"]] = relationship(remote_side="EquipmentCategory.id")


class EquipmentStatus(Base):
    __tablename__ = "equipment_statuses"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)  # IN_USE, IN_STOCK, REPAIR, WRITTEN_OFF
    title = mapped_column(String(100), unique=True, index=True)   # ← добавь unique=True


class Vendor(Base):
    __tablename__ = "vendors"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(150), unique=True, index=True)
    contact: Mapped[Optional[str]] = mapped_column(String(150))


# ===== Иерархия =====
class Building(Base, TimeStampedMixin):
    __tablename__ = "buildings"
    __table_args__ = (UniqueConstraint("campus_id", "name", name="uq_buildings_campus_name"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    campus_id: Mapped[int] = mapped_column(
        ForeignKey("campuses.id"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(100), index=True)  # A, B, C, D, Общежитие
    floors: Mapped[Optional[int]] = mapped_column(Integer)

    campus: Mapped["Campus"] = relationship(back_populates="buildings")
    rooms: Mapped[List["Room"]] = relationship(back_populates="building", cascade="all,delete-orphan")


class Room(Base, TimeStampedMixin):
    __tablename__ = "rooms"
    __table_args__ = (
        UniqueConstraint("building_id", "name", name="uq_rooms_building_name"),
        Index("ix_rooms_building_floor", "building_id", "floor"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    building_id: Mapped[int] = mapped_column(ForeignKey("buildings.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(100), index=True)  # 101, 201, Lab-3 …
    floor: Mapped[Optional[int]] = mapped_column(Integer)
    type_id: Mapped[Optional[int]] = mapped_column(ForeignKey("room_types.id"))
    capacity: Mapped[Optional[int]] = mapped_column(Integer)
    qr_code: Mapped[Optional[str]] = mapped_column(String(64))

    building: Mapped[Building] = relationship(back_populates="rooms")
    type: Mapped[Optional[RoomType]] = relationship()
    equipment: Mapped[List["Equipment"]] = relationship(back_populates="room")

    # вместо FK на Person
    custodian_name: Mapped[Optional[str]] = mapped_column(String(150))  # ответственный (текст)


# ===== Инвентарь =====
class Equipment(Base, TimeStampedMixin):
    __tablename__ = "equipment"
    __table_args__ = (
        UniqueConstraint("inventory_tag", name="uq_equipment_inventory_tag"),
        UniqueConstraint("serial_no", name="uq_equipment_serial_no"),
        Index("ix_equipment_room_status", "room_id", "status_id"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(150), index=True)
    category_id: Mapped[Optional[int]] = mapped_column(ForeignKey("equipment_categories.id"))
    status_id: Mapped[int] = mapped_column(ForeignKey("equipment_statuses.id"))
    room_id: Mapped[Optional[int]] = mapped_column(ForeignKey("rooms.id", ondelete="SET NULL"))

    inventory_tag: Mapped[str] = mapped_column(String(64))      # инв. номер/QR
    serial_no: Mapped[Optional[str]] = mapped_column(String(128))
    purchase_date: Mapped[Optional[date]] = mapped_column(Date)
    price: Mapped[Optional[Numeric]] = mapped_column(Numeric(12, 2))
    warranty_until: Mapped[Optional[date]] = mapped_column(Date)
    depreciation_rate: Mapped[Optional[Numeric]] = mapped_column(Numeric(5, 2))
    vendor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("vendors.id"))

    category: Mapped[Optional[EquipmentCategory]] = relationship()
    status: Mapped[EquipmentStatus] = relationship()
    room: Mapped[Optional[Room]] = relationship(back_populates="equipment")
    vendor: Mapped[Optional[Vendor]] = relationship()

    location_history: Mapped[List["EquipmentLocationHistory"]] = relationship(
        back_populates="equipment", cascade="all,delete-orphan"
    )


class EquipmentLocationHistory(Base):
    __tablename__ = "equipment_location_history"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id", ondelete="CASCADE"))
    from_room_id: Mapped[Optional[int]] = mapped_column(ForeignKey("rooms.id"))
    to_room_id: Mapped[Optional[int]] = mapped_column(ForeignKey("rooms.id"))
    moved_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    # вместо FK на Person
    moved_by_name: Mapped[Optional[str]] = mapped_column(String(150))

    equipment: Mapped[Equipment] = relationship(back_populates="location_history")


# ===== Обслуживание =====
class MaintenanceTicket(Base, TimeStampedMixin):
    __tablename__ = "maintenance_tickets"
    __table_args__ = (Index("ix_tickets_status_priority", "status", "priority"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id", ondelete="CASCADE"))
    room_id: Mapped[Optional[int]] = mapped_column(ForeignKey("rooms.id"))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="OPEN")       # OPEN, IN_PROGRESS, DONE, CANCELED
    priority: Mapped[str] = mapped_column(String(16), default="NORMAL")   # LOW, NORMAL, HIGH, URGENT
    scheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    # вместо FK на Person
    requester_name: Mapped[Optional[str]] = mapped_column(String(150))
    assignee_name: Mapped[Optional[str]] = mapped_column(String(150))
