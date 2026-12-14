# Release acceptance and production dependencies

CI uses disposable PostgreSQL and fixture customers, orders, documents and reviews. Nothing from CI is production data. The integration suite checks migration idempotence, draft isolation, route rendering, CSRF, buyer and staff sessions, quote pricing, verification gates, stock reservation, repeated confirmation rejection, manually reconciled payment and dispatch, review moderation, duplicate reward credits and staging sitemap.

Production gate: successful CI for exact deployed SHA; independent browser tests (desktop/mobile); restore test; server capacity, access control, HTTPS; legal business identity and privacy/returns terms; verified source catalog/photos; product-specific SDS/IFRA/COA evidence; audited carrier/tax/payment contracts; independent account recovery, SMTP verification and staff MFA; least-privilege DB credentials; monitored logging and data retention; country-specific content with source review; SEO release approval. Until then keep private, noindex, no payment capture and no automatic dispatch.

Deployment: use docs/VPS.md on the authorized host. This repository does not provision a cloud service by itself. No paid services were purchased. A live URL or database must be confirmed on the actual VPS.
