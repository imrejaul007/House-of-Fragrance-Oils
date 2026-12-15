CREATE TABLE stock_watches (
    customer_id bigint REFERENCES customers(id),
    variant_id bigint REFERENCES variants(id),
    active boolean NOT NULL DEFAULT true,
    requested_at timestamptz NOT NULL DEFAULT now(),
    sent_at timestamptz,
    PRIMARY KEY (customer_id, variant_id)
);
CREATE INDEX pending_watch ON stock_watches(requested_at) WHERE active AND sent_at IS NULL;

CREATE TABLE return_requests (
    id uuid PRIMARY KEY,
    order_id uuid NOT NULL REFERENCES orders(id),
    reason text NOT NULL CHECK (length(reason) BETWEEN 1 AND 1600),
    status text NOT NULL DEFAULT 'submitted'
        CHECK (status IN ('submitted','reviewing','authorized','declined','closed')),
    reply text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX one_open_return ON return_requests(order_id)
    WHERE status IN ('submitted','reviewing','authorized');
CREATE INDEX return_history ON return_requests(order_id, created_at DESC);
CREATE INDEX enquiry_history ON enquiries(email, created_at DESC);
INSERT INTO schema_migrations(version) VALUES (16);
