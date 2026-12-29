"""Read-only release evidence summary. No customer data, credentials or private references."""
import json
import os
from pathlib import Path
from flask import jsonify
from operations import bp, db, staff_required
import release
import catalog
import live_checkout
import direct_offers
import bundle_offers
from content_library import GUIDE_CONTENT, MARKET_GUIDES, TOOL_CONTENT, LOCALIZED_BUYING, GLOSSARY, PROJECT_CONTENT
from taxonomy import GROUPS
from resource_center import questions
from release_gates import migration_status, classify_catalogue_issues

def snapshot(c):
    expected=sorted(int(p.name.split("_",1)[0]) for p in (Path(__file__).resolve().parent/"db").glob("*.sql"))
    registry=c.execute("SELECT to_regclass(\'schema_migrations\') IS NOT NULL AS present").fetchone()["present"]
    actual=[r["version"] for r in c.execute("SELECT version FROM schema_migrations ORDER BY version")] if registry else []
    schema=migration_status(expected,actual,registry_present=registry)
    counts={}
    issue_summary=[]
    if schema['ready']:
        counts=c.execute("""SELECT
            (SELECT count(*) FROM products WHERE state='draft') AS draft_products,
            (SELECT count(*) FROM products WHERE state='approved') AS approved_products,
            (SELECT count(*) FROM products p WHERE """+release.product_condition()+""") AS eligible_products,
            (SELECT count(*) FROM variants v JOIN products p ON p.id=v.product_id WHERE v.active AND p.state='approved') AS approved_active_packs,
            (SELECT count(*) FROM variants v JOIN products p ON p.id=v.product_id WHERE v.active AND v.available_qty>0 AND p.state='approved') AS recorded_stock_packs,
            (SELECT count(*) FROM variants v JOIN products p ON p.id=v.product_id WHERE v.active AND v.price_minor>0 AND btrim(v.currency)<>'' AND p.state='approved') AS priced_packs,
            (SELECT count(DISTINCT p.id) FROM product_images i JOIN products p ON p.id=i.product_id WHERE i.approved_at IS NOT NULL AND btrim(i.alt_text)<>'' AND p.state='approved') AS approved_products_with_photo,
            (SELECT count(*) FROM documents x JOIN products p ON p.id=x.product_id WHERE p.state='approved' AND """+catalog.CURRENT+""") AS current_reviewed_documents,
            (SELECT count(*) FROM product_translations t JOIN products p ON p.id=t.product_id WHERE t.approved_at IS NOT NULL AND p.state='approved') AS approved_product_translations,
            (SELECT count(*) FROM research_studies WHERE status='published') AS reviewed_completed_studies,
            (SELECT count(*) FROM direct_offers WHERE retired_at IS NULL AND valid_until>=current_date) AS recorded_current_direct_offers,
            (SELECT count(*) FROM direct_offer_claims a JOIN orders o ON o.id=a.order_id WHERE o.status='confirmed' AND o.quote_expires_at<=now()) AS expired_unpaid_direct_orders,
            (SELECT count(*) FROM bundle_offers WHERE retired_at IS NULL AND valid_until>=current_date) AS recorded_current_bundle_offers,
            (SELECT count(*) FROM bundle_offer_claims a JOIN orders o ON o.id=a.order_id WHERE o.status='confirmed' AND o.quote_expires_at<=now()) AS expired_unpaid_bundle_orders
        """).fetchone()
        counts=dict(counts)
        # Source intake is deliberately separate from sale products. Report it
        # explicitly so an empty private master package cannot be mistaken for
        # a reconciled catalogue.
        intake_counts=c.execute("SELECT source_intakes,source_rows,source_candidates,reviewed_source_links FROM public.source_intake_counts").fetchone()
        counts.update(dict(intake_counts))
        units = c.execute("SELECT * FROM public.source_unit_totals").fetchone()
        counts.update({"source_"+k:v for k,v in units.items()})
        counts["source_units_pending"] = units["unit_omitted"] + units["names_only"]
        from readiness import catalogue_stats
        review_totals,issue_summary=catalogue_stats(c)
        counts['approved_products_with_review_flags']=review_totals['published_flags']
    # Structural evidence only: approval hashes and data counts do not prove
    # supplier truth, carrier acceptance, current inventory or actual deployment.
    required=("seller","/about/","/policies/","/samples/","/wholesale/")
    missing=[p for p in required if not release.review(p)]
    def coverage(prefix,keys,suffix="/"):
        return dict(total=len(keys),reviewed=sum(bool(release.review(prefix+k+suffix)) for k in keys))
    content=dict(learning=coverage("/learn/",GUIDE_CONTENT),markets=coverage("/market-guides/",MARKET_GUIDES),
        projects=coverage("/projects/",PROJECT_CONTENT),calculators=coverage("/tools/",TOOL_CONTENT),localized_buying=coverage("/l/",LOCALIZED_BUYING,"/buying-guide/"),
        collections=dict(total=sum(len(v) for v in GROUPS.values()),reviewed=sum(bool(release.review(p)) for p in release.COLLECTIONS if p.count("/")>3)),
        glossary_terms=len(GLOSSARY),visible_faq_entries=len(list(questions())))
    gates=[]
    if not schema["ready"]:gates.append("database_migrations")
    if release.seller_issues() or missing:gates.append("seller_and_required_policy_review")
    if not release.origin():gates.append("https_origin_configuration")
    review_gates=classify_catalogue_issues(issue_summary)
    if schema['ready']:
        if not counts["source_candidates"]:
            gates.append("private_master_intake")
        if counts["source_candidates"] and not counts["source_classified"]:
            gates.append("source_unit_reconciliation")
        if counts["source_candidates"] and not counts["reviewed_source_links"]:
            gates.append("reviewed_source_links")
        if not counts["eligible_products"] or not counts["recorded_stock_packs"]:gates.append("approved_catalogue_and_stock")
        if not counts["priced_packs"]:gates.append("approved_pack_pricing")
        if counts["approved_products_with_photo"]<counts["approved_products"]:gates.append("approved_product_photography")
        if not counts["current_reviewed_documents"]:gates.append("technical_evidence")
        if review_gates['blocking']:gates.append('approved_catalogue_review')
    return dict(schema=schema,catalogue_checked=schema["ready"],catalogue_gate_details=review_gates,release=dict(public_mode=release.live(),
        https_origin_configured=bool(release.origin()),missing_seller_fields=release.seller_issues(),
        missing_required_reviews=missing,live_checkout_configured=live_checkout.enabled(),
        direct_offers_configured=direct_offers.enabled(),bundle_offers_configured=bundle_offers.enabled()),
        counts=counts,content=content,catalogue_review_flags=issue_summary,code_gate_failures=gates,
        external_acceptance_required=["Actual stock/price reconciliation","Seller policy and specialist evidence review",
        "Hosting, DNS, TLS, proxy and external health checks","Provider and freight acceptance","Native editorial review",
        "Production indexing and monitoring"],
        note="Read-only structural report, not approval to publish. An empty code gate list does not establish production readiness.")

@bp.get("/staff/readiness/launch.json")
@staff_required
def launch_report():
    with db() as c:
        c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        report=snapshot(c)
    response=jsonify(report)
    response.headers["Cache-Control"]="private, no-store"
    return response

if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--require-code-gates",action="store_true")
    args=parser.parse_args()
    with db() as c:
        c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        report=snapshot(c)
    print(json.dumps(report,indent=2))
    raise SystemExit(1 if args.require_code_gates and report["code_gate_failures"] else 0)

