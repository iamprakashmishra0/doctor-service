from __future__ import annotations

from datetime import timedelta

from fastapi import Query, Request
from pydantic import BaseModel, Field

from .common import AppError, create_app, db, fetch_paginated, pagination_meta, parse_datetime, require_role, to_iso
from .seed import seed_doctor_service

seed_doctor_service()
app = create_app("Doctor and Scheduling Service", "doctor-service")


class AvailabilityRequest(BaseModel):
    slot_start: str
    slot_end: str | None = None


class DoctorUpdate(BaseModel):
    active: bool | None = None
    max_daily_capacity: int | None = Field(default=None, ge=1, le=30)
    clinic_start: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    clinic_end: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    version: int


@app.get("/v1/doctors")
def list_doctors(
    department: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
) -> dict:
    with db("doctor_service.db") as conn:
        query = "SELECT * FROM doctors WHERE 1=1"
        params: list[object] = []
        if department:
            query += " AND LOWER(department) = ?"
            params.append(department.lower())
        query += " ORDER BY doctor_id"
        items, total = fetch_paginated(conn, query, params, page, page_size)
        return {"items": items, "pagination": pagination_meta(page, page_size, total)}


@app.get("/v1/doctors/{doctor_id}")
def get_doctor(doctor_id: int) -> dict:
    with db("doctor_service.db") as conn:
        doctor = conn.execute("SELECT * FROM doctors WHERE doctor_id = ?", (doctor_id,)).fetchone()
        if not doctor:
            raise AppError("DOCTOR_NOT_FOUND", f"Doctor {doctor_id} was not found.", 404)
        return dict(doctor)


@app.put("/v1/doctors/{doctor_id}")
def update_doctor(doctor_id: int, payload: DoctorUpdate, request: Request) -> dict:
    require_role(request, {"admin"})
    with db("doctor_service.db") as conn:
        current = conn.execute("SELECT * FROM doctors WHERE doctor_id = ?", (doctor_id,)).fetchone()
        if not current:
            raise AppError("DOCTOR_NOT_FOUND", f"Doctor {doctor_id} was not found.", 404)
        if current["version"] != payload.version:
            raise AppError("VERSION_CONFLICT", "Doctor version mismatch.", 409)
        conn.execute(
            """
            UPDATE doctors
            SET active = ?, max_daily_capacity = ?, clinic_start = ?, clinic_end = ?, version = version + 1
            WHERE doctor_id = ?
            """,
            (
                int(current["active"] if payload.active is None else payload.active),
                payload.max_daily_capacity or current["max_daily_capacity"],
                payload.clinic_start or current["clinic_start"],
                payload.clinic_end or current["clinic_end"],
                doctor_id,
            ),
        )
    return get_doctor(doctor_id)


@app.post("/v1/doctors/{doctor_id}/availability")
def check_availability(doctor_id: int, payload: AvailabilityRequest, request: Request) -> dict:
    require_role(request, {"reception", "admin", "doctor"})
    with db("doctor_service.db") as conn:
        doctor = conn.execute("SELECT * FROM doctors WHERE doctor_id = ?", (doctor_id,)).fetchone()
        if not doctor:
            raise AppError("DOCTOR_NOT_FOUND", f"Doctor {doctor_id} was not found.", 404)
        start = parse_datetime(payload.slot_start)
        end = parse_datetime(payload.slot_end) if payload.slot_end else start + timedelta(minutes=doctor["slot_minutes"])
        clinic_start_hour, clinic_start_minute = map(int, doctor["clinic_start"].split(":"))
        clinic_end_hour, clinic_end_minute = map(int, doctor["clinic_end"].split(":"))
        within_hours = (
            (start.hour, start.minute) >= (clinic_start_hour, clinic_start_minute)
            and (end.hour, end.minute) <= (clinic_end_hour, clinic_end_minute)
        )
        return {
            "doctorId": doctor_id,
            "available": bool(doctor["active"]) and within_hours,
            "slotStart": to_iso(start),
            "slotEnd": to_iso(end),
            "withinClinicHours": within_hours,
            "department": doctor["department"],
        }