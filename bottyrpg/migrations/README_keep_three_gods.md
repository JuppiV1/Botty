# BottyRPG data migration: retain three Gods

Run `20261203_keep_three_gods.sql` once against the BottyRPG PostgreSQL database.

For the existing Docker Compose setup (run from the project directory):

```powershell
Get-Content .\bottyrpg\migrations\20261203_keep_three_gods.sql -Raw | docker compose exec -T postgres psql -U jens -d idlerpg
```

The migration first preserves the God, Favor and Luck fields of affected profiles in
`profile_god_cleanup_backup_20261203`. It then detaches followers of any God other than
`God of Jupiter`, `The Dick Lord`, or `Botty`, resetting only their Favor and Luck.
Characters, levels, currency, inventory, equipment, Hunting items and other profile
fields are not deleted or reset.

The JSON registries and fallback config in this release also contain only those three
Gods. Keep a copy of your existing database backup before applying any migration.
