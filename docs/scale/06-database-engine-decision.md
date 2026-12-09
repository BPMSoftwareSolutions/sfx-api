# Why not Spanner

**Status:** decision record, 2026-12-09. Answers question 7 of [the strategy](README.md).

## The decision

**Not now.** The estate and identity databases stay on SQL Server (Azure SQL Database), and the access patterns in
[05](05-database.md) are fixed first. If the databases later move to Google Cloud to sit beside the cluster, that move is
**Cloud SQL for SQL Server**, which runs the same engine. Spanner is reopened only when one of the triggers at the end of
this record holds.

## Why

**1. The workload does not need what Spanner is for.** Spanner's distinctive value is three things: writes that scale
across machines, strong consistency across regions, and 99.999% multi-region availability. The API's need, by contrast:

- The databases hold 4.0 GB and 16.7 GB.
- At 10K simultaneous users, after session caching and the end of per-request writes, they face hundreds of operations a
  second ([03](03-service-level-objectives.md#what-10k-simultaneous-users-means)).
- A single SQL Server primary with a few vCores carries that (inference). The bursts of 100% DTU seen today come from how
  the API uses the database, not from its size ([05](05-database.md#what-will-not-scale)).

**2. Most of the system is T-SQL, and Spanner runs none of it.** The two databases hold 816 programmable objects
([tsql-surface](evidence/tsql-surface-2026-12-09.json)):

| | Estate | Identity |
| --- | --- | --- |
| Procedures, functions, views, triggers | 522 procedures, 112 functions, 86 views, 15 triggers | 77 procedures, 4 functions |
| Definition text | 4.94 million characters | 0.57 million characters |

Features in use, counted over the 571 estate objects and 46 identity objects whose definitions repositories hold:

| Feature | Estate objects | Identity objects |
| --- | --- | --- |
| `EXECUTE AS` impersonation | 339 | — |
| `JSON_VALUE` / `ISJSON` / `OPENJSON` / `FOR JSON` | 329 / 258 / 221 / 219 | 22 / 8 / 12 / 20 |
| `THROW`, `TRY/CATCH` | 305, 42 | 22, 15 |
| `HASHBYTES` | 108 | 7 |
| `WHILE` loops, cursors | 95, 32 | 5, 3 |
| `sp_getapplock` | 39 | 1 |
| explicit transactions | 41 | 23 |
| `sys.*` catalog views | 73 | 5 |
| triggers | 15 | — |

Spanner, through its GoogleSQL or PostgreSQL interface, has no stored procedures, triggers, application locks,
impersonation or T-SQL. Moving to it would rewrite all 816 objects as declared capabilities or client code. It would also
rebuild everything around them:

- the estate's governed change procedure and the engineering reads over `sys.*` ([engineering-sql-reads.feature](../../features/engineering-sql-reads.feature));
- the SQL providers: `Microsoft.Data.SqlClient` in C#, `pyodbc` in Python, and the port platforms that bind them in
  [providers/](../../providers/).

Spanner's schema rules would also reshape the tables: monotonic keys make hotspots, and a commit is limited in how many
mutations it can carry.

**3. Cost is not the reason, either way.**

| Option | List price | At today's size (estimate) |
| --- | --- | --- |
| Azure SQL, today | S3 $4.84 a day; serverless $0.5218 per vCore-hour (eastus) | about $147 + $260 = **about $410 a month** |
| Spanner Standard, us-east4 | $0.99 per node-hour (1,000 processing units), so $0.099 per 100 PU by division; SSD $0.33 per GiB-month | 100 PU and 21 GB: **about $80 a month**; at 10K users, 300–1,000 PU: about $220–725 |
| Cloud SQL for SQL Server, us-east4 | $0.0442 per vCPU-hour and $0.0075 per GiB-hour (attribution to the SQL Server table is our reading of the page); license per vCPU-hour: Standard $0.13, Enterprise $0.47, billed for at least four vCPUs | 2 vCPU, 8 GiB, Standard, one zone: **about $490 a month**, of which $380 is the license; high availability doubles compute and memory, not the license |

That Spanner instances start at 100 processing units is our reading; the price page does not state the minimum. Either
way the smallest Spanner instance is cheap. Its price is the rewrite, not the bill.

**4. The move with the least risk is engine-for-engine.** Cloud SQL for SQL Server keeps every procedure, lock and JSON
function. It removes the cross-cloud hop. Today each GiB costs $0.165 going to Azure ($0.045 NAT and $0.12 egress) and $0.132
coming back ($0.045 NAT and $0.087 Azure egress, after Azure's first 100 GB a month). Azure SQL Database is not a SQL Server instance and cannot produce native backups, so data would move
by export (BACPAC), bulk copy or replication. Whether Database Migration Service accepts an Azure SQL Database source is
not verified. Once [05](05-database.md)'s fixes stop request bodies crossing clouds, the hop costs little.
That makes the move a matter of consolidation, not of scale.

## When to reopen it

Reopen this decision when one of these holds after stage 5 of [the roadmap](README.md#the-roadmap):

- sustained writes exceed what one SQL Server primary can carry at its largest sensible size;
- the product needs active-active writes in more than one region with strong consistency;
- data grows into terabytes with hot growth;
- the data tier needs more than 99.99% availability.

Each time SQL logic moves into declared capabilities, the T-SQL surface shrinks, and so does the cost of any engine
change. The programmable-object count in [tsql-surface](evidence/tsql-surface-2026-12-09.json) is the measure to
watch.
