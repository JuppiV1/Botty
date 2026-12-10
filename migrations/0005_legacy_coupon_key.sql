-- The legacy coupon table's primary key is its code, not its serial ID.
-- Keep the serial ID as a non-unique source attribute; never reject valid source rows.
ALTER TABLE player_coupons
    DROP CONSTRAINT IF EXISTS player_coupons_legacy_coupon_id_key;
