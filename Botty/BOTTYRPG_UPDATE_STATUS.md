# BottyRPG update status

**Source archive:** `Botty.zip` (uploaded source snapshot)  
**Status:** Partial update; **NOT RELEASE READY**  
**Last local verification:** 2026-12-04

This file separates changes already present in the source snapshot, changes made
during this update, and checks that still require a real deployment.

## Implemented or verified locally

- Replaced reaction-based interactions in the active gameplay cogs with Discord
  buttons. This includes battle move selection, marriage and snowball invitations,
  trade confirmation, gambling tie-breaks and the public double-or-steal join.
  The shared text paginator now has First / Previous / Next / Last / Stop buttons.
- Button flows validate participants, reject repeat choices, acknowledge clicks,
  and disable controls or report timeout when finished. The common single-user
  confirmation view also now acknowledges clicks and disables controls on completion.
- Removed reaction-only success indicators in favor of ordinary messages.
- Kept the custom crate emoji IDs and `magic` -> Epic display mapping already in
  the project. `epic` and `e` remain aliases for the legacy `magic` database key.
- Confirmed the weapon/class bonus implementation retains the requested values
  and checks evolved class lines through `in_class_line`.
- Preserved the three-God registry and existing God-related JSON configuration.
- Added stat/reward clamps to the God Monster loader, a 50-reward-type cap, and
  duplicate-God filtering in the active encounter pool.
- Added a rollback SQL script for the three-God cleanup. The forward migration
  now backs up every affiliated profile's God, Favor and Luck before canonicalizing
  or detaching followers.
- Sanitized credential-like values in the shipped TOML configs, excluded `.env`,
  and changed Docker Compose to require `POSTGRES_PASSWORD` from the local `.env`.
- Changed active source/website messaging to `YOUR_BOTTYRPG_URL` placeholders
  rather than inventing project URLs. Upstream attribution and the AGPL license remain.

## Local checks

- Python compilation: passed (`compileall`).
- Regression tests: **21 passed** (`unittest discover`).
- ZIP source archive integrity: the uploaded ZIP passed its CRC check.

Run from the project root:

```sh
python -m compileall -q bottyrpg discord_botty.py botty_help.py
python -m unittest discover -s bottyrpg/tests -v
```

## Still required before release

1. **Live Discord verification:** exercise every button path, unauthorized clicks,
   duplicate clicks, timeouts, disabled controls, bot-vs-player battle, trade
   decline/timeout, and gambling tie-breaks with the actual installed discord.py
   version. This sandbox does not have the Discord gateway or the runtime Discord
   dependencies installed.
2. **Database migration rehearsal:** back up PostgreSQL, run
   `migrations/20261203_keep_three_gods.sql` against a disposable copy of the real
   database, verify retained and detached followers, then test
   `migrations/20261203_rollback_keep_three_gods.sql`. Do not run either migration
   against production without a verified backup.
3. **Economy/security audit:** alternative-account transfer abuse, cooldown edge
   cases, all transaction paths, God administration, AI rate limits/concurrency,
   and external-content mention handling still need a full review.
4. **Deployment verification:** start Postgres, Redis and Okapi using the actual
   deployment `.env`; verify the configured PostgreSQL password matches
   `bottyrpg/config.toml`; test media hosting and optional API integrations.
5. **Branding sweep:** historical changelog, upstream source/license notices,
   upstream wiki/API dependencies, and legacy database identifiers remain
   intentionally identifiable where required for attribution or compatibility.
   Review the remaining active help/translation/assets references before release.
6. **Packaging:** rebuild the release ZIP only after all checks above pass. Exclude
   `.env`, Python caches, local logs, database dumps, and other private runtime data.

## Database compatibility notes

- The PostgreSQL database name remains `idlerpg` to avoid orphaning an existing
  installation. It is an internal compatibility identifier, not the product name.
- Crate balances continue using the existing `crates_magic` field/key.
- The God cleanup migration changes only God, Favor and Luck fields. Characters,
  inventories, equipment and unrelated profile fields are not touched.
- Rollback restores the backed-up God, Favor and Luck values. Restore the matching
  God registry/configuration before rolling back so restored affiliations are valid.
