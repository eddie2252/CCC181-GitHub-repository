# Demo plan: EDfly (web app and API)

7-minute plan. For December 16 I add 2 to 3 minutes for the Flutter app and fix anything raised in the feedback.

| Time | Part | What I will show |
| --- | --- | --- |
| 1 min | **Problem** | A passport office where people wait without knowing their place. Personas: Kijo Delavega (waiting) and Elena Lamis (staff). MVP: join with an appointment slot, see your place, staff call and serve. |
| 2 min | **User flow** | On a phone-width screen: join the queue, open My place (shows "You are number X of Y"). Then as staff: call next, serve, and the left report. |
| 1 min | **Data** | ERD, one ticket row in psql, and the Reports page (daily summary, today by service, waiting longer than average). |
| 2 min | **API** | Run the Postman collection (54 tests pass), then send one request that must fail: a 409 (waiting to served) and a 422 (invalid values). |
| 1 min | **Code** | `call_next` in `queries.py`: why `FOR UPDATE SKIP LOCKED`. |

## Failure plan

- Before my turn: start Docker Desktop, check `docker compose ps` says healthy, run `flask --app app seed`, start `flask --app app run`, and join a few tickets so the dashboard and reports are not empty.
- If the Windows PostgreSQL service takes port 5432 (password error), stop it: `Stop-Service -Name "postgresql-x64-19"` from an Administrator PowerShell.
- Keep these open in case the network or Docker fails: `docs/week6/screenshots/` (Reports, concurrency, performance, Postman Runner) and `docs/api.md`.

## Practised answers

**Data: why these tables and keys? What happens on delete?**
Users, services, appointment slots and tickets, because a person can have many tickets, and each ticket belongs to one service and one slot. Foreign keys stop a ticket from pointing at something that does not exist. A status check constraint limits status to waiting, called, served, no-show and left. Deleting a ticket removes only that ticket; the DELETE endpoint is for tickets created by mistake, and a second DELETE returns 404.

**Why the partial unique index (Week 4)?**
`uq_tickets_one_open_per_service` allows one open ticket (waiting or called) per person and service. Without it, a double tap on Join creates two open tickets, so someone would be "ahead" of people behind them and FR-02 (your place) breaks. Left, served and no-show tickets are outside the index, so a person can join again later. Details are in `docs/week4/schema-review.md`.

**Queries: walk me through the join. Where is the index used?**
The staff dashboard joins tickets, users, services and appointment slots in one query, replacing 8 SELECTs with 3 (the N+1 fix). The position uses `ROW_NUMBER() OVER (PARTITION BY service_id ORDER BY slot start, created_at, id)`, so the queue is per service, the earliest slot goes first, and `id` breaks ties. The waiting line uses `ix_tickets_waiting`, a partial composite index on (service_id, created_at) WHERE status = 'waiting'.

**Why was the plan not a Seq Scan before the index?**
The Week 4 partial unique index already covered the open-ticket lookup, so Postgres used it (a Bitmap Index Scan, 0.162 ms). After the migration it used `ix_tickets_waiting`, 0.202 ms. With 180,262 tickets there was no speedup, and I report that honestly. A sort is still there because the queue order includes the slot start time.

**Why might the created_at index not help the daily summary?**
The summary wraps `created_at` in `AT TIME ZONE 'Asia/Manila'` to get the local day. A plain index on `created_at` cannot be used when the column is wrapped in an expression.

**Concurrency: what if two staff call next at the same moment?**
`FOR UPDATE SKIP LOCKED` locks the oldest waiting row, and the second staff member skips it and gets the next one. In the two-terminal test, plain `FOR UPDATE` made the second terminal wait; with `SKIP LOCKED` it returned the next ticket (7 and 8). Evidence: `docs/week6/concurrency.md`.

**API design: why this status code? Why PATCH and not PUT?**
- 201 with a Location header for a new ticket; 204 for a delete with no body.
- 400: the body cannot be read, or an unknown status filter.
- 422: valid JSON but wrong values (the field-level errors say which).
- 409: a valid request that contradicts the current state (waiting to served, a duplicate open ticket, a duplicate slot start time, call-next with nobody waiting).
- 405: wrong method for the URL; 404: no such ticket, service or slot.
- PATCH changes only the field sent (status, or a slot's hours); PUT would require sending the whole ticket.

**Validation: what stops bad data if someone skips the form?**
The server validates every input, because the form is only a convenience: the API checks name, email, service and slot and returns field-level 422 errors. The database enforces the rest: foreign keys, the status check constraint, and the partial unique index (409 through IntegrityError).

**Process: show the issue, branch and pull request.**
Issue #6, branch `feature/week6-api`, commits ending with `(#6)`, one pull request into `main`, then the `week6` tag.


## What is different from the guide, and why

These are my own adaptations for a passport office. I can explain each one.

1. **Appointment slots change the queue order.** The guide orders the line by `created_at, id`. In EDfly, people book a 2-hour slot (Week 3 design), so the queue is ordered by **slot start time, then `created_at`, then `id`**. This is used everywhere the order matters: the dashboard, the `ROW_NUMBER()` position, Call next and the tickets API.
2. **The dashboard join has four tables.** The guide's example joins tickets, users and services. Mine also joins `appointment_slots`. It is a plain JOIN, not a LEFT JOIN, because `appointment_slot_id` is NOT NULL, so no ticket can be lost.
3. **Call next can take an optional slot time.** The guide's Call next works per service only. Mine can also be limited to one slot (`call_next(service_id, slot_time=None)`). With no slot given, it behaves exactly like the guide.
4. **My setting's own resource is appointment slots.** `GET /api/v1/slots` and `PATCH /api/v1/slots/{id}` (change a slot's hours). Tickets also return `appointment_slot_id`.
5. **POST /tickets can also return 409.** The guide's table lists only 400 and 422 for creating a ticket. I added 409 for a person who already has an open ticket for that service. The partial unique index from Week 4 catches it (`IntegrityError`), so a double tap on Join cannot create two open tickets.
6. **My staff persona's report is FR-12.** The people who left, per service per day, for Elena Lamis.
7. **The "before" plan was not a Seq Scan.** The guide expects a Seq Scan before the indexes. My Week 4 partial unique index already covered the lookup, so Postgres used it. I did not add a second query to force a Seq Scan; I followed the guide with only the waiting-line query. The "after" plan used `ix_tickets_waiting` but was not faster (0.202 ms vs 0.162 ms), and I say so in `performance.md`.
8. **My own look.** The pages use my own `style.css` palette and plain Bootstrap, with a status dot for waiting, called, served and no-show, instead of default Bootstrap styling.