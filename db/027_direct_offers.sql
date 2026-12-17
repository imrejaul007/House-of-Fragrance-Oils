-- Explicitly approved single-SKU wholesale offers with fixed delivery and tax terms.
CREATE TABLE direct_offers (
    id uuid PRIMARY KEY,
    variant_id bigint NOT NULL REFERENCES variants(id),
    sku_snapshot text NOT NULL,
    name_snapshot text NOT NULL,
    pack_snapshot text NOT NULL,
    pack_volume_ml integer NOT NULL CHECK(pack_volume_ml BETWEEN 1 AND 100000),
    quantity integer NOT NULL CHECK(quantity BETWEEN 1 AND 10000),
    unit_price_minor bigint NOT NULL CHECK(unit_price_minor>0),
    country_code char(2) NOT NULL REFERENCES country_registry(code),
    postal_code text NOT NULL,
    shipping_minor bigint NOT NULL CHECK(shipping_minor>=0),
    tax_minor bigint NOT NULL CHECK(tax_minor>=0),
    carrier text NOT NULL,
    service text NOT NULL,
    carrier_reference text NOT NULL,
    terms_reference text NOT NULL,
    valid_until date NOT NULL,
    approved_by bigint NOT NULL REFERENCES staff(id),
    approved_at timestamptz NOT NULL DEFAULT now(),
    retired_at timestamptz,
    CHECK(pack_volume_ml::bigint*quantity>=100),
    CHECK(unit_price_minor*quantity>=30000),
    CHECK(unit_price_minor*quantity+shipping_minor+tax_minor<=99999999)
);
CREATE INDEX direct_offers_variant_idx ON direct_offers(variant_id,valid_until) WHERE retired_at IS NULL;
CREATE TABLE direct_offer_claims (
    offer_id uuid NOT NULL REFERENCES direct_offers(id),
    customer_id bigint NOT NULL REFERENCES customers(id),
    order_id uuid UNIQUE NOT NULL REFERENCES orders(id),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(offer_id,customer_id)
);
INSERT INTO schema_migrations(version) VALUES(27);
