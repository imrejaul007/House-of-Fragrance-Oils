-- Existing narrative observations have no machine-verifiable outcome.
ALTER TABLE application_tests
    ADD COLUMN outcome text NOT NULL DEFAULT 'unclassified'
        CHECK (outcome IN ('unclassified','passed','failed','inconclusive')),
    ADD COLUMN substrate text,
    ADD CONSTRAINT classified_test_context CHECK (
        outcome='unclassified' OR
        (substrate IS NOT NULL AND length(btrim(substrate)) BETWEEN 1 AND 200)
    );
INSERT INTO schema_migrations(version) VALUES (23);
