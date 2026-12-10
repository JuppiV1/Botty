# BottyRPG clean-room handoff

## Current implementation

The installable `bottyrpg` package contains only the independently authored application foundation:

- Discord client lifecycle and application commands
- Environment configuration and service connections
- PostgreSQL migration runner

The previous implementation and its bundled assets, translations, and modules have been removed from the current working tree on this branch. They are not part of the installable package or its runtime imports.

## Provenance and history

Earlier repository commits contained code derived from IdleRPG under the AGPL-3.0. Those historical commits remain in Git history; this cleanup does not rewrite repository history or erase historical provenance. The current package must not copy, adapt, or redistribute that historical implementation, translations, artwork, or documentation. Keep future BottyRPG features independently implemented and document the provenance and license of any third-party assets or code before adding them.

## Legacy data

The legacy PostgreSQL backup is retained separately by the project owner. The database schema audit and mapping are documented in `docs/legacy-data-mapping.md`; destination structures are created by the numbered SQL migrations. No importer is enabled yet. Keep all import work read-only or dry-run until PostgreSQL migration validation, row reconciliation, and explicit cutover planning are complete.

## Safety rules

- Do not merge this branch until the dry-run importer and complete source-to-destination reconciliation are reviewed, even though CI and PostgreSQL migration validation now pass.
- Do not connect the new bot to the legacy production database.
- Do not overwrite or delete the original backup.
- Preserve source rows and report unresolved references during future imports.
