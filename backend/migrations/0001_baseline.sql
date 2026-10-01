-- depends:
-- Baseline migration. Creates no domain tables.
-- It exists to prove that migrations apply cleanly from an empty database and to give the readiness
-- check a first migration to verify. Domain tables arrive with the milestones that use them.
DO $$ BEGIN NULL; END $$;
