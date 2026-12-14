CREATE TABLE IF NOT EXISTS articles(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,slug text NOT NULL,language_code text NOT NULL DEFAULT 'en',title text NOT NULL,summary text NOT NULL,body text NOT NULL,source_notes text NOT NULL,author_name text NOT NULL,reviewer_name text,approved_at timestamptz,updated_at timestamptz NOT NULL DEFAULT now(),UNIQUE(slug,language_code));
ALTER TABLE documents ADD COLUMN IF NOT EXISTS reviewed_by bigint REFERENCES staff(id);
CREATE UNIQUE INDEX IF NOT EXISTS loyalty_order_credit_unique ON loyalty_ledger(order_id) WHERE points>0 AND reason='fulfilled order';
INSERT INTO schema_migrations(version) VALUES(4) ON CONFLICT DO NOTHING;
