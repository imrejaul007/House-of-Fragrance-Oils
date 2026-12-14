# Implementation and launch gaps

Implemented: 7 departments/62 subcollections, database schema for catalog, variants, batches, documents, tests, enquiries, customers, orders, reviews and loyalty; server-rendered catalog, search, product and learning routes; 4 arithmetic calculators, quote enquiry persistence, noindex, health probe and Docker deployment instructions.

Not yet implemented: byte-for-byte import of original 123-page static archive and original example products; full faceted finder, multi-item cart and quick order, CSV export, product photography, real inventory, authenticated admin/customer portals, product upload/import and evidence approval workflows, document download storage, price tiers, tax, payments, shipping, order fulfillment, email notification, review collection, loyalty redemption, analytics, production search indexing, country-localized content. Schema tables alone do not implement these features.

Prior audit and static prototype remain separate downloadable artifacts. Never publish fictional reviews, safety claims, prices or stock. Original descriptions, licensed photography and actual supplier documentation are required.

Acceptance: database migration twice is idempotent, exactly 62 collections exist, draft products never appear in public API or search, approved product appears, invalid/oversized enquiry rejected, valid enquiry writes exactly one row, cross-site request fails, no PII logged or published, documents show only verified metadata, noindex on all responses, HTTPS access restrictions in place, backup/restore and rollback tested. Do not claim launch readiness until these are run against the VPS.
