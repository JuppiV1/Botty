# Hunting system

The Hunting cog is loaded as `bottyrpg.cogs.hunting`. It is separate from the existing
Ranger pet-hunt command (`pet hunt`) and the existing God Raid Spawn system.

## Database setup

For a fresh database, `schema.sql` now includes the Hunting tables. For an existing
Postgres volume, apply the migration once from the Botty project directory:

```sh
docker compose exec -T postgres psql -U jens -d idlerpg < bottyrpg/migrations/20261203_hunting.sql
```

## Player commands

- `hunt` — start a random encounter (shared 30-minute cooldown).
- `hunt monsters` — view the current rarity pools.
- `hunt status` — view Hunting EXP, win/loss totals and cooldown.
- `hunt inventory` — view Hunting drops.
- `hunt market` — browse player listings.
- `hunt sell <item_id> <price>` / `hunt unlist <listing_id>` — list or remove a listing.
- `hunt buy <listing_id>` — purchase a listed drop.
- `hunt offer <item_id> <user> [price]` — send a direct offer (0 means a gift).
- `hunt accept <offer_id>` / `hunt decline <offer_id>` / `hunt canceloffer <offer_id>`.

Hunting materials and God Monster rewards are stored separately from equipment and are
fully tradable through the Hunting market or direct offers. Their God association is
metadata only; it does not restrict ownership. Crafting is intentionally not included.

## Encounter rules

At level 1 with Luck 1.00, the rarity roll uses the requested baseline:

| Rarity | Chance |
|---|---:|
| Normal | 40% |
| Rare | 30% |
| Epic | 15% |
| Elite | 5% |
| Super | 3% |
| Legendary | 2% |
| God | 5% |

The distribution interpolates linearly toward level 30: 10 / 25 / 20 / 12 / 10 / 10 / 13.
Luck separately weights higher rarities, then all active chances are normalized to 100%.
If there are no eligible God Monsters, the God weight is set to zero and redistributed.

Normal, Rare and Epic encounters use a stat-based success roll. Elite, Super, Legendary
and God encounters use turn-based Attack / Defend / Recover combat. Hunting uses the
existing `get_raidstats()` calculation, so equipped attack/armor, class/race additions,
Raid multipliers and applicable city Raid bonuses contribute. Failure gives no rewards
and increments only Hunting losses; it does not increase deaths, injure the character,
or remove equipment. Pets are never Hunting rewards.

## God Monsters

Each configured God can have at most one God Monster. The God player (the player ID
registered as that God) manages it with:

- `godmonster create <name> <hp> <attack> <defense> [description]`
- `godmonster edit <hp> <attack> <defense> [name]`
- `godmonster reward add <value> <chance> <name>`
- `godmonster reward remove <name>`
- `godmonster enable` / `godmonster disable`

A monster is eligible only when its God still exists, it is enabled, and it has at least
one configured reward. Gods without eligible monsters are excluded automatically.
All eligible God Monsters begin with equal selection weight; the player's own God gets
a 3x weight. Thus, with 10 eligible Gods, a follower has 25% chance of their own God's
monster and 8.33% for each other God after the God rarity is rolled. The number of Gods
is not hardcoded; God selection paginates in groups of 25 to respect Discord's select-menu
limit.

God Monster definitions are stored in `godmonsters.json`, next to `gods.json`.


## Hunting market fee

Player-to-player Hunting market purchases and accepted direct offers apply a 5% transaction fee. The buyer pays the listed amount; the seller receives the remainder. This removes a small amount of gold from the economy on each completed transaction.
