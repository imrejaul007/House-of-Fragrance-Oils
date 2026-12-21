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

The homepage introduces all six existing project checklists after the department and recent-material sections,
using existing illustrative department images without new stock claims.
Department navigation, existing scent-family cards, reviewed recent materials
and quote workflows remain intact. The previous duplicate project list is
removed. The existing illustrations are not product photographs.

Acceptance: verify exact SKU, draft/archive exclusion, query bounds, release
review gating, keyboard and mobile interaction, no horizontal overflow,
and no-JavaScript fallback. Run disposable CI; review actual screenshots
and external production performance separately. No production deployment,
public indexing, payment settings, catalogue records or pricing changed.

## Phase 02B — Collection browsing

The original shopping-first order is restored after the Phase 02A CI regression:
department navigation and reviewed recent materials precede project checklists.
The existing homepage hierarchy test is unchanged.

The English shop, finder and collection listings now show the exact matching
product count and displayed result range from a SQL window count, with the
same publication and facet predicates as the page rows. The count is opt-in
for HTML; existing discovery API response fields remain unchanged.
Rows and scoped facets are read under one read-only repeatable-read transaction.
Out-of-range pagination remains a 404. The count may add database work on large
catalogues; verify production latency and query plans before launch.

Search defaults to relevance when a text query is present: exact active SKU
remains first, followed by exact name, name prefix, name substring, then other
existing token/synonym matches. Explicit alphabetical A–Z/Z–A, recent and
recorded-stock sorting are available; stock sorting refers only to recorded
inventory and the chosen pack, not a delivery guarantee. Explicit name sort
is preserved across search pagination. No cross-currency price ordering,
unverified popularity or unsupported fuzzy matches are added.

New filters: recorded origin (two-letter country code) and approved product
photo with alt text. The existing application/test, pack, document, stock and
family constraints remain. Origin and photography are catalogue records,
not proof of manufacturing origin or product availability. Native collapsible
filters and removable applied-filter links work without JavaScript, and filtered
URLs remain non-indexable. The normal controls are open by default.

Acceptance: existing homepage regression unchanged, exact totals across
pagination, approved/draft separation, matching pack stock, approved photo
selection, origin, relevance and explicit sort preservation; browser tests
exercise native disclosure and removal of applied filters. Production load,
comprehensive accessibility and multi-select/price facets remain open.
