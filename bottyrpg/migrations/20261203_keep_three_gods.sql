-- BottyRPG: retain only the three approved Gods.
-- Run once with: psql -U <db_user> -d <db_name> -f migrations/20261203_keep_three_gods.sql
-- The backup table preserves the God-related fields for affected profiles before cleanup.
BEGIN;

CREATE TABLE IF NOT EXISTS profile_god_cleanup_backup_20261203 AS
SELECT "user", "god", "favor", "luck"
FROM profile
WHERE "god" IS NOT NULL
  AND lower(trim("god")) NOT IN ('god of jupiter', 'the dick lord', 'botty');

-- Only God affiliation, Favor and Luck are changed. Character and item data remain intact.
UPDATE profile
SET "god" = NULL,
    "favor" = 0,
    "luck" = 1.0
WHERE "god" IS NOT NULL
  AND lower(trim("god")) NOT IN ('god of jupiter', 'the dick lord', 'botty');

-- Canonicalize Jupiter's display name without changing the surviving followers' Favor or Luck.
UPDATE profile
SET "god" = 'God of Jupiter'
WHERE lower(trim("god")) = 'god of jupiter';

COMMIT;
