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


## Part 4: Reports

### Daily summary (GROUP BY, FILTER and a CTE)

```sql
WITH daily AS (
    SELECT (created_at AT TIME ZONE 'Asia/Manila')::date AS day,
           COUNT(*)                                     AS joined,
           COUNT(*) FILTER (WHERE status = 'served')    AS served,
           COUNT(*) FILTER (WHERE status = 'no-show')   AS no_show,
           COUNT(*) FILTER (WHERE status = 'left')      AS left_queue
    FROM tickets
    GROUP BY 1
)
SELECT day, joined, served, no_show, left_queue,
       ROUND(100.0 * served / joined, 1) AS served_pct
FROM daily
ORDER BY day DESC
LIMIT 7
```

### Today by service (LEFT JOIN keeps services with no tickets)

```sql
SELECT s.name,
       COUNT(t.id) AS tickets,
       AVG(t.called_at - t.created_at) AS avg_wait
FROM services s
LEFT JOIN tickets t
       ON t.service_id = s.id
      AND (t.created_at AT TIME ZONE 'Asia/Manila')::date
          = (now() AT TIME ZONE 'Asia/Manila')::date
GROUP BY s.name
ORDER BY tickets DESC, s.name
```

The date condition is in `ON`, not `WHERE`, so a service with no tickets today still appears.

### Waiting long (scalar subquery, added to WAITING_LIST)

```sql
t.created_at < now() - (
    SELECT AVG(called_at - created_at)
    FROM tickets
    WHERE called_at IS NOT NULL
) AS waiting_long
```

The dashboard shows a "Waiting long" badge on waiting tickets where this is true.
Until someone has been called, the average is NULL and no row is flagged.

### Staff persona report: people who left before being served (Elena Lamis, FR-12)

```sql
SELECT (t.created_at AT TIME ZONE 'Asia/Manila')::date AS day,
       s.name                                          AS service,
       COUNT(*)                                        AS joined,
       COUNT(*) FILTER (WHERE t.status = 'left')       AS left_queue,
       ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'left') / COUNT(*), 1) AS left_pct
FROM tickets t
JOIN services s ON s.id = t.service_id
WHERE (t.created_at AT TIME ZONE 'Asia/Manila')::date
      > (now() AT TIME ZONE 'Asia/Manila')::date - 7
GROUP BY 1, s.name
HAVING COUNT(*) FILTER (WHERE t.status = 'left') > 0
ORDER BY day DESC, left_queue DESC, s.name
```

Uses GROUP BY with FILTER, and HAVING so only service-days where someone left are listed.

### Check by hand

I listed today's 16 tickets from psql and counted them on paper:

| Service | Joined | Served | No-show | Left |
| --- | --- | --- | --- | --- |
| New passport applications | 8 | 2 | 0 | 1 |
| Passport claiming | 7 | 1 | 1 | 2 |
| Passport renewal | 1 | 0 | 0 | 0 |

| Query | Expected (by hand) | Actual | Match? |
| --- | --- | --- | --- |
| Daily summary, today | joined 16, served 3, no-show 1, left 3, 18.8% (3 / 16 = 18.75) | 16, 3, 1, 3, 18.8% | Yes |
| Today by service (tickets) | New passport applications 8, Passport claiming 7, Passport renewal 1 | 8, 7, 1 | Yes |
| People who left | Claiming 2 of 7 (28.6%), New passport applications 1 of 8 (12.5%), Renewal not listed | Same | Yes |