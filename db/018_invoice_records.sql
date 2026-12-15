-- The issued invoice belongs to the external accounting system.
CREATE TABLE invoice_records (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id uuid NOT NULL REFERENCES orders(id),
    reference text NOT NULL UNIQUE CHECK (length(reference) BETWEEN 1 AND 120),
    issued_on date NOT NULL,
    currency char(3) NOT NULL,
    total_minor bigint NOT NULL CHECK (total_minor >= 0),
    tax_minor bigint NOT NULL CHECK (tax_minor >= 0 AND tax_minor <= total_minor),
    staff_id bigint NOT NULL REFERENCES staff(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    voided_at timestamptz,
    voided_by bigint REFERENCES staff(id),
    void_reference text,
    CHECK ((voided_at IS NULL AND voided_by IS NULL AND void_reference IS NULL)
        OR (voided_at IS NOT NULL AND voided_by IS NOT NULL AND void_reference IS NOT NULL))
);
CREATE UNIQUE INDEX single_current_invoice ON invoice_records(order_id) WHERE voided_at IS NULL;
CREATE INDEX invoice_history ON invoice_records(order_id,id);
INSERT INTO schema_migrations(version) VALUES (18);
