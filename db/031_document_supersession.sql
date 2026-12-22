-- Preserve explicit replacement decisions independently of current document visibility.
CREATE TABLE document_supersessions (
    old_document_id bigint PRIMARY KEY REFERENCES documents(id),
    replacement_document_id bigint NOT NULL REFERENCES documents(id),
    previous_verified_at timestamptz NOT NULL,
    previous_reviewed_by bigint REFERENCES staff(id),
    decided_by bigint NOT NULL REFERENCES staff(id),
    decided_at timestamptz NOT NULL DEFAULT now(),
    reason text NOT NULL CHECK (char_length(btrim(reason)) BETWEEN 1 AND 1200),
    CHECK (old_document_id<>replacement_document_id)
);
CREATE INDEX document_supersessions_replacement_idx ON document_supersessions(replacement_document_id);
CREATE FUNCTION prevent_superseded_document_verification() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.verified_at IS NOT NULL AND EXISTS(
        SELECT 1 FROM document_supersessions WHERE old_document_id=NEW.id
    ) THEN
        RAISE EXCEPTION 'Superseded document cannot be reverified' USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER document_supersession_guard BEFORE UPDATE OF verified_at ON documents
FOR EACH ROW EXECUTE FUNCTION prevent_superseded_document_verification();
INSERT INTO schema_migrations(version) VALUES(31);
