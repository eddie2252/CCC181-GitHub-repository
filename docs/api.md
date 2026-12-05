# EDfly API

Base URL: `http://127.0.0.1:5000/api/v1`. All bodies are JSON, keys are snake_case,
and dates are ISO 8601 with a time zone.

## Endpoints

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

## Errors

Every error has the same shape. `errors` is only present for validation problems (422).

```json
{ "title": "Invalid ticket.", "status": 422, "errors": { "email": "Enter a valid email address." } }
```

| Status | Meaning |
| --- | --- |
| 400 | The request cannot be read (body is not a JSON object, unknown status filter) |
| 404 | No such ticket, service or slot, or a wrong URL |
| 405 | Wrong HTTP method for the URL |
| 409 | Valid request that contradicts the current state |
| 422 | Valid JSON, but the values are wrong |
| 500 | Server error (details are logged, not sent) |

---

### GET /api/v1/services

List active services.

**200 OK**

```json
[
  { "id": 1, "name": "New passport applications", "avg_minutes": 10 },
  { "id": 3, "name": "Passport claiming", "avg_minutes": 10 }
]
```

### GET /api/v1/slots

List appointment slots, earliest first.

**200 OK**

```json
[
  { "id": 1, "start_time": "09:00", "end_time": "11:00" },
  { "id": 2, "start_time": "11:00", "end_time": "13:00" }
]
```

### GET /api/v1/tickets

List tickets in queue order (appointment slot, then join time, then id).

**Query parameters:** `status` (waiting, called, served, no-show or left; default `waiting`),
`service_id` (optional), `limit` (1 to 100, default 20), `offset` (default 0).

**200 OK**

```json
{
  "items": [
    { "id": 57, "status": "waiting", "service_id": 1, "service": "New passport applications",
      "appointment_slot_id": 1, "position": 1, "in_line": 3,
      "created_at": "2026-12-01T12:15:02+00:00", "called_at": null }
  ],
  "total": 3, "limit": 20, "offset": 0
}
```

**400 Bad Request** (`GET /api/v1/tickets?status=nope`)

```json
{ "title": "Unknown status 'nope'.", "status": 400 }
```

### GET /api/v1/tickets/{id}

One ticket. `position` and `in_line` are `null` unless the ticket is waiting.

**200 OK**

```json
{ "id": 57, "status": "waiting", "service_id": 1, "service": "New passport applications",
  "appointment_slot_id": 1, "position": 1, "in_line": 3,
  "created_at": "2026-12-01T12:15:02+00:00", "called_at": null }
```

**404 Not Found**

```json
{ "title": "Not Found", "status": 404 }
```

### POST /api/v1/tickets

Join the queue.

**Body**

```json
{ "name": "Ana", "email": "ana@example.com", "service_id": 1, "appointment_slot_id": 1 }
```

**201 Created** · `Location: /api/v1/tickets/57`

```json
{ "id": 57, "status": "waiting", "service_id": 1, "service": "New passport applications",
  "appointment_slot_id": 1, "position": 4, "in_line": 4,
  "created_at": "2026-12-01T12:15:02+00:00", "called_at": null }
```

**409 Conflict** (this person already has an open ticket for that service)

```json
{ "title": "This person already has an open ticket for that service.", "status": 409 }
```

**422 Unprocessable**

```json
{ "title": "Invalid ticket.", "status": 422,
  "errors": { "name": "Required, up to 80 characters.", "email": "Enter a valid email address.",
              "service_id": "No such service.", "appointment_slot_id": "No such appointment slot." } }
```

**400 Bad Request** (body is not a JSON object)

```json
{ "title": "Body must be a JSON object.", "status": 400 }
```

### PATCH /api/v1/tickets/{id}

Change a ticket's status. Allowed changes: `waiting` to `called` or `left`;
`called` to `served`, `no-show` or `waiting`.

**Body**

```json
{ "status": "called" }
```

**200 OK** returns the updated ticket (same shape as GET).

**409 Conflict** (`waiting` to `served`)

```json
{ "title": "Cannot go from waiting to served.", "status": 409 }
```

**422 Unprocessable** (`{"status": "bogus"}`)

```json
{ "title": "Invalid change.", "status": 422,
  "errors": { "status": "Must be one of ['called', 'left', 'no-show', 'served', 'waiting']." } }
```

### DELETE /api/v1/tickets/{id}

Remove a ticket that was created by mistake.

**204 No Content** (empty body). Deleting the same ticket again returns **404**.

### POST /api/v1/services/{id}/call-next

Call the oldest waiting ticket for a service (appointment slot, then join time).
Uses `FOR UPDATE SKIP LOCKED`, so two staff members never get the same ticket.

**200 OK** returns the called ticket, with `"status": "called"` and `called_at` set.

**409 Conflict** (nobody is waiting)

```json
{ "title": "No one is waiting for this service.", "status": 409 }
```

**404 Not Found** if the service does not exist.

### PATCH /api/v1/slots/{id}

Change an appointment slot's hours. Send `start_time` and/or `end_time` as `HH:MM`.

**Body**

```json
{ "start_time": "09:00", "end_time": "11:30" }
```

**200 OK**

```json
{ "id": 1, "start_time": "09:00", "end_time": "11:30" }
```

**409 Conflict** (another slot already starts at that time)

```json
{ "title": "Another slot already starts at that time.", "status": 409 }
```

**422 Unprocessable**

```json
{ "title": "Invalid change.", "status": 422, "errors": { "end_time": "Must be after start_time." } }
```