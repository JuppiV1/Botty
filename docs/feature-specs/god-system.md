# God system — product requirements

**Status:** planned behavior for an independent BottyRPG implementation. No commands in this document are currently implemented.

## God identity and player appointment

- A God is a persistent game entity, not a Discord account.
- A God may have at most one appointed player, and a player may represent at most one God.
- Removing an appointment must not delete the God or its followers, configured luck range, monster identity, rewards, or raid identity.
- Followers choose a God, pray, and view their Favor.
- Player-Gods may manage the monster and raid associated with their God, subject to ownership checks.

## God Monsters

- Each God may have at most one configured God Monster.
- Monster rewards are tradable game items.
- Monster identity and ownership belong to the God entity, not to the appointed player's Discord ID.
- A monster is eligible for encounters only when its God exists, it is enabled, and at least one reward is configured.
- Eligible Gods should be selected dynamically; the system must not hardcode a maximum number of Gods.
- The follower's own God receives a 3x selection weight compared with each other eligible God.

## Weekly Luck and Favor

- A scheduled or explicitly authorized weekly calculation rolls each God's configured Luck range.
- Favor bonuses are applied according to the current ranking rules, then Favor is reset.
- Godless players use baseline Luck 1.00.
- Administrative overrides must be permission-gated and audited.

## Engineering requirements

Keep God identity, appointments, followers, Luck history, Favor, monster configuration, rewards, and raid configuration in separate domain records. Use database transactions for reassignment and weekly calculations. Add tests for uniqueness, unassignment, missing Gods, disabled monsters, and reward eligibility.
