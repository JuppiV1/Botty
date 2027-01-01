-- BottyRPG city development migration
-- Run once against the existing BottyRPG PostgreSQL database.
BEGIN;

ALTER TABLE public.city
    ADD COLUMN IF NOT EXISTS tier integer NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS building_slots integer NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS building_slots_custom boolean NOT NULL DEFAULT false;

ALTER TABLE public.city
    DROP CONSTRAINT IF EXISTS city_tier_check,
    ADD CONSTRAINT city_tier_check CHECK (tier BETWEEN 1 AND 4),
    DROP CONSTRAINT IF EXISTS city_building_slots_check,
    ADD CONSTRAINT city_building_slots_check CHECK (building_slots BETWEEN 0 AND 4);

-- Preserve the tier definitions currently present in config.toml.
UPDATE public.city SET tier=4, building_slots=4 WHERE name='Vopnafjor';
UPDATE public.city SET tier=3, building_slots=3 WHERE name IN ('Medriguen', 'Sulitere');
UPDATE public.city SET tier=2, building_slots=2 WHERE name IN ('Mopra', 'Setrond', 'Armeles');
UPDATE public.city SET tier=1, building_slots=1 WHERE name IN ('Weyeowen', 'Oltash', 'Kryvansk', 'Drutsk');

CREATE TABLE IF NOT EXISTS public.city_buffs (
    id bigserial PRIMARY KEY,
    city character varying(25) NOT NULL REFERENCES public.city(name) ON DELETE CASCADE,
    buff_type character varying(30) NOT NULL,
    strength numeric(8,2) NOT NULL CHECK (strength > 0 AND strength <= 500),
    started_at timestamp with time zone NOT NULL DEFAULT now(),
    expires_at timestamp with time zone NOT NULL,
    source character varying(100),
    CHECK (expires_at > started_at)
);

CREATE INDEX IF NOT EXISTS city_buffs_active_idx
    ON public.city_buffs (city, buff_type, expires_at);

COMMIT;
