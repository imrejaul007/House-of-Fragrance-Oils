"""Run by the database owner, not by the web process."""
import os
from psycopg import sql
import psycopg

ROLE="house_fragrance_runtime"
READ_ONLY=("image_sizes","schema_migrations","departments","collections","staff","country_registry","source_intake_counts","source_unit_totals")
READ_WRITE=("stock_watches","return_requests","products","variants","documents","application_tests","batches","enquiries","enquiry_items","customers","orders","order_items","reviews","loyalty_ledger","login_limits","market_profiles","metrics_daily","wholesale_tiers","customer_verification_events","delivery_quotes","articles","account_codes","product_collections","product_images","product_specs","sandbox_checkouts","live_quote_checkouts","product_translations","favorites","redemption_requests","wholesale_accounts","suppliers","supplier_offers","purchase_orders","purchase_items","formulas","ifra_limits","candle_combinations")
def provision():
    password=os.environ.get("RUNTIME_DB_PASSWORD","")
    if len(password)<32:raise SystemExit("RUNTIME_DB_PASSWORD must have at least 32 characters")
    role=sql.Identifier(ROLE)
    with psycopg.connect() as c:
        if not c.execute("SELECT 1 FROM pg_roles WHERE rolname=%s",(ROLE,)).fetchone():
            c.execute(sql.SQL("CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {}").format(role,sql.Literal(password)))
        else:
            c.execute(sql.SQL("ALTER ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {}").format(role,sql.Literal(password)))
        # Revoke prior direct permissions before granting the explicit runtime set.
        c.execute(sql.SQL("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {}").format(role))
        c.execute(sql.SQL("REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM {}").format(role))
        c.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(role))
        c.execute(sql.SQL("REVOKE CREATE ON SCHEMA public FROM PUBLIC"))
        for name in READ_ONLY:
            c.execute(sql.SQL("GRANT SELECT ON TABLE {} TO {}").format(sql.Identifier(name),role))
        for name in READ_WRITE:
            c.execute(sql.SQL("GRANT SELECT, INSERT, UPDATE ON TABLE {} TO {}").format(sql.Identifier(name),role))
        c.execute(sql.SQL("GRANT SELECT, INSERT ON TABLE audit_events, sourcing_messages, message_notices, payment_events, live_quote_payment_events, refund_records, shipment_records, purchase_receipts, inventory_movements, formula_versions, document_supersessions TO {}").format(role))
        c.execute(sql.SQL("GRANT SELECT, INSERT, UPDATE(voided_at,voided_by,void_reference) ON TABLE invoice_records TO {}").format(role))
        c.execute(sql.SQL("GRANT SELECT, INSERT, UPDATE(status,reviewer_name,reviewed_by,reviewed_at,withdrawal_reason) ON TABLE research_studies TO {}").format(role))
        c.execute(sql.SQL("GRANT SELECT, INSERT, UPDATE(retired_at) ON TABLE direct_offers TO {}").format(role))
        c.execute(sql.SQL("GRANT SELECT, INSERT ON TABLE direct_offer_claims, bundle_offer_lines, bundle_offer_claims TO {}").format(role))
        c.execute(sql.SQL("GRANT SELECT, INSERT, UPDATE(retired_at) ON TABLE bundle_offers TO {}").format(role))
        c.execute(sql.SQL("GRANT DELETE ON TABLE enquiry_items, product_collections, formulas, formula_versions TO {}").format(role))
        c.execute(sql.SQL("GRANT SELECT ON TABLE staff_mfa TO {}").format(role))
        c.execute(sql.SQL("GRANT UPDATE(last_counter) ON TABLE staff_mfa TO {}").format(role))
        c.execute(sql.SQL("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {}").format(role))
    print("Runtime database privileges provisioned")
