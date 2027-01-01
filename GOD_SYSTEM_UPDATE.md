# BottyRPG God System Update

## Player-God administration (server Game Masters)

Use the bot's configured prefix before these command names:

- `gmgodassign <player> <god name>` — appoint a player to an existing God.
- `gmgodunassign <god name>` — remove the player appointment while preserving the God.
- `gmgodmonsterassign "<god name>" "<monster name>"` — link an existing God Monster to a God.
- `gmmakeluck` — run the weekly Luck calculation manually.
- `gmgodluck <god name> <0.10-3.00>` — set the current Luck of that God's followers immediately.

A God can have only one appointed player, and a player can represent only one God.
Unassigning a player does not delete the God. Existing followers, weekly Luck range,
God Monster identity, rewards and God Raid identity remain associated with the God.

## Player commands

Players continue choosing their own God with `follow`, praying with `pray`,
and viewing their Favor with `favor`. Player-Gods can manage their own God Monster
with `godmonster` and start their own configured God Raid with `godspawn`.

God Monster items remain tradable. The God Monster is linked to the God name,
not the appointed player's Discord ID.

## Weekly Luck

`gmmakeluck` is a Game Master-triggered weekly calculation. It rolls each God's
configured Luck range, applies the existing top-25 Favor bonuses, resets Favor,
and sets Godless players to 1.00 Luck. It is not an automatic scheduler.
