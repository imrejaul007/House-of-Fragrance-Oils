# House of Fragrance Oils

A Flask and PostgreSQL catalog for fragrance oils and maker supplies with product evidence, multilingual buying guides, private formula tools, sourcing requests and staff-managed quotations.

See the [portal profile, full collection list, services and launch plan](docs/PORTAL_GUIDE.md).

Start with [the audit follow-up and release checklist](docs/AUDIT_REMEDIATION.md). It supersedes older staging notes where they conflict. [VPS setup](docs/VPS.md), [acceptance criteria](docs/ACCEPTANCE.md) and [the historical roadmap](docs/ROADMAP.md) cover infrastructure and commercial dependencies.

The default deployment is staging and blocks indexing. Restrict staging access at the reverse proxy. Public mode requires a verified HTTPS origin and reviewed seller and commercial details. The live quotation checkout and limited fixed single-SKU and exact multi-SKU basket ordering modules are disabled by default. Enable only after commercial and provider acceptance; automatic carrier fulfillment and unrestricted multi-item checkout are not implemented. See [live checkout](docs/LIVE_QUOTE_CHECKOUT.md) and [fixed direct offers](docs/DIRECT_OFFERS.md) and [exact basket offers](docs/BUNDLE_OFFERS.md). Never upload unlicensed content or unsupported product claims.

Run tests only on a disposable database as in [.github/workflows/ci.yml](.github/workflows/ci.yml). Use the maintenance account to migrate, grant runtime access and backfill image sizes before upgrading existing storefronts.

The [master execution register](docs/UPGRADE_EXECUTION.md), [competitive upgrade register](docs/COMPETITIVE_UPGRADE.md) and read-only launch report (`docker compose exec -T app python launch_readiness.py`) separate source-code features from actual operating evidence.

See [Phase 1 readiness and the 24-oil sourcing pilot](docs/PILOT.md) for the private staging pages, evidence workflow and operating checks.

For an already verified private staging instance, see the optional [host-side staging poller](docs/STAGING_POLLER.md). It requires a one-time authorized host setup and is disabled by default.

The [private translation intake](docs/TRANSLATION_INTAKE.md) supports validated, exact-source bulk draft returns, using the existing source-change review safeguard.
