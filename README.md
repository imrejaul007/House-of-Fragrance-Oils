# House of Fragrance Oils

Independent fragrance oils and maker-supply storefront, with a dedicated PostgreSQL-backed catalog and quote workflow. This is a staging release, not a live commercial store.

Run on the existing VPS with Docker Compose (see docs/VPS.md). Manual quote-to-order processing and staff-approved reward credits are supported; no automated payment, carrier, email, or redemption integration is active. The public catalog returns approved products only. All pages remain noindex; restrict staging access at the reverse proxy. Do not upload competitor assets or unverified specifications.

The original static prototype archive must be imported separately for byte-for-byte preservation; this repository contains a new database-backed implementation with the same department structure. See docs/ROADMAP.md for exact remaining work.
