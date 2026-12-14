CREATE TABLE IF NOT EXISTS country_registry(code char(2) PRIMARY KEY,name text NOT NULL);
CREATE TABLE IF NOT EXISTS product_translations(product_id bigint NOT NULL REFERENCES products(id),locale text NOT NULL,name text NOT NULL,description text NOT NULL,reviewer text,approved_at timestamptz,PRIMARY KEY(product_id,locale));
CREATE INDEX IF NOT EXISTS product_translation_locale_idx ON product_translations(locale,approved_at);
CREATE TABLE IF NOT EXISTS favorites(customer_id bigint NOT NULL REFERENCES customers(id),product_id bigint NOT NULL REFERENCES products(id),active boolean NOT NULL DEFAULT true,PRIMARY KEY(customer_id,product_id));
INSERT INTO schema_migrations(version) VALUES(8) ON CONFLICT DO NOTHING;
