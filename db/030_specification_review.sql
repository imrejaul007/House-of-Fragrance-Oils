-- Draft source-backed specification claims remain private until staff review.
ALTER TABLE product_specs ALTER COLUMN approved_at DROP NOT NULL;
ALTER TABLE product_specs ALTER COLUMN approved_at DROP DEFAULT;
ALTER TABLE product_specs ADD COLUMN IF NOT EXISTS reviewed_by bigint REFERENCES staff(id);
INSERT INTO schema_migrations(version) VALUES(30) ON CONFLICT DO NOTHING;
