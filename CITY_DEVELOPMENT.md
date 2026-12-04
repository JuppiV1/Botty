# BottyRPG City Development

## Decisions implemented

- Every city can construct any of the four building types: `thief`, `raid`, `trade`, `adventure`.
- Tier 1-4 defaults to the same number of construction slots.
- GM slot overrides are supported and persist independently of tier.
- A building occupies one slot while its level is above 0.
- Players can demolish a building; its level and passive bonus are lost.
- City ownership changes reset all four building levels, temporary buffs, and defenses.
- Passive building effects continue using the existing BottyRPG calculations.
- Temporary city buffs are stored in PostgreSQL and only the strongest active buff of each type applies.
- Temporary buffs expire automatically at query time; expired rows are harmless and can be cleaned periodically.

## Database migration

Back up PostgreSQL first. Then run this migration against the BottyRPG database:

```bash
psql -h 127.0.0.1 -U jens -d idlerpg -f bottyrpg/migrations/20261202_city_development.sql
```

If running from the `Botty` directory, adjust the path if necessary. The migration is transactional and adds the `tier`, `building_slots`, `building_slots_custom`, and `city_buffs` structures. It sets the original ten configured cities to their existing tiers and makes the default slot count equal to tier.

Do not run the migration against a production database without a verified backup.

## GM commands

All commands are protected by the existing `is_gm` check.

```text
!gmcity
!gmcity create Eldoria 2
!gmcity create Eldoria 2 123456789 3
!gmcity delete Eldoria
!gmcity tier Eldoria 3
!gmcity slots Eldoria 4
!gmcity info Eldoria
!gmcity list
!gmcity owner Eldoria 123456789

!gmcity building add Eldoria trade
!gmcity building remove Eldoria trade
!gmcity building level Eldoria trade 5

!gmcity buff add Eldoria raid 20 120
!gmcity buff remove 42
```

`create` defaults the owner to system guild ID `1` and slots to the city tier. Supplying an explicit slot count marks it as a GM override. `slots` always marks the count as overridden. `tier` changes the slot count automatically only when it is not overridden.

`owner` transfers a city and resets buildings, temporary buffs and defenses. `delete` removes a city and its defenses/buffs. `building level` accepts 0-10; setting level 0 demolishes the building.

## Player commands

```text
!cities
!alliance buildings
!alliance build building thief
!alliance demolish thief
```

A city can have no more constructed buildings than its slot count. Upgrading an already constructed building does not consume another slot.

## Temporary buff semantics

Buff type must be one of the four building types:

- `thief`: adds percentage points to the thief success chance.
- `raid`: multiplies raid attack and defense stats by `1 + strength/100`.
- `trade`: multiplies merchant rewards by `1 + strength/100` and waives market tax while active.
- `adventure`: reduces adventure duration and adds to adventure success bonus.

Duration is 1-10,080 minutes and strength is greater than 0 and at most 500. If multiple active buffs of the same type exist for a city, only the strongest applies; they do not stack.

## Security note

The original uploaded archive included a live `.env` and an ImgBB API key in `config.toml`. This implementation archive intentionally omits `.env`, provides `.env.example`, and replaces the ImgBB key with a placeholder. Rotate the Discord bot token, webhook URL and ImgBB key from the original archive before deploying.
