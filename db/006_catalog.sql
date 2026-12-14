CREATE TABLE IF NOT EXISTS product_collections(product_id bigint NOT NULL REFERENCES products(id),collection_id bigint NOT NULL REFERENCES collections(id),PRIMARY KEY(product_id,collection_id));
CREATE TABLE IF NOT EXISTS product_images(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,product_id bigint NOT NULL REFERENCES products(id),alt_text text NOT NULL,content bytea NOT NULL,sha256 char(64) NOT NULL,approved_at timestamptz,sort_order integer NOT NULL DEFAULT 0,UNIQUE(product_id,sha256));
CREATE TABLE IF NOT EXISTS product_specs(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,product_id bigint NOT NULL REFERENCES products(id),label text NOT NULL,value text NOT NULL,document_id bigint NOT NULL REFERENCES documents(id),approved_at timestamptz NOT NULL DEFAULT now(),UNIQUE(product_id,label));
CREATE INDEX IF NOT EXISTS secondary_collections_idx ON product_collections(collection_id,product_id);
INSERT INTO schema_migrations(version) VALUES(6) ON CONFLICT DO NOTHING;
