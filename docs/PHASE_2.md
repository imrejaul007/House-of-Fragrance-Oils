# Phase 2 • Browse, compare and request samples

## What can be reviewed

The home page links to paid samples and wholesale sourcing. The still life is an original generated illustration, delivered as responsive WebP. It must never stand in for an approved pack photograph. The two featured projects are editorial choices. The recent-material strip requires an approved photograph and a current document. It disappears when empty. No sales ranking is implied.

| Buyer task | Route | Acceptance check |
| --- | --- | --- |
| Start a sample request | /samples/ | The editable enquiry asks about pack, grade, delivery and documents. |
| Buy at scale | /wholesale/ | A separate brief asks for quantities, volume pricing and lead time. |
| Compare directions | /pilot/candle/ and /pilot/fine/ | On staging only, choose any subset or all 12. Each chosen reference appears once and the SKU field stays blank. |
| Match evidence | /collections/fragrance-oils/floral/ | Select a document, pack and application. Check that pagination preserves the child path. Clear restores that same collection. |
| Compare actual materials | /shop/ and /finder/ | Select up to four across pages in one tab. Check documents, outcomes and pack sizes. Skipped materials never enter the basket. |
| Prepare an exact request | /products/{slug}/ | The selected pack link carries its SKU and quantity. Stock time indicates when the record was read. It does not measure warehouse freshness. |

## Data and visibility

- The storefront, catalog API and read-only discovery tool share product eligibility and search. Use department plus collection slugs together in the API. Filters include pack, document, application, outcome, family, available and evidence. Pack matching ignores case and spaces. It never converts volume into weight.
- Product cards show two distinct published note labels when available and the first eligible pack by recorded weight, with unknown weights last. A missing weight cannot establish the smallest pack by volume. Stock status reflects the matching pack when a pack is selected.
- An approved report must belong to the material and be current to support an application. A failed result remains visible. The application and outcome filters must match one test. Text search alone does not imply a pass.
- Department and collection URLs enter the sitemap only where eligible products exist. Filtered results, comparisons, pilot pages and drafts stay out. Product JSON-LD has no synthetic offer.
- A comparison uses per-tab storage for up to four public slugs. Without it, the current results page can still submit a comparison. The server checks active variants, product ownership, quantity and existing basket limits before changing the session. No payment or reservation occurs.

## Verification and handoff

Run the repository staging workflow against the disposable PostgreSQL test database. The storefront suite includes 30 controlled searches with exact, partial, spelling, note, family, use, missing, pack and evidence cases. It exercises expired reports, invalid subsets, stale selections and all-or-nothing basket updates. The browser sweep checks 360, 390, 768 and 1440 CSS pixels and stores screenshots in the workflow artifacts. The hero resource budget is 240 KiB per selected image. The existing public-mode fixture crawler checks sitemap destinations, canonicals, indexability, alternate languages and product markup. These are synthetic checks.

| Owner | Remaining sign-off | Evidence to retain privately |
| --- | --- | --- |
| Catalog | Match each trial reference to the approved House grade and sellable pack | SKU, pack basis, active quantity, dated stock check, approved photos and reorder code |
| Technical reviewer | Verify each application, source and limitation separately | Current document revisions, method, conditions, observed results, reviewer and date |
| Editorial | Review eight collection worksheets and six guides against the matched catalog | Reviewed content digests, reviewer and date |
| Sales | Confirm contact, dispatch, privacy process, response window and separate set offers | Seller approval, terms, component quantities and actual delivery test |
| QA | Repeat with real inventory, compare four products and review screenshots | Five mobile task sessions, keyboard, zoom and screen reader notes, 100-card timing and real-device performance |
| Release owner | Check actual HTTPS origin, staging inbox, backup restore and launch approval | Release revision, public crawl, submission receipt and rollback reference |

Keep public mode disabled until the seller and content checks pass. Re-run the real catalog query suite with customer terms before claiming a search success rate. No live demand, accessibility certification or production speed result is inferred from CI.
