# Week 6: indexes and EXPLAIN ANALYZE

## Test data

50 test users and about 180,000 test tickets spread over 90 days across the three
services and four slots (180,262 tickets in total). The one-open-ticket-per-person
rule dropped some of the 200,000 attempted rows. Only 189 tickets were `waiting`.
Development database only; rebuilt from migrations afterwards.

## Before: no index on the waiting line

```sql
EXPLAIN ANALYZE
SELECT id FROM tickets
WHERE service_id = 2 AND status = 'waiting'
ORDER BY created_at, id;
```

```
QUERY PLAN                                                                   
------------------------------------------------------------------------------------------------------------------------------------------------
 Sort  (cost=190.57..190.70 rows=52 width=12) (actual time=0.124..0.128 rows=63 loops=1)
   Sort Key: created_at, id
   Sort Method: quicksort  Memory: 26kB
   ->  Bitmap Heap Scan on tickets  (cost=9.33..189.09 rows=52 width=12) (actual time=0.038..0.105 rows=63 loops=1)
         Recheck Cond: ((service_id = 2) AND ((status)::text = ANY ('{waiting,called}'::text[])))
         Filter: ((status)::text = 'waiting'::text)
         Heap Blocks: exact=29
         ->  Bitmap Index Scan on uq_tickets_one_open_per_service  (cost=0.00..9.31 rows=52 width=0) (actual time=0.023..0.023 rows=63 loops=1)
               Index Cond: (service_id = 2)
 Planning Time: 0.354 ms
 Execution Time: 0.162 ms
(11 rows)
```

This plan is not a Seq Scan. PostgreSQL used `uq_tickets_one_open_per_service`, a partial
unique index from Week 4 that only holds `waiting` and `called` tickets (about 200 of
the 180,262 rows), so it was already small enough to use. A Sort step is still needed
because that index is not ordered by `created_at`.

## Indexes added

| Index | For which query | Why this shape |
| --- | --- | --- |
| `ix_tickets_user_id` | Joining tickets to users | Foreign keys are not indexed automatically |
| `ix_tickets_waiting` | The waiting line per service, and position in line | Partial (only waiting rows, so it stays small) and composite (equality column first, then the sort column) |
| `ix_tickets_created_at` | The daily summary | A range or grouping on a date |

## After

```
QUERY PLAN                                                             
------------------------------------------------------------------------------------------------------------------------------------
 Sort  (cost=323.82..324.07 rows=100 width=12) (actual time=0.165..0.169 rows=63 loops=1)
   Sort Key: created_at, id
   Sort Method: quicksort  Memory: 26kB
   ->  Bitmap Heap Scan on tickets  (cost=4.92..320.50 rows=100 width=12) (actual time=0.056..0.141 rows=63 loops=1)
         Recheck Cond: ((service_id = 2) AND ((status)::text = 'waiting'::text))
         Heap Blocks: exact=29
         ->  Bitmap Index Scan on ix_tickets_waiting  (cost=0.00..4.90 rows=100 width=0) (actual time=0.017..0.018 rows=63 loops=1)
               Index Cond: (service_id = 2)
 Planning Time: 0.709 ms
 Execution Time: 0.202 ms
(10 rows)

```

## Comparison

The after plan uses ix_tickets_waiting, the partial index built for this query, instead of
the Week 4 unique index (uq_tickets_one_open_per_service) that the before plan used by
chance. A Sort step is still needed, because PostgreSQL chose a bitmap scan for 63 rows.
Execution time did not go down: 0.162 ms before and 0.202 ms after, a difference
that is within noise at this size. Only 189 of 180,262 tickets are waiting, so both
indexes are tiny and the query was already fast. The new index matters more as the
waiting line grows, and the query no longer depends on an index made for another
purpose.
