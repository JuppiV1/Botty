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

The legacy PostgreSQL backup is retained separately by the project owner. The database schema audit and mapping are documented in `docs/legacy-data-mapping.md`; destination structures are created by the numbered SQL migrations. The archive importer at `scripts/import_legacy.py` defaults to a read-only dry run; `--apply` stores a lossless raw snapshot in the new database. The read-only preflight at `scripts/plan_legacy_materialization.py` compares archived counts against the batch manifest and checks audited foreign-key relationships plus non-FK historical references. The normalized materializer at `scripts/materialize_legacy.py` reads only the archived batch, never connects to the legacy source, defaults to dry-run, refuses non-empty normalized targets, writes all domains in one transaction, reconciles inserted and physical row counts, and records a unique completed-run ledger. Its disposable-PostgreSQL integration test verifies dry-run, successful normalization, preservation of a listed item outside inventory, and refusal to repeat a completed batch. The archive, preflight, and materializer are covered by PostgreSQL 16 CI.

## Safety rules

- Do not merge this branch until CI passes consistently, the importer/materializer receive a separate security and completeness review, and a real restored-backup report is reconciled.
- The materializer has only been exercised against synthetic disposable PostgreSQL fixtures. Do not run `--apply` on the owner's real archive or any production database yet; first review the dry-run report from the actual archived batch and verify every domain mapping.
- Do not connect the new bot to the legacy production database.
- The root-level legacy Discord bot and Okapi runtime have been removed from this branch; only the new python -m bottyrpg entrypoint is supported.
- Do not overwrite or delete the original backup.
- Preserve source rows and report unresolved references during future imports.
