CREATE TABLE sourcing_messages (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    enquiry_id uuid NOT NULL REFERENCES enquiries(id),
    staff_id bigint REFERENCES staff(id),
    customer_id bigint REFERENCES customers(id),
    body text NOT NULL CHECK (length(body) BETWEEN 1 AND 2000),
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((staff_id IS NULL) <> (customer_id IS NULL))
);
CREATE INDEX sourcing_thread ON sourcing_messages(enquiry_id, id DESC);
CREATE INDEX sourcing_queue ON sourcing_messages(id DESC) WHERE customer_id IS NOT NULL;
INSERT INTO schema_migrations(version) VALUES (17);
