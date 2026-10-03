-- depends: 0001_baseline
-- Owning module: user (docs/DATA-MODEL.md section 3.19).
-- The minimal identity that uploads and (later) reviews are attributed to. Until authentication exists
-- (M19) there is exactly one seeded local user, resolved in one place in the backend (platform/actor.py).
-- The fixed id below must match LOCAL_USER_ID there; a test checks that they agree.
CREATE TABLE app_user (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    display_name text NOT NULL CHECK (length(btrim(display_name)) BETWEEN 1 AND 120),
    created_at   timestamptz NOT NULL DEFAULT now()
);

INSERT INTO app_user (id, display_name)
VALUES ('00000000-0000-4000-8000-000000000001', 'Local user');
