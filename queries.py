"""SQL queries for the queue, written with text() and named parameters."""
from sqlalchemy import text

from models import db

WAITING_LIST = text("""
    SELECT t.id,
           u.name  AS person,
           s.name  AS service,
           sl.start_time,
           sl.end_time,
           t.status,
           t.created_at
    FROM tickets t
    JOIN users u              ON u.id = t.user_id
    JOIN services s           ON s.id = t.service_id
    JOIN appointment_slots sl ON sl.id = t.appointment_slot_id
    WHERE t.status IN ('waiting', 'called')
      AND (CAST(:service_id AS integer) IS NULL OR t.service_id = :service_id)
      AND (CAST(:slot_time AS time) IS NULL OR sl.start_time = :slot_time)
    ORDER BY sl.start_time, t.created_at, t.id
""")


def waiting_list(service_id=None, slot_time=None):
    return db.session.execute(
        WAITING_LIST, {"service_id": service_id, "slot_time": slot_time}
    ).mappings().all()