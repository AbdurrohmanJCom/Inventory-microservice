# app/services/seed.py
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Iterable, Mapping, Sequence

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy import select, func

# ===== Импорт моделей (оставь, как у тебя) =====
from app.models.models import (
    Campus,
    Building,
    Room,
    RoomType,
    EquipmentCategory,
    EquipmentStatus,
    Vendor,
    Equipment,
)

# ============================================================
# =============== ВСПОМОГАТЕЛЬНЫЕ ХЕЛПЕРЫ ====================
# ============================================================

def _cols(model) -> dict[str, object]:
    """Словарь key->Column для модели."""
    return {c.key: c for c in model.__table__.columns}

def _has_col(model, key: str) -> bool:
    return key in model.__table__.c or any(c.key == key for c in model.__table__.columns)

def _get_col(model, key: str):
    """Вернёт Column по имени/ключу или кинет понятный KeyError с доступными колонками."""
    if key in model.__table__.c:
        return model.__table__.c[key]
    for c in model.__table__.columns:
        if c.key == key:
            return c
    available = ", ".join(c.key for c in model.__table__.columns)
    raise KeyError(f"{model.__name__}: column '{key}' not found. Available: {available}")

# Частые синонимы полей: что искать, если 'name' в модели отсутствует
_FIELD_ALIASES: dict[str, list[str]] = {
    "name": ["title", "label", "status", "category", "vendor_name"],
    "title": ["name", "label"],
    "code": ["slug", "short_code"],
}

def _first_existing_key(model, candidates: Sequence[str]) -> str | None:
    """Вернёт первый существующий ключ из candidates для модели (учитывает aliases)."""
    for raw in candidates:
        if _has_col(model, raw):
            return raw
        # попробуем алиасы
        for alt in _FIELD_ALIASES.get(raw, []):
            if _has_col(model, alt):
                return alt
    return None

def _normalize_row_keys(model, row: Mapping) -> dict:
    """
    Возвращает копию row, в которой ключи приведены к реально существующим в модели:
    - если 'name' нет, но есть 'title' — переименует 'name' -> 'title'
    - игнорирует любые поля, которых нет в модели
    """
    result = {}
    model_cols = {c.key for c in model.__table__.columns}
    for k, v in dict(row).items():
        target = k
        if not _has_col(model, k):
            # попробуем подобрать алиас
            alias = _first_existing_key(model, [k])
            if alias:
                target = alias
            else:
                # нет такого поля в модели — пропустим
                continue
        if target in model_cols:
            result[target] = v
    return result

def _normalize_names(model, pref_keys: Sequence[str]) -> list[str]:
    """
    Нормализует список имён полей под модель (учитывает алиасы, удаляет несуществующие).
    Возвращает список существующих полей, сохраняя порядок по входу.
    """
    out: list[str] = []
    seen: set[str] = set()
    for k in pref_keys:
        key = k
        if not _has_col(model, k):
            alt = _first_existing_key(model, [k])
            if not alt:
                continue
            key = alt
        if key not in seen:
            out.append(key)
            seen.add(key)
    return out

async def _upsert_one(
    session: AsyncSession,
    model,
    data: Mapping,
    conflict_cols: Iterable[str],
    update_cols: Iterable[str] | None = None,
    do_nothing: bool = False,
):
    """
    Универсальный UPSERT: вставить или обновить по уникальному(ым) полю(ям).
    """
    # 1) нормализуем данные под реальные колонки модели
    data_norm = _normalize_row_keys(model, data)

    # 2) нормализуем конфликтные колонки и список обновляемых
    conflict_norm = _normalize_names(model, list(conflict_cols))
    if not conflict_norm:
        available = ", ".join(c.key for c in model.__table__.columns)
        raise ValueError(
            f"{model.__name__}: conflict_cols do not match any columns. "
            f"Provided={list(conflict_cols)}; Available={available}"
        )

    if update_cols is None:
        update_cols = [k for k in data_norm.keys() if k not in conflict_norm]
    update_norm = _normalize_names(model, list(update_cols))

    stmt = insert(model).values(**data_norm)

    if do_nothing:
        stmt = stmt.on_conflict_do_nothing(
            index_elements=[_get_col(model, n) for n in conflict_norm]
        )
    else:
        set_map = {k: getattr(stmt.excluded, k) for k in update_norm}
        # авто-обновим updated_at, если такое поле есть
        if _has_col(model, "updated_at") and "updated_at" not in set_map:
            set_map["updated_at"] = func.now()

        stmt = stmt.on_conflict_do_update(
            index_elements=[_get_col(model, n) for n in conflict_norm],
            set_=set_map,
        )

    await session.execute(stmt)

async def _upsert_many(
    session: AsyncSession,
    model,
    rows: Iterable[Mapping],
    conflict_cols: Iterable[str],
    update_cols: Iterable[str] | None = None,
    do_nothing: bool = False,
):
    for row in rows:
        await _upsert_one(
            session, model, row, conflict_cols, update_cols, do_nothing
        )

async def _get_id_by_any(
    session: AsyncSession,
    model,
    value: str,
    candidates: Sequence[str],
):
    """
    Найти id по value, перебирая возможные имена колонок (name/title/status и т.п.).
    Возвращает id или None.
    """
    col_name = _first_existing_key(model, list(candidates))
    if not col_name:
        return None
    col = _get_col(model, col_name)
    return await session.scalar(select(model.id).where(col == value).limit(1))

# ============================================================
# ================== СЕКЦИИ СИДИНГА ДАННЫХ ===================
# ============================================================

async def _ensure_reference_data(session: AsyncSession) -> None:
    # -------- EquipmentStatus (уникально по name/title/status) --------
    await _upsert_many(
        session,
        EquipmentStatus,
        rows=[
            {"name": "В эксплуатации"},
            {"name": "На складе"},
            {"name": "Списано"},
            {"name": "В ремонте"},
        ],
        conflict_cols=["name", "title", "status"],  # подхватим, как названо в модели
        do_nothing=True,
    )

    # -------- RoomType (уникально по code) --------
    await _upsert_many(
        session,
        RoomType,
        rows=[
            {"code": "CLASS", "title": "Аудитория"},
            {"code": "LAB", "title": "Лаборатория"},
            {"code": "LIB", "title": "Библиотека"},
            {"code": "ADMIN", "title": "Администрация"},
        ],
        conflict_cols=["code"],
        do_nothing=True,
    )

    # -------- EquipmentCategory (уникально по name/title) --------
    await _upsert_many(
        session,
        EquipmentCategory,
        rows=[
            {"name": "Компьютер"},
            {"name": "Проектор"},
            {"name": "Маршрутизатор"},
            {"name": "Принтер"},
        ],
        conflict_cols=["name", "title"],
        do_nothing=True,
    )

    # -------- Vendor (уникально по name/vendor_name/title) --------
    await _upsert_many(
        session,
        Vendor,
        rows=[
            {"name": "Lenovo", "contact_phone": "+998 71 123 45 67"},
            {"name": "HP", "contact_phone": "+998 71 987 65 43"},
        ],
        conflict_cols=["name", "vendor_name", "title"],
        do_nothing=True,
    )

async def _ensure_campus_buildings_rooms(session: AsyncSession) -> dict:
    """
    Создаёт кампус, корпуса и комнаты.
    Возвращает словарь с id для последующего сидинга.
    """
    # -------- Campus (уникально по name/title) --------
    await _upsert_one(
        session,
        Campus,
        data={
            "name": "Главный кампус",
            "address": "г. Ташкент, Университетская 1",
            "latitude": Decimal("41.3123"),
            "longitude": Decimal("69.2797"),
        },
        conflict_cols=["name", "title"],
    )

    campus_id = await _get_id_by_any(
        session, Campus, "Главный кампус", ["name", "title"]
    )

    # -------- Building (уникально по (campus_id, code)) --------
    buildings = [
        {"campus_id": campus_id, "code": "A", "title": "Корпус A"},
        {"campus_id": campus_id, "code": "B", "title": "Корпус B"},
    ]
    await _upsert_many(session, Building, buildings, conflict_cols=["campus_id", "code"])

    bld_a_id = await session.scalar(
        select(Building.id).where(Building.campus_id == campus_id, Building.code == "A")
    )
    bld_b_id = await session.scalar(
        select(Building.id).where(Building.campus_id == campus_id, Building.code == "B")
    )

    # -------- Room (уникально по (building_id, code)) --------
    # найдём room_type_id по коду
    rt_class_id = await session.scalar(
        select(RoomType.id).where(RoomType.code == "CLASS")
    )
    rt_lab_id = await session.scalar(
        select(RoomType.id).where(RoomType.code == "LAB")
    )

    rooms = [
        {"building_id": bld_a_id, "code": "A-101", "title": "Аудитория A-101", "room_type_id": rt_class_id},
        {"building_id": bld_a_id, "code": "A-201", "title": "Лаборатория A-201", "room_type_id": rt_lab_id},
        {"building_id": bld_b_id, "code": "B-201", "title": "Аудитория B-201", "room_type_id": rt_class_id},
    ]
    await _upsert_many(session, Room, rooms, conflict_cols=["building_id", "code"])

    room_b201_id = await session.scalar(
        select(Room.id).where(Room.code == "B-201", Room.building_id == bld_b_id)
    )
    room_a201_id = await session.scalar(
        select(Room.id).where(Room.code == "A-201", Room.building_id == bld_a_id)
    )
    return {
        "campus_id": campus_id,
        "bld_a_id": bld_a_id,
        "bld_b_id": bld_b_id,
        "room_b201_id": room_b201_id,
        "room_a201_id": room_a201_id,
    }

async def _ensure_equipment(session: AsyncSession, ctx: dict) -> None:
    """
    Ожидается уникальность по Equipment.inventory_tag (или эквивалентному полю).
    При повторном запуске обновляем ключевые поля.
    """
    # справочники по имени/титулу
    cat_pc_id = await _get_id_by_any(
        session, EquipmentCategory, "Компьютер", ["name", "title"]
    )
    cat_proj_id = await _get_id_by_any(
        session, EquipmentCategory, "Проектор", ["name", "title"]
    )
    st_in_use_id = await _get_id_by_any(
        session, EquipmentStatus, "В эксплуатации", ["name", "title", "status"]
    )
    vendor_lenovo_id = await _get_id_by_any(
        session, Vendor, "Lenovo", ["name", "vendor_name", "title"]
    )

    rows = [
        {
            "inventory_tag": "B201-PC-001",
            "name": "ПК студенческий",
            "category_id": cat_pc_id,
            "status_id": st_in_use_id,
            "room_id": ctx["room_b201_id"],
            "serial_no": "LN-2024-STUD-01",
            "purchase_date": date(2024, 9, 1),
            "price": Decimal("700.00"),
            "warranty_until": date(2026, 9, 1),
            "depreciation_rate": Decimal("20.00"),
            "vendor_id": vendor_lenovo_id,
        },
        {
            "inventory_tag": "A201-PJ-001",
            "name": "Проектор Epson",
            "category_id": cat_proj_id,
            "status_id": st_in_use_id,
            "room_id": ctx["room_a201_id"],
            "serial_no": "EP-2024-PJ-11",
            "purchase_date": date(2024, 8, 15),
            "price": Decimal("1200.00"),
            "warranty_until": date(2026, 8, 15),
            "depreciation_rate": Decimal("15.00"),
            "vendor_id": vendor_lenovo_id,
        },
    ]

    # какие поля обновляем при повторном запуске
    upd = [
        "name", "title",             # подхватит 'name' или 'title'
        "category_id",
        "status_id",
        "room_id",
        "serial_no",
        "purchase_date",
        "price",
        "warranty_until",
        "depreciation_rate",
        "vendor_id",
    ]

    await _upsert_many(
        session,
        Equipment,
        rows=rows,
        conflict_cols=["inventory_tag", "tag", "inv_tag"],  # нормализация выберет существующее
        update_cols=upd,
    )

# ============================================================
# ======================= ТОЧКА ВХОДА ========================
# ============================================================

async def seed_if_needed(session: AsyncSession) -> None:
    """
    Полностью идемпотентный сидинг.
    Можно вызывать на каждом старте приложения.
    """
    await _ensure_reference_data(session)
    ctx = await _ensure_campus_buildings_rooms(session)
    await _ensure_equipment(session, ctx)
    await session.commit()

# Для совместимости со старым импортом
seed_if_empty = seed_if_needed
