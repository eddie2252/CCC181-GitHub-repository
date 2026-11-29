# Week 6 queries

## Part 2: Staff dashboard in one join query

**Before (Week 4):** 8 SELECT statements for one `/staff` load, with 3 tickets waiting.
One query loaded the tickets, one the services, one the slots, then 5 more separate
lookups of single users and slots as the template read each ticket's name and slot.
This is the N+1 problem.

**After:** 3 SELECT statements for one `/staff` load: one join query for the queue
(tickets, users, services and appointment slots), plus one for the service filter
and one for the slot filter.

**Row-count check:**

```sql
SELECT count(*) FROM tickets WHERE status IN ('waiting', 'called');
```

returned 4, and the dashboard shows 4 rows with no filter. They match, so the join
did not lose or repeat any rows.

**SQL (`queries.py`, `WAITING_LIST`):**

```sql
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
```