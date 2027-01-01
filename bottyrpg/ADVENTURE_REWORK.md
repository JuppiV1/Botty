# Adventure rework

This update keeps the existing `a1`–`a30` timed adventure system and its item/loot reward flow.

## Stat requirement

Adventure power is the character's equipped damage plus equipped armor. This intentionally accounts for the trade-off between a two-handed weapon and a one-handed weapon with a shield. Class and race bonuses already included by `get_damage_armor_for` count toward the total.

The minimum target scales linearly from 5 at `a1` to 50 at `a30`:

`required = round(5 + (adventure_level - 1) * (45 / 29))`

This is a soft target, not an entry restriction. Players can attempt an adventure below the target, but their failure chance increases.

## Failure chance

`ratio = (equipped_damage + equipped_armor) / required`

`base_failure = clamp(50 - 45 * (ratio - 1), 5, 75)`

Existing luck, luck booster, and city adventure bonuses are then applied. Luck scales down failure chance, a luck booster reduces it by 25 percentage points, and city adventure bonuses reduce it by their existing percentage-point value. The final failure chance is always clamped to 5%–75%. The `adventures` overview uses the same calculation as adventure completion.

## Rewards

- Base gold increased from `20–60 × adventure_level` to `60–180 × adventure_level` (3×). Existing luck and money-booster effects remain.
- Base EXP increased from `250–500 × adventure_level` to `750–1500 × adventure_level` (3×).
- Existing equipment/loot selection, Ritualist loot bonus, guild bank share, marriage bonus, cooldowns, and sacrifice-related loot inventory remain unchanged.

## Failure consequences

Failure still increments the death counter and grants no adventure rewards. It does not remove equipped items or previously earned currency.
