-- Historical line descriptions cannot be reconstructed from today's catalog.
ALTER TABLE order_items
    ADD COLUMN name_snapshot text,
    ADD COLUMN pack_snapshot text;
INSERT INTO schema_migrations(version) VALUES (20);
