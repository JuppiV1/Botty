# BottyRPG data migration: retain three Gods

Run `20261203_keep_three_gods.sql` once against a backed-up BottyRPG PostgreSQL
database. Test against a disposable database copy before production.

From the project directory (PowerShell):

```powershell
Get-Content .\\bottyrpg\\migrations\\20261203_keep_three_gods.sql -Raw | docker compose exec -T postgres psql -U jens -d idlerpg
```

The migration backs up the God, Favor and Luck fields for every affiliated profile
in `profile_god_cleanup_backup_20261203`. It then detaches followers of any God
other than `God of Jupiter`, `The Dick Lord`, or `Botty`, resetting only detached
followers' Favor and Luck. It also canonicalizes the retained Jupiter display name.
Characters, levels, currency, inventory, equipment, Hunting items and other profile
fields are not changed.

## Rollback

Restore the matching old God registry/configuration first, then run:

```powershell
Get-Content .\\bottyrpg\\migrations\\20261203_rollback_keep_three_gods.sql -Raw | docker compose exec -T postgres psql -U jens -d idlerpg
```

The rollback restores only God, Favor and Luck from the backup table. It refuses to
run if the backup table is missing. Do not drop that table until the migration has
been accepted and rollback is no longer required.

The JSON registries and fallback config in this release contain only the three
approved Gods. Keep an independent database backup before applying either script.
