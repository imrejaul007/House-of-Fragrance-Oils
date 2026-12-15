CREATE TABLE message_notices (
    message_id bigint PRIMARY KEY REFERENCES sourcing_messages(id),
    sent_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX recent_sourcing_messages ON sourcing_messages(created_at,id);
INSERT INTO schema_migrations(version) VALUES (19);
