# Hunting — product requirements

**Status:** planned behavior for an independent BottyRPG implementation. This document describes intended game rules, not a currently available cog or command set.

## Player progression and encounters

- Hunting has progression, experience, win/loss counters, a cooldown, and a separate inventory of hunting materials.
- The proposed shared encounter cooldown is 30 minutes.
- At level 1 with Luck 1.00, the baseline rarity weights are:

| Rarity | Weight |
|---|---:|
| Normal | 40 |
| Rare | 30 |
| Epic | 15 |
| Elite | 5 |
| Super | 3 |
| Legendary | 2 |
| God | 5 |

- The distribution interpolates linearly toward level 30: 10 / 25 / 20 / 12 / 10 / 10 / 13.
- Luck separately weights higher rarities, then eligible weights are normalized to 100%.
- If there are no eligible God Monsters, the God weight is removed and redistributed.
- Normal, Rare, and Epic encounters use a stat-based success roll. Elite, Super, Legendary, and God encounters use turn-based Attack / Defend / Recover combat.
- Hunting should use the character's effective combat stats, including equipment, class/race effects, raid modifiers, and applicable city bonuses.
- Failure gives no rewards and increments only Hunting losses. It must not increase character deaths, injure the character, or remove equipment. Pets are not Hunting rewards.

## God Monster encounters

- Each God may configure at most one monster with HP, attack, defense, description, and rewards.
- A monster is eligible only when its God exists, it is enabled, and it has at least one reward.
- Eligible Gods begin with equal selection weight; the player's own God receives a 3x weight.
- Selection must be dynamic and respect Discord component limits through pagination.

## Hunting marketplace

- Hunting materials are separate from equipment and may be traded through listings or direct offers.
- The proposed completed-transaction fee is 5%; the buyer pays the listed amount and the seller receives the remainder.
- A player may have at most one active listing for a given material item.
- A buyer may have at most one open offer per item.
- Listing, purchase, offer acceptance, cancellation, and fee deduction must be atomic and idempotent.
- Validate ownership and price on every transaction; never trust stale interaction state.

## Engineering requirements

Use separate persistence domains for hunting progression, drops, monsters, listings, and offers. Test cooldown concurrency, reward eligibility, ownership, market uniqueness, offer lifecycle, fee accounting, and rollback behavior.
