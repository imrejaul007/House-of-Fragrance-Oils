-- A translation approval is valid only for the English name and description
-- the reviewer saw. Retain the translated text as a draft on source edits.
CREATE FUNCTION public.withdraw_stale_product_translations()
RETURNS trigger LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog, public
AS $$
BEGIN
    UPDATE public.product_translations
       SET approved_at = NULL, reviewer = NULL
     WHERE product_id = NEW.id AND approved_at IS NOT NULL;
    RETURN NEW;
END;
$$;

CREATE TRIGGER product_translation_source_change
AFTER UPDATE OF name, description ON public.products
FOR EACH ROW
WHEN (OLD.name IS DISTINCT FROM NEW.name OR OLD.description IS DISTINCT FROM NEW.description)
EXECUTE FUNCTION public.withdraw_stale_product_translations();

-- Pre-existing approvals have no provable source snapshot. Preserve their
-- text but ask staff to re-review once under the new safeguard.
UPDATE public.product_translations
   SET approved_at = NULL, reviewer = NULL
 WHERE approved_at IS NOT NULL;

INSERT INTO schema_migrations(version) VALUES(33);
