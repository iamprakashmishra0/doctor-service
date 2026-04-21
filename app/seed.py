from __future__ import annotations

from .common import db, ensure_dataset, next_id, parse_datetime, read_csv, to_iso


def seed_doctor_service() -> None:
    ensure_dataset()
    doctors = read_csv("hms_doctors_indian.csv")
    with db("doctor_service.db") as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS doctors (
                doctor_id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                phone TEXT NOT NULL,
                department TEXT NOT NULL,
                specialization TEXT NOT NULL,
                created_at TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1,
                max_daily_capacity INTEGER NOT NULL DEFAULT 12,
                clinic_start TEXT NOT NULL DEFAULT '09:00',
                clinic_end TEXT NOT NULL DEFAULT '17:00',
                slot_minutes INTEGER NOT NULL DEFAULT 30,
                version INTEGER NOT NULL DEFAULT 1
            );
            """
        )
        count = conn.execute("SELECT COUNT(*) AS total FROM doctors").fetchone()["total"]
        if count:
            return
        for row in doctors.to_dict(orient="records"):
            conn.execute(
                """
                INSERT INTO doctors (
                    doctor_id, name, email, phone, department, specialization, created_at,
                    active, max_daily_capacity, clinic_start, clinic_end, slot_minutes, version
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 1, 12, '09:00', '17:00', 30, 1)
                """,
                (
                    int(row["doctor_id"]),
                    row["name"],
                    row["email"],
                    str(row["phone"]),
                    row["department"],
                    row["specialization"],
                    to_iso(parse_datetime(str(row["created_at"]))),
                ),
            )