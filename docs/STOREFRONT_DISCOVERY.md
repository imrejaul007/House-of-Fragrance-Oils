# Phase 02A — Search and application discovery

The shared English storefront header now uses a debounced, same-origin
suggestion panel. The regular search form remains functional without JavaScript.
The panel uses native links, Tab navigation, ArrowDown to the first result,
Escape dismissal, focus-out dismissal and a full-search fallback. It cancels
stale requests, renders text as text, and does not save search histories.

`GET /api/storefront/suggestions?q=...` requires one query of at most 120
characters. Queries shorter than two characters or longer than eight terms
return an empty quick-result list. The normal shop search supports longer
queries. The endpoint reuses the current catalogue search, exact-SKU ranking
and publication conditions. It returns at most five products and five
navigation entries (collections, projects, reviewed learning guides).
Live collection suggestions require the existing copy review; public guide
suggestions obey the release manifest. No prices, customer data, stock
guarantees or draft products are returned. The query runs in a read-only
transaction with a local statement timeout; responses are no-store and noindex.
The existing reverse proxy must still enforce production rate limits.
Full catalogue load testing and general fuzzy search remain future work.

The homepage introduces all six existing project checklists near the top,
using existing illustrative department images without new stock claims.
Department navigation, existing scent-family cards, reviewed recent materials
and quote workflows remain intact. The previous duplicate project list is
removed. The existing illustrations are not product photographs.

Acceptance: verify exact SKU, draft/archive exclusion, query bounds, release
review gating, keyboard and mobile interaction, no horizontal overflow,
and no-JavaScript fallback. Run disposable CI; review actual screenshots
and external production performance separately. No production deployment,
public indexing, payment settings, catalogue records or pricing changed.
