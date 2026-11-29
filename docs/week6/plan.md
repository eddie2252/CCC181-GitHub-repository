# Week 6 plan

## 1a. The questions my app asks

| Question | Who asks | Requirement | Kind of query |
| --- | --- | --- | --- |
| Who is waiting, with their name, service and appointment slot? | Staff (Elena Lamis) | FR-04, FR-07 | JOIN of four tables |
| What number am I, out of how many? | Applicant (Kijo Delavega) | FR-02 | Window function |
| How many joined, were served, no-show or left each day? | Staff | FR-12 | Aggregate with FILTER, in a CTE |
| Which services had tickets today, including ones with none? | Staff | FR-12 | LEFT JOIN with GROUP BY |
| Who has waited longer than average? | Staff | FR-05 | Scalar subquery |
| How many people left before being served, per service, per day? (Elena's report) | Staff (Elena Lamis) | FR-12 | GROUP BY with FILTER |
| Who gets the next ticket when two staff call at once? | Staff | FR-05, NFR-02 | Transaction with FOR UPDATE SKIP LOCKED |

## 1b. My API endpoints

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
| PATCH /api/v1/slots/{id} | Change an appointment slot's hours | 200 | 404, 422 | FR-07 |