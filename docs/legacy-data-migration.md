# Legacy player-data migration plan

This document describes the migration boundary for the restored legacy Botty PostgreSQL backup. The expanded destination schema is in `migrations/0002_legacy_domain_schema.sql`; this document is a plan, not an instruction to run SQL against the old database.

## Non-negotiable safeguards

1. Keep the existing Botty checkout, containers, PostgreSQL volume, and database unchanged.
2. Use the verified custom-format dump restored into a disposable PostgreSQL instance.
3. Inspect source data through read-only queries; do not copy credentials or raw player data into the repository.
4. Generate a deterministic source fingerprint and a dry-run report before importing.
5. Preserve every source row in `legacy_import_rows`, including rows whose normalized mapping is unresolved.
6. Reconcile balances, item ownership/equipment, both marketplaces, guilds, hunting, pets, and transaction history.
7. Make imports idempotent by source table and source key.
8. Stop the old bot before final cutover; never let both bot versions mutate the same economy.

## Verified source snapshot

The uploaded schema export describes 26 application tables and one historical cleanup backup table. The restored snapshot reported 9 profiles, 441 item definitions, 440 inventory links, 469 transactions, one guild, two hunting profiles, five hunting items, one hunting-market listing, one equipment-market listing, and one loot row. Other inspected tables were empty in this snapshot.

The equipment-market item with legacy ID 26 is a valid active listing, not a lost item: it is the Dread Howlet of Dusk, owned by a player and listed for 400 coins. It must remain in the item catalog and marketplace, not be reinserted into ordinary inventory. The hunting marketplace is a separate domain.

## Destination domains

The expanded migration creates structures for:

- Player profile progression and class/race/god attributes.
- Guilds, memberships, city buildings, buffs, and defenses.
- Equipment definitions, inventory state, equipment marketplace listings, and market history.
- Hunting progression, hunting materials, listings, and offers.
- Pets, loot, bans, chess ratings/matches, children, coupons, reminders, server settings, and player settings.
- Raw transaction events and a lossless archive of every imported source row.

## Mapping cautions

- Legacy transaction `from` and `to` identifiers do not consistently match current profiles. They are retained as raw IDs; do not assume they are both player foreign keys or infer signed currency amounts from free-form `subject`/`info`.
- The equipment-market source has no seller column. Its seller must be derived from the referenced item's owner.
- The legacy `profile.colour` uses a custom PostgreSQL `rgba` type. Store a textual representation in normalized data and retain the original value in the raw payload.
- Preserve array order for legacy class and background arrays.
- Treat `profile_god_cleanup_backup_20261203` as historical audit data, never as the active source of god/favor/luck progression.
- Some source relationships are not declared as foreign keys. The importer must report unresolved references and archive their original rows rather than dropping them.
- The coupon table's primary key is code; its serial id is not declared unique. Preserve the id as an attribute and use code as the stable source key.

## Import sequence

1. Create a `legacy_import_batches` row with source label and SHA-256 fingerprint.
2. Archive all source rows with stable keys in `legacy_import_rows`.
3. Import players and guilds, then items and hunting items.
4. Import inventory, memberships, markets, pets, hunting progression, and other dependent domains.
5. Import raw transaction events and historical-only tables.
6. Produce a reconciliation report comparing source and destination row counts and economic totals.
7. Require explicit review of all discrepancies before enabling write access or cutting over.

## Normalization gate

`scripts/materialize_legacy.py` is the next stage after a raw archive exists. It reads only the selected archived batch in the BottyRPG database; it never connects to the legacy source.

Run the read-only plan first:

```powershell
python scripts/plan_legacy_materialization.py --batch-id 1
python scripts/materialize_legacy.py --batch-id 1
```

The materializer dry-run verifies all archive table counts, audited references, the required migrations, and that every normalized destination table is empty. It reports what it would do and writes nothing.

Only against a disposable BottyRPG destination restored for migration testing, an explicit apply runs the complete normalization in one PostgreSQL transaction:

```powershell
python scripts/materialize_legacy.py --batch-id 1 --apply
```

The transaction inserts players and progression, guilds/memberships, equipment and both markets, inventory, city data, hunting, pets, loot, chess, family rows, coupons, reminders, server/player settings, help requests, bans, and raw economy events. It retains the lossless archive unchanged. It reconciles candidate row counts and then verifies physical destination table counts before recording the completed run. A unique run ledger prevents the same batch being materialized twice. Any failure rolls back the entire normalization.

The materializer refuses to run if any normalized target table already contains rows. It does not merge a legacy snapshot into a live BottyRPG economy. It also refuses invalid profile balances/experience that would violate the new schema rather than silently clamping them. External transaction participants and non-FK historical references remain raw IDs where the destination model intentionally does not require player foreign keys.

**Do not run `--apply` against production or the existing Botty database.** The current integration test uses disposable PostgreSQL databases created and destroyed by CI. Real player-data migration still requires a separate review of the exact archived batch, a fresh backup, and a cutover plan.

The current SQL migrations create destination structures only. No real player rows have been imported by this work.
