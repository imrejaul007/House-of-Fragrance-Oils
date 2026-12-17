# House of Fragrance Oils release status

## 17 December 2026

The commerce and discovery changes are staged in source. The production hostname, deployed revision and schema, restore records, sender delivery and commercial evidence still require verification. No third-party integration, live charge or public indexing follows from a passing test suite.

| Work area | Available for verification | External acceptance |
| --- | --- | --- |
| Discovery | Search 34 learning guides and 20 sourcing guides at /research/. The staging FAQ has 146 linked answers. Each follows its original page approval. | Review the originals, seller profile and required pages. Check /staff/readiness/editorial.csv after sign-in. |
| Destinations | Search 249 locations by name or code. Six additional guides cover Singapore, New Zealand, Kenya, Philippines, Malaysia and Ireland. | Check import sources before approval and verify freight per pack and destination. |
| Products | Staff review flags current evidence gaps, unavailable stock and failed tests. /staff/readiness/packs.json lists 100 packs per page. | Reconcile real packs, prices, photo rights, lots and applications. The 24 sourcing candidates remain private. |
| Operations | The staging upgrade checks for public settings before downtime and tests recovery before applying outstanding migrations. See [VPS procedures](VPS.md). | Verify the dedicated deployment, backup, HTTPS and notifications on the actual host. |
| Commerce | Basket, quote, reservation, messaging and reconciliation tests use disposable records. | Verify payment, shipping, tax, invoicing, return processing and authorized customer communications with the intended providers. |

The guest quotation path, private basket downloads, translation import and staff review are in source. See [commerce](COMMERCE.md) and [localization](LOCALIZATION.md). Apply migration 024 before starting this revision.

The [original prototype](../legacy-static/README.md) is isolated from the running store. Generated pages and fictional products remain excluded.

## Earlier milestones and backlog

The following code modules exist: database migrations and Docker roles; seven departments and 62 collections, product media approval, multi-collection assignment, bulk draft variant import, verified document/specification/test/batch records, search, SKU quick ordering, favorites and comparison; staff MFA, local accounts, TLS SMTP email verification and reset; wholesale applications, quote basket, quote creation/acceptance/expiry, stock reservation, actual freight quote records, externally reconciled payment/refund and shipment records; Stripe hosted test-only checkout and signed events; fulfilled-order reviews and staff-approved rewards and redemption requests; eight arithmetic tools and 16 starter guides; approved country pages, 249 country/territory reference entries and 13 non-English catalog UIs, translation approval, reciprocal product alternate links, editorial publishing, noindex sitemap and aggregate event counts.

Still missing or incomplete: physical VPS provisioning, production browser acceptance, polished full CandleScience feature-parity UI, verified inventory/photos/price tiers/safety docs, country-specific research/content and localized catalog data, full translated account/checkout/admin interface, live payment capture and refund APIs, automatic carrier quotes/labels/tracking, tax engine and legal invoices, supplier and manufacturer workflow, comprehensive product applications/facets and wick/IFRA selectors backed by evidence, consent-managed advertising pixels, external integrations and live SMTP. Manual reconciliation and test-only adapters are not equivalent to production gateway integration.

No fake documents, claims, shipping coverage, product prices or reviews. Keep staging private/noindex. Before launch run current CI, mobile/desktop E2E, independent security review, provider E2E, backup restore, actual commercial/technical evidence review, confirm terms and get explicit approval for public indexing and real payment. No paid services purchased. See docs/ACCEPTANCE.md.

Content update (2026-12-14): see docs/CONTENT_PHASES.md. All current catalog departments/collections now have original buying copy; learning studio expanded to 34 articles; 12 commercial pages, 12 regional sourcing guides, 8 calculator guidance blocks and glossary. Still missing: actual product-specific descriptions, reviewed translations, remaining country research, independent specialist approval, legal policies, authoritative evidence and launch verification. No indexing or live publishing authorized.

Additional content phase 5: buyer guidance in all 13 non-English starter catalog languages. Native editorial review and complete translated guides, products and account workflows remain outstanding.

Procurement update: supplier review, supplier offers, multi-line POs, partial receipt and inventory movement history implemented. Multi-warehouse, supplier portal and accounting integration remain pending.

Maker update: versioned private formula notebook and document-linked IFRA numerical comparison implemented; full regulatory assessment, wax/wick verified combinations and formula export pending.

Documented wick/wax finder implemented, matching only exact wax SKU and diameter against a reviewed actual test report and identified variants. No live evidence has been supplied. Supplier and formulation modules have separate regression tests.

Storefront update: responsive independent design refresh, enhanced material finder with notes/SKU search, documented application and stock/evidence filters, sorting, pagination and approved photos. Full browser visual review and design parity still pending.

Usability update: private formula JSON export with all versions and printable quotation records (explicitly not tax invoices); CI desktop/mobile browser smoke suite added. Full legal invoices, tax computation and live production browser verification remain pending.

Storefront UI rebuild: see docs/UI_REDESIGN.md. Public catalog/home/product shell redesigned with original illustration assets and verified catalog data. Production screenshots and genuine product photography remain required.

Global discovery: 249 ISO destination enquiry entries, 14 researched/draft market guides, read-only JSON discovery and experimental stateless MCP JSON-RPC tools. No live commercial or crawler access is implied. MCP client interoperability and production access controls require verification.

Customer UI consistency: shared storefront shell on basket, account, quick order, customer maker and public resource views; matching localized shell with RTL preserved. Bulk SKU ordering, quantity editing, stale-basket cleanup and account verification status are implemented. No live charge or shipment is enabled.

Quotation integrity: editable pre-quote enquiries, historical cancelled quotes, controlled replacement quotations and linked freight expiry. Migration 013 required. Commercial pricing, taxes and actual shipping still need staff/provider verification.

Deployment upgrade: migration runner validates contiguous history and applies missing versions only. Staging upgrade script performs project-scoped backup, migration, role and app checks; actual server execution and production verification remain external.
