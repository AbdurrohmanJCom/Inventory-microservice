from __future__ import annotations
from typing import Optional, List
from datetime import date
from pydantic import BaseModel, Field

# ===== базовые =====
class CampusOut(BaseModel):
    id: int; name: str
    address: Optional[str] = None
    latitude: Optional[str] = None
    longitude: Optional[str] = None
    class Config: from_attributes = True

class RoomTypeOut(BaseModel):
    id: int; name: str
    class Config: from_attributes = True

class EquipmentCategoryOut(BaseModel):
    id: int; name: str; parent_id: Optional[int] = None
    class Config: from_attributes = True

class EquipmentStatusOut(BaseModel):
    id: int; code: str; title: str
    class Config: from_attributes = True

class VendorOut(BaseModel):
    id: int; name: str; contact: Optional[str] = None
    class Config: from_attributes = True


# ===== core =====
class BuildingOut(BaseModel):
    id: int; name: str; floors: Optional[int] = None
    campus: Optional[CampusOut] = None
    class Config: from_attributes = True

class RoomOut(BaseModel):
    id: int; name: str; floor: Optional[int] = None
    capacity: Optional[int] = None; qr_code: Optional[str] = None
    building_id: int
    type: Optional[RoomTypeOut] = None
    custodian_name: Optional[str] = None
    class Config: from_attributes = True

class EquipmentOut(BaseModel):
    id: int; name: str; inventory_tag: str
    serial_no: Optional[str] = None
    purchase_date: Optional[date] = None
    price: Optional[float] = None
    warranty_until: Optional[date] = None
    depreciation_rate: Optional[float] = None
    category: Optional[EquipmentCategoryOut] = None
    status: EquipmentStatusOut
    vendor: Optional[VendorOut] = None
    room: Optional[RoomOut] = None
    class Config: from_attributes = True

class EquipmentWithBuildingOut(EquipmentOut):
    building: Optional[BuildingOut] = None


# ===== входные =====
class BuildingIn(BaseModel):
    name: str = Field(min_length=1)
    campus_id: Optional[int] = None
    floors: Optional[int] = None

class RoomIn(BaseModel):
    building_id: int
    name: str
    floor: Optional[int] = None
    type_id: Optional[int] = None
    capacity: Optional[int] = None
    custodian_name: Optional[str] = None

class EquipmentIn(BaseModel):
    name: str
    category_id: Optional[int] = None
    status_id: int
    room_id: Optional[int] = None
    inventory_tag: str
    serial_no: Optional[str] = None
    purchase_date: Optional[date] = None
    price: Optional[float] = None
    warranty_until: Optional[date] = None
    depreciation_rate: Optional[float] = None
    vendor_id: Optional[int] = None

class MoveEquipmentIn(BaseModel):
    equipment_id: int
    to_room_id: int
    moved_by_name: Optional[str] = None

class MaintenanceTicketIn(BaseModel):
    equipment_id: int
    room_id: Optional[int] = None
    title: str
    description: Optional[str] = None
    priority: str = "NORMAL"
    requester_name: Optional[str] = None
    assignee_name: Optional[str] = None
