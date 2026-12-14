CREATE TABLE IF NOT EXISTS suppliers(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,legal_name text NOT NULL,reference text UNIQUE NOT NULL,country_code char(2) REFERENCES country_registry(code),contact_email text,role text NOT NULL CHECK(role IN ('manufacturer','distributor','wholesaler','other')),status text NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','suspended')),review_notes text,created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS supplier_offers(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,supplier_id bigint NOT NULL REFERENCES suppliers(id),variant_id bigint NOT NULL REFERENCES variants(id),supplier_sku text NOT NULL,currency char(3) NOT NULL,unit_cost_minor bigint NOT NULL CHECK(unit_cost_minor>=0),minimum_qty integer NOT NULL CHECK(minimum_qty>0),lead_days integer CHECK(lead_days>=0),valid_until date NOT NULL,UNIQUE(supplier_id,variant_id,supplier_sku));
CREATE TABLE IF NOT EXISTS purchase_orders(id uuid PRIMARY KEY,supplier_id bigint NOT NULL REFERENCES suppliers(id),currency char(3) NOT NULL,status text NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','issued','received','cancelled')),reference text,created_by bigint NOT NULL REFERENCES staff(id),created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS purchase_items(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,po_id uuid NOT NULL REFERENCES purchase_orders(id),variant_id bigint NOT NULL REFERENCES variants(id),quantity integer NOT NULL CHECK(quantity>0),unit_cost_minor bigint NOT NULL CHECK(unit_cost_minor>=0),received_qty integer NOT NULL DEFAULT 0 CHECK(received_qty BETWEEN 0 AND quantity),UNIQUE(po_id,variant_id));
CREATE TABLE IF NOT EXISTS purchase_receipts(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,item_id bigint NOT NULL REFERENCES purchase_items(id),quantity integer NOT NULL CHECK(quantity>0),lot_reference text NOT NULL,receipt_reference text NOT NULL UNIQUE,staff_id bigint NOT NULL REFERENCES staff(id),received_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS inventory_movements(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,variant_id bigint NOT NULL REFERENCES variants(id),before_qty integer NOT NULL,after_qty integer NOT NULL,reason text NOT NULL,reference text,staff_id bigint REFERENCES staff(id),created_at timestamptz NOT NULL DEFAULT now());
CREATE OR REPLACE FUNCTION capture_inventory_movement() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF TG_OP='INSERT' THEN
   IF NEW.available_qty<>0 THEN INSERT INTO inventory_movements(variant_id,before_qty,after_qty,reason,reference) VALUES(NEW.id,0,NEW.available_qty,'opening_balance',NULL); END IF;
 ELSIF NEW.available_qty IS DISTINCT FROM OLD.available_qty THEN
   INSERT INTO inventory_movements(variant_id,before_qty,after_qty,reason,reference)
   VALUES(NEW.id,OLD.available_qty,NEW.available_qty,coalesce(nullif(current_setting('hfo.inventory_reason',true),''),'catalog_or_order_update'),nullif(current_setting('hfo.inventory_reference',true),''));
 END IF;
 RETURN NEW;
END;$$;
DROP TRIGGER IF EXISTS capture_stock_change ON variants;
CREATE TRIGGER capture_stock_change AFTER INSERT OR UPDATE OF available_qty ON variants FOR EACH ROW EXECUTE FUNCTION capture_inventory_movement();
INSERT INTO schema_migrations(version) VALUES(10) ON CONFLICT DO NOTHING;
