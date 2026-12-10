# BottyRPG clean-room handoff

## Current implementation

The installable `bottyrpg` package contains only the independently authored application foundation:

- Discord client lifecycle and application commands
- Environment configuration and service connections
- PostgreSQL migration runner

The previous implementation, its root-level bot entrypoint/help module, Okapi helper, bundled assets, translations, and old package modules have been removed from the current working tree on this branch. They are not part of the installable package or runtime imports. Earlier feature notes were retained only as rewritten, explicitly planned product requirements under docs/feature-specs/.

## Provenance and history

Earlier repository commits contained code derived from IdleRPG under the AGPL-3.0. Those historical commits remain in Git history; this cleanup does not rewrite repository history or erase historical provenance. The current package must not copy, adapt, or redistribute that historical implementation, translations, artwork, or documentation. Keep future BottyRPG features independently implemented and document the provenance and license of any third-party assets or code before adding them.

## Legacy data

The legacy PostgreSQL backup is retained separately by the project owner. The database schema audit and mapping are documented in `docs/legacy-data-mapping.md`; destination structures are created by the numbered SQL migrations. A first-pass archive importer now exists at `scripts/import_legacy.py`. It defaults to a read-only dry run; `--apply` archives raw source rows in the new database but does not activate them in gameplay tables. It has disposable-PostgreSQL integration coverage for dry-run, repeated apply, changed snapshots, and payload fidelity. A separate read-only preflight at `scripts/plan_legacy_materialization.py` compares archived counts against the batch manifest and checks the audited foreign-key relationships plus non-FK historical references. Both tools are covered by PostgreSQL 16 CI. The preflight does not write normalized gameplay records. Do not run archive `--apply` against production or real player data until the importer, access controls, and full source reconciliation receive a separate review.

## Safety rules

- Do not merge this branch until CI passes consistently, the archive importer and read-only preflight receive a security and completeness review, and a real restored-backup report is reconciled.
- The next data milestone is a separately tested normalized materializer. Do not enable it until the archived batch passes preflight and every target-table count and important relationship has a reconciliation check.
- Do not connect the new bot to the legacy production database.
- The root-level legacy Discord bot and Okapi runtime have been removed from this branch; only the new python -m bottyrpg entrypoint is supported.
- Do not overwrite or delete the original backup.
- Preserve source rows and report unresolved references during future imports.
