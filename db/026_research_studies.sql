-- Reviewed original study records. Proposed protocols stay in the editorial library.
CREATE TABLE research_studies (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    slug text UNIQUE NOT NULL CHECK(slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$' AND length(slug)<=120),
    title text NOT NULL CHECK(length(btrim(title)) BETWEEN 1 AND 200),
    abstract text NOT NULL CHECK(length(btrim(abstract)) BETWEEN 1 AND 600),
    topic text NOT NULL,
    author_name text NOT NULL,
    conducted_on date NOT NULL,
    materials text NOT NULL,
    method text NOT NULL,
    results text NOT NULL,
    limitations text NOT NULL,
    references_text text NOT NULL,
    evidence_reference text NOT NULL,
    dataset jsonb NOT NULL CHECK(jsonb_typeof(dataset)='array' AND jsonb_array_length(dataset) BETWEEN 1 AND 100),
    created_by bigint NOT NULL REFERENCES staff(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    status text NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','published','withdrawn')),
    reviewer_name text,
    reviewed_by bigint REFERENCES staff(id),
    reviewed_at timestamptz,
    withdrawal_reason text,
    CHECK(reviewed_by IS NULL OR reviewed_by<>created_by),
    CHECK(status<>'published' OR (reviewed_by IS NOT NULL AND length(btrim(reviewer_name))>0 AND reviewed_at IS NOT NULL))
);
CREATE INDEX research_studies_status_idx ON research_studies(status,slug);
INSERT INTO schema_migrations(version) VALUES(26);
