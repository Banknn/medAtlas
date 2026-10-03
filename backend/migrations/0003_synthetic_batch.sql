-- depends: 0002_app_user
-- Owning module: synthetic (docs/DATA-MODEL.md section 3.17).
-- Provenance for synthetic data: which set of fixtures a subject or document came from. Deliberately
-- minimal in M2 (hand-authored fixtures only); the generator's seed and parameters arrive with the
-- synthetic data generator milestone.
CREATE TABLE synthetic_batch (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    label      text NOT NULL UNIQUE CHECK (length(btrim(label)) BETWEEN 1 AND 120),
    source     text NOT NULL CHECK (source IN ('hand_authored')),
    created_at timestamptz NOT NULL DEFAULT now()
);
