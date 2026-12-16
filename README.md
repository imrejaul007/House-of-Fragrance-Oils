# House of Fragrance Oils

A Flask and PostgreSQL catalog for fragrance oils and maker supplies with product evidence, multilingual buying guides, private formula tools, sourcing requests and staff-managed quotations.

See the [portal profile, full collection list, services and launch plan](docs/PORTAL_GUIDE.md).

Start with [the audit follow-up and release checklist](docs/AUDIT_REMEDIATION.md). It supersedes older staging notes where they conflict. [VPS setup](docs/VPS.md), [acceptance criteria](docs/ACCEPTANCE.md) and [the historical roadmap](docs/ROADMAP.md) cover infrastructure and commercial dependencies.

The default deployment is staging and blocks indexing. Restrict staging access at the reverse proxy. Public mode requires a verified HTTPS origin and reviewed seller and commercial details. Real payments and automatic carrier fulfillment are outside this quote-only release. Never upload unlicensed content or unsupported product claims.

Run tests only on a disposable database as in [.github/workflows/ci.yml](.github/workflows/ci.yml). Use the maintenance account to migrate, grant runtime access and backfill image sizes before upgrading existing storefronts.

See [Phase 1 readiness and the 24-oil sourcing pilot](docs/PILOT.md) for the private staging pages, evidence workflow and operating checks.
