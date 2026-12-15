ALTER TABLE wholesale_tiers ADD COLUMN retired_at timestamptz;
INSERT INTO schema_migrations(version) VALUES (22);
