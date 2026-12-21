-- Immutable multi-pack offers: exact basket, reviewed freight and commercial terms.
CREATE TABLE bundle_offers (
    id uuid PRIMARY KEY,
    basket_key char(64) NOT NULL CHECK(basket_key ~ '^[0-9a-f]{64}$'),
    line_count integer NOT NULL CHECK(line_count BETWEEN 2 AND 15),
    merchandise_minor bigint NOT NULL CHECK(merchandise_minor>=30000),
    shipping_minor bigint NOT NULL CHECK(shipping_minor>=0),
    tax_minor bigint NOT NULL CHECK(tax_minor>=0),
    country_code char(2) NOT NULL REFERENCES country_registry(code),
    postal_code text NOT NULL,
    carrier text NOT NULL,
    service text NOT NULL,
    carrier_reference text NOT NULL,
    terms_reference text NOT NULL,
    delivery_terms text NOT NULL,
    valid_until date NOT NULL,
    approved_by bigint NOT NULL REFERENCES staff(id),
    approved_at timestamptz NOT NULL DEFAULT now(),
    retired_at timestamptz,
    CHECK(merchandise_minor+shipping_minor+tax_minor<=99999999)
);
CREATE INDEX bundle_offers_match ON bundle_offers(basket_key,valid_until) WHERE retired_at IS NULL;
CREATE TABLE bundle_offer_lines (
    offer_id uuid NOT NULL REFERENCES bundle_offers(id),
    variant_id bigint NOT NULL REFERENCES variants(id),
    product_id bigint NOT NULL REFERENCES products(id),
    sku_snapshot text NOT NULL,
    name_snapshot text NOT NULL,
    pack_snapshot text NOT NULL,
    pack_volume_ml integer NOT NULL CHECK(pack_volume_ml BETWEEN 1 AND 100000),
    quantity integer NOT NULL CHECK(quantity BETWEEN 1 AND 10000),
    unit_price_minor bigint NOT NULL CHECK(unit_price_minor BETWEEN 1 AND 99999999),
    PRIMARY KEY(offer_id,variant_id)
);
CREATE TABLE bundle_offer_claims (
    offer_id uuid NOT NULL REFERENCES bundle_offers(id),
    customer_id bigint NOT NULL REFERENCES customers(id),
    order_id uuid UNIQUE NOT NULL REFERENCES orders(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(offer_id,customer_id)
);
INSERT INTO schema_migrations(version) VALUES(29);
