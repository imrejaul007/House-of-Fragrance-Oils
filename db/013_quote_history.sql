-- Preserve all historical quotes; only one non-cancelled order per enquiry.
ALTER TABLE orders DROP CONSTRAINT IF EXISTS orders_enquiry_id_key;
CREATE UNIQUE INDEX IF NOT EXISTS orders_active_enquiry_unique ON orders(enquiry_id) WHERE status<>'cancelled';
ALTER TABLE orders ADD COLUMN IF NOT EXISTS freight_quote_id bigint REFERENCES delivery_quotes(id);
INSERT INTO schema_migrations(version) VALUES(13) ON CONFLICT DO NOTHING;
