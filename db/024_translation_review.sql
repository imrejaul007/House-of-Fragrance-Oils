-- Preserve translated copy but withdraw its approval when the source text changes.
CREATE FUNCTION invalidate_product_translation_review() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    UPDATE product_translations
       SET approved_at = NULL, reviewer = NULL
     WHERE product_id = NEW.id AND approved_at IS NOT NULL;
    RETURN NEW;
END;
$$;
CREATE TRIGGER product_translation_source_change
AFTER UPDATE OF name, description ON products
FOR EACH ROW WHEN (OLD.name IS DISTINCT FROM NEW.name OR OLD.description IS DISTINCT FROM NEW.description)
EXECUTE FUNCTION invalidate_product_translation_review();
INSERT INTO schema_migrations(version) VALUES (24);
