-- A purchase basis is independent of House pack size, weight and retail price.
CREATE TABLE source_unit_basis (
    reference text NOT NULL,
    source_code text NOT NULL,
    pdf_page integer NOT NULL CHECK (pdf_page > 0),
    basis text NOT NULL CHECK (basis IN ('kg','volume','unit-not-stated','no-price-listed')),
    has_name boolean NOT NULL,
    PRIMARY KEY (reference, source_code),
    FOREIGN KEY (reference,source_code) REFERENCES source_candidates(reference,source_code)
);
CREATE TABLE source_unit_confirmations (
    reference text NOT NULL,
    source_code text NOT NULL,
    amount numeric(12,3) NOT NULL CHECK (amount>0 AND amount<1000000000),
    unit text NOT NULL CHECK (unit IN ('g','kg','ml','L')),
    evidence text NOT NULL CHECK (char_length(btrim(evidence)) BETWEEN 1 AND 200),
    reviewer text NOT NULL CHECK (char_length(btrim(reviewer)) BETWEEN 1 AND 120),
    reviewed_on date NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (reference,source_code),
    FOREIGN KEY (reference,source_code) REFERENCES source_unit_basis(reference,source_code)
);
REVOKE ALL ON source_unit_basis,source_unit_confirmations FROM PUBLIC;

CREATE VIEW source_unit_totals WITH (security_barrier=true) AS
SELECT count(*) AS classified,
       count(*) FILTER (WHERE basis='kg') AS by_kg,
       count(*) FILTER (WHERE basis='volume') AS by_volume,
       count(*) FILTER (WHERE basis='unit-not-stated' AND u.unit IS NULL) AS unit_omitted,
       count(*) FILTER (WHERE basis='no-price-listed' AND u.unit IS NULL) AS names_only,
       count(*) FILTER (WHERE NOT has_name) AS unnamed,
       count(u.unit) AS confirmed,
       count(*) FILTER (WHERE l.product_id IS NULL) AS unmapped
FROM source_unit_basis b
LEFT JOIN source_unit_confirmations u USING(reference,source_code)
LEFT JOIN source_candidate_links l USING(reference,source_code);
REVOKE ALL ON source_unit_totals FROM PUBLIC;
INSERT INTO schema_migrations(version) VALUES(34);
