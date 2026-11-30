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

POSITION = text("""
    WITH line AS (
        SELECT t.id,
               ROW_NUMBER() OVER (PARTITION BY t.service_id
                                  ORDER BY sl.start_time, t.created_at, t.id) AS position,
               COUNT(*)     OVER (PARTITION BY t.service_id)                  AS in_line
        FROM tickets t
        JOIN appointment_slots sl ON sl.id = t.appointment_slot_id
        WHERE t.status = 'waiting'
    )
    SELECT position, in_line FROM line WHERE id = :ticket_id
""")


def queue_position(ticket_id):
    """Return (position, in_line) for a waiting ticket, or (None, None) if it is not waiting."""
    row = db.session.execute(POSITION, {"ticket_id": ticket_id}).first()
    return (row.position, row.in_line) if row else (None, None)