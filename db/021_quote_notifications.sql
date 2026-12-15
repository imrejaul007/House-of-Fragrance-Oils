ALTER TABLE orders ADD COLUMN quote_notified_at timestamptz;
CREATE INDEX pending_quote_notices ON orders(created_at,id)
    WHERE status='draft' AND accepted_at IS NULL AND quote_notified_at IS NULL;
INSERT INTO schema_migrations(version) VALUES (21);
