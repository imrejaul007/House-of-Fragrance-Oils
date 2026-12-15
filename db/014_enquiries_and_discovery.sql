ALTER TABLE enquiries ADD COLUMN IF NOT EXISTS product_id bigint REFERENCES products(id),
  ADD COLUMN IF NOT EXISTS language_code text,
  ADD COLUMN IF NOT EXISTS submission_key text UNIQUE,
  ADD COLUMN IF NOT EXISTS channel text,
  ADD COLUMN IF NOT EXISTS landing text,
  ADD COLUMN IF NOT EXISTS market text,
  ADD COLUMN IF NOT EXISTS staff_notified_at timestamptz,
  ADD COLUMN IF NOT EXISTS receipt_sent_at timestamptz;
CREATE INDEX IF NOT EXISTS products_public_name ON products(name,id) WHERE state='approved';
CREATE INDEX IF NOT EXISTS active_variants_product ON variants(product_id,sku) WHERE active;
CREATE INDEX IF NOT EXISTS approved_product_images ON product_images(product_id,sort_order,id) WHERE approved_at IS NOT NULL;
CREATE INDEX IF NOT EXISTS document_current_product ON documents(product_id,expires_on) WHERE verified_at IS NOT NULL;
CREATE INDEX IF NOT EXISTS approved_application_lookup ON application_tests(product_id,application) WHERE approved_at IS NOT NULL;
CREATE INDEX IF NOT EXISTS visible_articles_by_title ON articles(title,id) WHERE approved_at IS NOT NULL;
CREATE INDEX IF NOT EXISTS enquiries_recent_channel ON enquiries(created_at,channel) WHERE channel IS NOT NULL;
INSERT INTO schema_migrations(version) VALUES(14) ON CONFLICT DO NOTHING;
