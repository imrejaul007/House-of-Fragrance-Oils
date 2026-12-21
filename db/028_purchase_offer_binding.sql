-- Bind newly selected PO lines to the exact supplier offer.
-- Existing issued/received orders keep their historical snapshot. Unbound
-- legacy drafts must be reviewed and re-selected before an issue is recorded.
ALTER TABLE purchase_items ADD COLUMN IF NOT EXISTS source_offer_id bigint REFERENCES supplier_offers(id);
CREATE INDEX IF NOT EXISTS purchase_items_source_offer ON purchase_items(source_offer_id);
INSERT INTO schema_migrations(version) VALUES(28) ON CONFLICT DO NOTHING;
