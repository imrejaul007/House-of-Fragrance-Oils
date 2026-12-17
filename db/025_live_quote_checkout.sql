-- Separate commercial payment attempts from test checkout. One attempt per confirmed quote.
CREATE TABLE live_quote_checkouts (
    order_id uuid PRIMARY KEY REFERENCES orders(id),
    attempt_key uuid UNIQUE NOT NULL,
    amount_minor bigint NOT NULL CHECK(amount_minor>0 AND amount_minor<=99999999),
    currency char(3) NOT NULL,
    authorized_by bigint NOT NULL REFERENCES staff(id),
    authorized_at timestamptz NOT NULL DEFAULT now(),
    status text NOT NULL DEFAULT 'authorized' CHECK(status IN ('authorized','creating','open','received','expired')),
    expires_unix bigint,
    provider_session text UNIQUE,
    checkout_url text,
    payment_intent text UNIQUE,
    received_at timestamptz,
    CHECK(status NOT IN ('open','received') OR provider_session IS NOT NULL),
    CHECK(status <> 'received' OR (payment_intent IS NOT NULL AND received_at IS NOT NULL))
);
CREATE TABLE live_quote_payment_events (
    event_id text PRIMARY KEY,
    order_id uuid NOT NULL REFERENCES orders(id),
    kind text NOT NULL,
    received_at timestamptz NOT NULL DEFAULT now()
);
INSERT INTO schema_migrations(version) VALUES(25);
