# Week 6 report: queries, reports and REST API for EDfly

## 1. Title details

| | |
| --- | --- |
| App | EDfly |
| Setting | Passport office queue: people book an appointment slot, then join the queue on the day; staff call and serve tickets |
| Name | Eddie F. Castre Jr. |
| Student ID | 2024-0459 |
| Section | CCC181 - CS3B |
| Date | 5 December 2026 |
| Issue | #6 |
| Pull request | PASTE-PULL-REQUEST-LINK-HERE |

## 2. Plan

The plan lists the questions EDfly asks of its data and the endpoints of its API, each linked to a requirement ID: [docs/week6/plan.md](plan.md). The endpoint table and every endpoint's examples are in [docs/api.md](../api.md). The demo plan is in [demo-plan.md](demo-plan.md).

## 3. Queries

All queries are written with `text()` and named parameters, in `queries.py`. No SQL is built with f-strings.

### 3a. Staff dashboard: one join (FR-04)

The Week 4 dashboard ran 8 SELECT statements for one load with 3 tickets waiting (the N+1 problem). Now it runs 3: one join for the queue, one for the service filter and one for the slot filter.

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

Row-count check: `SELECT count(*) FROM tickets WHERE status IN ('waiting', 'called');` returned 4 and the dashboard showed 4 rows, so the join lost and repeated nothing.

![Staff dashboard](screenshots/dashboard.png)

### 3b. Position in line: window function (FR-02)

`ROW_NUMBER() OVER (PARTITION BY service_id ORDER BY slot start, created_at, id)` numbers each service's line, with `id` as the tiebreaker. My place shows "You are number X of Y in line".

![My place](screenshots/my-place.png)

The full position query is in `queries.py` (`POSITION`).

### 3c. Daily summary: GROUP BY, FILTER and a CTE (FR-__)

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

### 3d. Today by service: LEFT JOIN (FR-__)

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

### 3e. Waiting long: scalar subquery (FR-04)

```sql
t.created_at < now() - (
    SELECT AVG(called_at - created_at)
    FROM tickets
    WHERE called_at IS NOT NULL
) AS waiting_long
```

The dashboard shows a "Waiting long" badge on waiting tickets where this is true. Until someone has been called, the average is NULL and no row is flagged.

### 3f. My staff persona's report: people who left (Elena Lamis, FR-12)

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

![Reports page](screenshots/reports.png)

## 4. Correctness

I listed today's 16 tickets in psql and counted them on paper:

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

## 5. Concurrency

Full write-up: [concurrency.md](concurrency.md).

**The race.** The old Call next read the oldest waiting ticket, then updated it. If two staff members pressed it at the same moment, both read the same ticket, both called the same person, and the next person was skipped.

**The two-terminal test** (two psql windows, service 1):

```sql
BEGIN;
SELECT id FROM tickets WHERE service_id = 1 AND status = 'waiting'
ORDER BY created_at, id LIMIT 1 FOR UPDATE;
```

With plain `FOR UPDATE`, Terminal 1 got ticket 7 and Terminal 2 **waited** until Terminal 1 committed.

![Terminal 2 waiting under FOR UPDATE](screenshots/concurrency-for-update.png)

With `FOR UPDATE SKIP LOCKED`, Terminal 1 got ticket 7 and Terminal 2 **skipped** it and got ticket 8.

![SKIP LOCKED: tickets 7 and 8](screenshots/concurrency-skip-locked.png)

`call_next()` uses `with_for_update(skip_locked=True, of=Ticket)`, ordered by appointment slot, then `created_at`, then `id`. The API's call-next endpoint reuses the same function.

**The race in my own setting.** An applicant double-taps "Get a ticket" (or opens the form in two tabs), and two requests try to create an open ticket for the same service at the same moment. The partial unique index `uq_tickets_one_open_per_service` on `tickets (user_id, service_id)` where `status` is `waiting` or `called` accepts one insert and rejects the other. A UNIQUE constraint fits here, because there is no existing row to lock yet. `/join` catches the `IntegrityError`, and the API returns 409.

| Race | Protected by |
| --- | --- |
| Two staff call the same ticket | Row lock: `FOR UPDATE SKIP LOCKED` |
| One person gets two open tickets for a service | UNIQUE (partial index) |

## 6. Performance

Full write-up: [performance.md](performance.md).

I made 180,262 test tickets over 90 days (only 189 waiting) in the development database, then rebuilt it from migrations. The migration adds `ix_tickets_user_id`, `ix_tickets_waiting` (partial and composite) and `ix_tickets_created_at`.

The query:

```sql
SELECT id FROM tickets
WHERE service_id = 2 AND status = 'waiting'
ORDER BY created_at, id;
```

| | Plan | Execution time |
| --- | --- | --- |
| Before | Bitmap Heap Scan using `uq_tickets_one_open_per_service` (the Week 4 partial unique index), then Sort | 0.162 ms |
| After | Bitmap Heap Scan using `ix_tickets_waiting`, then Sort | 0.202 ms |

**What changed.** The plan before was not a Seq Scan: my Week 4 partial unique index holds only waiting and called tickets, so PostgreSQL already used it. After the migration, the query uses the index built for it, `ix_tickets_waiting`. The time did not go down (0.162 ms to 0.202 ms, within noise at this size), because only 189 of 180,262 tickets are waiting and both indexes are tiny. The new index matters more as the waiting line grows, and the query no longer depends on an index made for another purpose.

## 7. API

The REST API lives in `api.py`, a blueprint under `/api/v1`. Every error uses one JSON shape: `{"title", "status", "errors"}`. Full documentation with examples: [docs/api.md](../api.md).

| Method and path | Purpose | Success | Errors | Requirement |
| --- | --- | --- | --- | --- |
| GET /api/v1/services | List active services | 200 | | FR-01 |
| GET /api/v1/tickets?status=waiting | List tickets, filtered and paged | 200 | 400 | FR-04 |
| POST /api/v1/tickets | Join the queue | 201 | 400, 409, 422 | FR-01 |
| GET /api/v1/tickets/{id} | One ticket with its position | 200 | 404 | FR-02 |
| PATCH /api/v1/tickets/{id} | Change status (call, serve, no-show, leave) | 200 | 404, 409, 422 | FR-03, FR-05, FR-06 |
| DELETE /api/v1/tickets/{id} | Remove a mistaken ticket | 204 | 404 | FR-09 |
| POST /api/v1/services/{id}/call-next | Call the oldest waiting ticket for a service | 200 | 404, 409 | FR-05 |
| GET /api/v1/slots | List appointment slots | 200 | | FR-07 |
| PATCH /api/v1/slots/{id} | Change an appointment slot's hours | 200 | 404, 409, 422 | FR-07 |

Success (201, POST /api/v1/tickets):

![API success](screenshots/api-201.png)

Error (409, PATCH waiting to served):

![API error](screenshots/api-409.png)

## 8. Tests

The Postman collection ([edfly.postman_collection.json](edfly.postman_collection.json)) has 27 requests: a success and a failure request for every endpoint, each with tests on the status code and the response body. In the Collection Runner, all 54 tests passed and none failed.

![Postman Collection Runner results](screenshots/postman-runner.png)

## 9. Reflection

**What was hardest.** REPLACE-WITH-YOUR-OWN-WORDS (for example: the two-terminal locking test, or the port 5432 clash between Docker and my Windows PostgreSQL service).

**One thing I would change in the API before the Flutter app uses it.** REPLACE-WITH-YOUR-OWN-WORDS (for example: the staff endpoints (PATCH, DELETE, call-next) have no login, so anyone can call them; before Flutter I would add a token and let a person read only their own ticket).

## 10. Declaration

I used Claude (an AI assistant by Anthropic) as a step-by-step guide while following the Week 6 activity. It was used for: explaining the SQL concepts (joins, window functions, CTEs, `FOR UPDATE SKIP LOCKED`, indexes) and suggesting code that I adapted to EDfly and ran myself; helping to write `api.py`; generating the Postman collection file, which I imported and ran; restyling the staff pages; and drafting `docs/api.md`, `demo-plan.md` and this report. I ran every query and test myself, checked the report numbers by hand against psql, and took all screenshots from my own running app. The other source was the Week 6 activity guide.
