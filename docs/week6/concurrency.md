# Week 6: concurrency

## The race: two staff press Call next at the same moment

The old Call next read the oldest waiting ticket, then updated it. If two requests
read before either one wrote, both would call the same person and the next
person would be skipped.

## Two-terminal test in psql

Two psql windows (Terminal 1 on the left, Terminal 2 on the right) ran this against
service 1:

```sql
BEGIN;
SELECT id FROM tickets WHERE service_id = 1 AND status = 'waiting'
ORDER BY created_at, id LIMIT 1 FOR UPDATE;
```

### With `FOR UPDATE`: the second terminal waits

Terminal 1 returned ticket **7** and kept the row locked inside its open transaction.
Terminal 2 ran the same query and **waited**: no result and no new prompt, because
Terminal 1 had locked that row. Terminal 2 continued only after Terminal 1 ran `COMMIT;`.

![Terminal 2 waiting under FOR UPDATE while Terminal 1 holds ticket 7](screenshots/concurrency-for-update.png)
### With `FOR UPDATE SKIP LOCKED`: the second terminal skips

The same query with `FOR UPDATE SKIP LOCKED` at the end:

```
Terminal 1:   id = 7
Terminal 2:   id = 8   (7 was locked, so it was skipped)
```

Terminal 2 did **not** wait. It skipped the locked row and returned the next waiting
ticket, so the two terminals got two different tickets.

![SKIP LOCKED: Terminal 1 gets ticket 7, Terminal 2 gets ticket 8](screenshots/concurrency-skip-locked.png)

That is what Call next needs: two staff members never get the same ticket.

## How the app prevents it

`call_next()` in `queries.py` selects the oldest waiting ticket for the chosen
service with `with_for_update(skip_locked=True, of=Ticket)`. The order is appointment
slot, then `created_at`, then `id`. It sets the status to `called` and commits, and
the commit releases the lock. If anything fails before the commit, the transaction
is rolled back and nothing changes. The lock is held only for those few statements,
so transactions stay short.

## The same kind of race in my own setting (EDfly)

**Two clicks, one person:** an applicant double-taps "Get a ticket", or opens the form
in two tabs, and two requests try to create an open ticket for the same service at
the same moment.

**What prevents it:** the partial unique index `uq_tickets_one_open_per_service` on
`tickets (user_id, service_id)` where `status` is `waiting` or `called`. The database
accepts one of the two inserts and rejects the other, so a person can never hold two
open tickets for the same service, however the requests are timed. A UNIQUE constraint
fits here because there is no existing row to lock yet, so `FOR UPDATE` cannot help.
The `/join` route catches the resulting `IntegrityError` and rolls back.

| Race | Protected by |
| --- | --- |
| Two staff call the same ticket | Row lock: `FOR UPDATE SKIP LOCKED` |
| One person gets two open tickets for a service | UNIQUE (partial index) |