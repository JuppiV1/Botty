# Legacy player-data preservation plan

This document records the safe migration boundary for the previous Botty database. It is a compatibility plan, not an instruction to run SQL against the old database.

## Non-negotiable safeguards

1. Keep the existing Botty checkout, containers, PostgreSQL volume, and database unchanged.
2. Produce and verify a fresh `pg_dump` backup before any migration work.
3. Inspect the old schema and row counts using a read-only database account or a restored copy of the dump.
4. Generate a mapping report and dry-run import against a disposable BottyRPG database.
5. Preserve source identifiers and unmodeled source fields in an auditable import payload until each feature has a reviewed mapping.
6. Reconcile counts, balances, inventory ownership, guild membership, pets, and transaction history before accepting an import.
7. Stop the old bot before the final import. Never allow two bot versions to mutate the same player economy concurrently.

## Known legacy domains to inspect

The previous schema includes player profiles, item definitions, inventory, pets, guilds, cities, market records, and transactions. The precise column-level mapping is intentionally deferred until the actual backup has been restored and inspected. No legacy database name, user, password, or table owner is hard-coded into this project.

## Planned destination domains

| Legacy concept | New destination | Import status |
|---|---|---|
| Player profile | `players` | Mapping pending; retain source payload |
| Inventory | `player_inventory` | Mapping pending; item identity needs normalization |
| Currency changes | `economy_transactions` | Mapping pending; balances must reconcile |
| Pets, guilds, cities, market, other progression | New feature-specific tables | Not yet designed |

## Import acceptance criteria

- Every imported player is keyed by the original Discord user ID.
- No duplicate player or inventory rows are created when a batch is retried.
- Currency totals and item ownership reconcile to the restored source snapshot.
- Rows that cannot be mapped are reported, not silently discarded.
- A dry-run report is reviewed before a write-enabled import is permitted.
