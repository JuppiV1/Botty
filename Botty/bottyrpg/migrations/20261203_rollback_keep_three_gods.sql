-- Roll back the profile affiliation cleanup performed by
-- 20261203_keep_three_gods.sql. Restore the matching God registry/config first.
-- This restores only God, Favor and Luck; unrelated profile data is untouched.
-- Run with: psql -U <db_user> -d <db_name> -f migrations/20261203_rollback_keep_three_gods.sql
BEGIN;

DO $$
BEGIN
    IF to_regclass('public.profile_god_cleanup_backup_20261203') IS NULL THEN
        RAISE EXCEPTION 'God cleanup backup table is missing; refusing rollback';
    END IF;
END $$;

UPDATE profile AS p
SET "god" = b."god",
    "favor" = b."favor",
    "luck" = b."luck"
FROM profile_god_cleanup_backup_20261203 AS b
WHERE p."user" = b."user";

COMMIT;
