-- Source intake is maintenance-only. These records are not the sale catalogue.
CREATE TABLE source_intakes (
    reference text PRIMARY KEY CHECK (reference ~ '^[a-z0-9][a-z0-9._-]{0,79}$'),
    sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    row_count integer NOT NULL CHECK (row_count BETWEEN 1 AND 10000),
    imported_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE source_candidates (
    reference text NOT NULL REFERENCES source_intakes(reference),
    source_row integer NOT NULL CHECK (source_row BETWEEN 1 AND 1000000),
    source_code text NOT NULL CHECK (source_code ~ '^[A-Za-z0-9][A-Za-z0-9-]{0,63}$'),
    source_label text NOT NULL CHECK (char_length(btrim(source_label)) BETWEEN 1 AND 200),
    PRIMARY KEY (reference,source_code),
    UNIQUE (reference,source_row)
);
CREATE TABLE source_candidate_links (
    reference text NOT NULL,
    source_code text NOT NULL,
    product_id bigint NOT NULL REFERENCES products(id),
    review_reference text NOT NULL CHECK (char_length(btrim(review_reference)) BETWEEN 1 AND 200),
    linked_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (reference,source_code),
    UNIQUE (reference,product_id),
    FOREIGN KEY (reference,source_code) REFERENCES source_candidates(reference,source_code)
);
REVOKE ALL ON source_intakes,source_candidates,source_candidate_links FROM PUBLIC;
INSERT INTO schema_migrations(version) VALUES(32);
