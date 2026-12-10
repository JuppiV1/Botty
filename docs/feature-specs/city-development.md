# City development — product requirements

**Status:** planned behavior for an independent BottyRPG implementation. This document is a feature specification, not evidence that these commands or systems currently exist.

## City construction

- Every city may construct any of four building types: thief, raid, trade, and adventure.
- City tiers range from 1 to 4. By default, construction slots equal the tier.
- A Game Master may override the slot count; the override persists independently of later tier changes.
- A building occupies one slot while its level is above zero. Upgrading an existing building does not consume another slot.
- Demolishing a building removes its level and passive bonus.
- Changing city ownership resets building levels, temporary buffs, and defenses.

## Temporary buffs

- Buff types are thief, raid, trade, and adventure.
- Buffs have a strength and an expiry time. Expired buffs must never affect gameplay.
- When multiple active buffs of the same type exist for one city, only the strongest applies; they do not stack.
- Planned limits: duration 1–10,080 minutes; strength greater than 0 and at most 500.
- Buff effects:
  - thief: adds percentage points to success chance.
  - raid: multiplies attack and defense by one plus strength divided by 100.
  - trade: multiplies merchant rewards by one plus strength divided by 100 and waives market tax while active.
  - adventure: reduces adventure duration and increases success bonus.

## Administration and player experience

Future Game Master tools should support creating, deleting, viewing, transferring, and configuring cities, buildings, slots, buffs, and defenses. Player-facing commands should show city information and allow construction, upgrades, and demolition subject to slot limits and permissions.

All state changes must be transactional, permission-checked, auditable, and covered by tests. Ownership transfer and deletion need explicit confirmation because they reset dependent state.
