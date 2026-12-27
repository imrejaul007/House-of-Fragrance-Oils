# Master upgrade execution register

Baseline: main 15348470ec11f5d754d00fbf858f930bf03c3172 (21 December 2026). Existing GitHub staging run
[50851486485](https://github.com/imrejaul007/House-of-Fragrance-Oils/actions/runs/50851486485)
passed on disposable infrastructure. No production deployment is inferred.

Use [competitive upgrade](COMPETITIVE_UPGRADE.md) and [release checklist](RELEASE_CHECKLIST.md)
as the authoritative commercial and technical acceptance references. This register tracks
implementation without treating an existing route, table, draft, or CI run as production acceptance.

## Wave 1 — Phase 00 foundation

- [x] Reconcile main, migration 029 and current staging CI baseline.
- [x] Add schema-history diagnostics that stop before reading newer tables on an outdated database.
- [x] Classify approved-product catalogue flags as acceptance blockers or advisory review items.
- [x] Add regression tests and document the report's limitations.
- [x] Run Phase 00A checks on a disposable database: [CI 50856326756](https://github.com/imrejaul007/House-of-Fragrance-Oils/actions/runs/50856326756); [PR #2 merged](https://github.com/imrejaul007/House-of-Fragrance-Oils/pull/2).
- [x] Implement running image revision, loopback binding, database identity and restricted-role evidence checks in Phase 00B.
- [x] Verify Phase 00B on disposable CI: [CI 50857638535](https://github.com/imrejaul007/House-of-Fragrance-Oils/actions/runs/50857638535); [PR #3 merged](https://github.com/imrejaul007/House-of-Fragrance-Oils/pull/3).
- [ ] Verify Phase 00B checks on the authorized VPS.
- [ ] Verify dedicated Hostinger checkout, deployed revision, database, restricted runtime role and migration history.
- [ ] Verify encrypted off-host backup, independent restoration, HTTPS/DNS and external HTTP health.
- [ ] Obtain genuine seller details and required content review decisions.
- [ ] Record real catalogue/stock/price/document evidence and commercial provider acceptance.
- [ ] Verify authorized production release. No live flags or public indexing enabled by this batch.

Run on the authorized isolated stack:

```sh
docker compose exec -T app python launch_readiness.py
docker compose exec -T app python launch_readiness.py --require-code-gates
```

The second command exits nonzero for structural gate failures, including incomplete
migration history and approved catalogue records with blocking review flags.
When `catalogue_checked` is false, empty counts mean **not checked**, not zero.
Blocking flags cover identity, active packs, pricing, approved photography and
the existing fragrance-oil evidence checklist. Advisory flags (including failed
application tests and renewal warnings) still require review; a failed test is
not necessarily a defect for every use. Counts are flagged records per issue,
not unique products. These diagnostics do not change publication decisions,
prove compliance, validate supplier truth or authorize payments. Keep raw
readiness output private.

## Phase 01A — Shared brand system

- [x] Consolidate public storefront color, typography, control and spacing tokens across main, account, maker and localized layouts.
- [x] Preserve the primary mark; add alternate mark assets and apply the forest variant to quotation print.
- [x] Create four original editable packaging proofs (non-commercial) and [brand and photography standards](BRAND_SYSTEM.md).
- [x] Add contrast, source asset and browser integration tests.
- [x] Verify Phase 01A disposable CI: [CI 50868683731](https://github.com/imrejaul007/House-of-Fragrance-Oils/actions/runs/50868683731); [PR #4 merged](https://github.com/imrejaul007/House-of-Fragrance-Oils/pull/4).
- [ ] Review screenshots, approve final artwork, physical dielines, real product labels and photography.

## Phase 02A — Storefront discovery

- [x] Add bounded predictive catalogue suggestions, reviewed navigation suggestions and normal-search fallback.
- [x] Add application-led homepage links for all six existing project checklists.
- [x] Add server and browser regressions; document [storefront discovery](STOREFRONT_DISCOVERY.md).
- [x] Correct Phase 02A homepage ordering regression from [CI 50872097837](https://github.com/imrejaul007/House-of-Fragrance-Oils/actions/runs/50872097837); preserve existing shopping-first test.
- [x] Verify corrected desktop/mobile and isolated infrastructure CI: [50885399544](https://github.com/imrejaul007/House-of-Fragrance-Oils/actions/runs/50885399544), [PR #5 merged](https://github.com/imrejaul007/House-of-Fragrance-Oils/pull/5).

## Phase 02B — Collection browsing

- [x] Implement exact matching counts, search relevance, five sort options and origin/photo filters.
- [x] Add native collapsible filter controls, applied-filter links, explicit sort pagination and regression tests.
- [x] Diagnose CI 50874369473: disposable fixtures now commit before HTTP snapshot reads, delete fixture-only stock ledger entries, and assert text header values.
- [x] Verify full disposable CI: [50885399544](https://github.com/imrejaul007/House-of-Fragrance-Oils/actions/runs/50885399544).
- [ ] Verify production performance.

## Phase 02C — Product merchandising and pack selection

- [x] Product cards show exact selected active pack, SKU, pack count, current document types and pack-specific stock signal; prices remain opt-in reference prices.
- [x] Add one pack to quote basket using existing CSRF-guarded endpoint, without reserving stock, initiating payment or promising pricing.
- [x] Keep native comparison and quick quote forms independent; preserve selection across pages and with JavaScript disabled.
- [x] Add related cards scoped to the same department and recorded family or primary collection; no compatibility assertion.
- [x] Popular materials use distinct fulfilled orders shipped in the last 90 days, excluding refunded and sandbox orders; require three per product and two products to show module. No fabricated popularity, sales figures or customer details.
- [x] Verify disposable browser, database and release checks: [CI 50886256363](https://github.com/imrejaul007/House-of-Fragrance-Oils/actions/runs/50886256363), [PR #6 merged](https://github.com/imrejaul007/House-of-Fragrance-Oils/pull/6).
- [ ] Verify actual production performance; seasonal campaigns require approved product selection and evidence.

## Phases 03A / 04A / 05A / 08A / 12A — Source-backed catalogue intake and review

- [x] Expand atomic candidate CSV intake with optional scent notes and recorded gram weight; permit unknown price/currency pair without invented values.
- [x] Stage technical claims against exact same-product document kind and revision; require individual staff approval with current verified source.
- [x] Migration 030 adds pending/withdrawn claims and reviewer attribution while retaining historical approvals.
- [x] Add version-checked correction and withdrawal workflows and private current/renewal document filters.
- [x] Display source issuer, kind and revision on PDP specifications; include only current approved claims in product metadata.
- [x] Verify disposable CI: [50887468472](https://github.com/imrejaul007/House-of-Fragrance-Oils/actions/runs/50887468472), [PR #7 merged](https://github.com/imrejaul007/House-of-Fragrance-Oils/pull/7).
- [ ] Verify migration on actual host; intake real supplier data and specialist-reviewed claims, seller approvals, imagery, and stock.

## Phases 06A / 07A / 09A / 10A / 11A / 12B / 14A — Planning and quote evidence

- [x] Add opt-in reference merchandise arithmetic to the English quote basket; suppress totals for missing or mixed-currency prices or unavailable lines. No payment, reservation, freight or tax calculation.
- [x] Add recorded reference pack prices and existing tiers to comparison when enabled.
- [x] Add eight browser-local purchasing, sample, costing and measurement arithmetic tools (25 total), eight original worked method guides and 16 draft FAQ answers.
- [x] Add four original proposed research protocols with worksheets (12 proposed protocols total); no completed experiments or findings.
- [x] Preserve per-page release/review digests and guide source gates; expand route, calculator edge case and desktop/mobile regressions.
- [x] Update protocol and worksheet coverage regressions to include four additional referenced drafts; preserve original no-results, publication gate, reference and worksheet assertions.
- [x] Verify disposable application and database CI: [50889438688](https://github.com/imrejaul007/House-of-Fragrance-Oils/actions/runs/50889438688), [PR #8 merged](https://github.com/imrejaul007/House-of-Fragrance-Oils/pull/8).
- [ ] Review actual production screenshots; independently review the new methods and localize them before approval. Supplier evidence, carrier/tax/payment provider acceptance, real studies and production tests remain pending.




## Phase 13A — Country buyer-intent expansion

- [x] Add four original buyer guides for Mexico, Indonesia, Türkiye and Nigeria with 12 new buyer FAQs, reference currencies, source links, relevant collection links and country enquiry handoff.
- [x] Document qualitative buyer vocabulary and source context, not search volumes or proven delivery coverage.
- [x] Add country alias and editorial review gate regression coverage; preserve noindex and source-linked publication gates.
- [x] Verify disposable CI [50890449667](https://github.com/imrejaul007/House-of-Fragrance-Oils/actions/runs/50890449667), [PR #9 merged](https://github.com/imrejaul007/House-of-Fragrance-Oils/pull/9).
- [ ] Obtain local editorial/import review and actual shipping-provider evidence.
- [ ] Expand substantively reviewed market content toward 196 target countries; independent native-language review remains necessary.

## Phase 02D — Multiple facets and opt-in reference-price browsing

- [x] Add multiple family, application, pack, document and origin selections, single-selection-compatible URLs, preserved pagination and one-selection removal.
- [x] Add opt-in scoped currency and exact reference-price ranges using shared display exponents; all pack, price and availability predicates match one active variant.
- [x] Add same-currency reference sort and matching card/quote pack; reject hidden price queries, unsupported currencies and invalid bounds.
- [x] Add unit, disposable database and keyboard/browser regression coverage; leave API, publication, stock, price and payment records unchanged.
- [x] Verify full disposable CI: [50959224648](https://github.com/imrejaul007/House-of-Fragrance-Oils/actions/runs/50959224648), [PR #10 merged](https://github.com/imrejaul007/House-of-Fragrance-Oils/pull/10).
- [ ] Verify production accessibility and load; confirm actual reference prices before enabling the separate price display flag.

## Phases 09B / 10B / 12C — Procurement and quality learning content

- [x] Add 12 original practical learning guides on receipt, holds, shortage reconciliation, retained samples, batch trace, change control, lead times, quotations, document renewal, study deviations, label identity and cycle counts.
- [x] Add 24 guide-linked buyer FAQs, 2 proposed observational study protocols with worksheets and source references. No experiments or findings are represented as completed.
- [x] Reference applicable GS1, ISO, NIST, IFRA, US OSHA and US International Trade Administration public source material; illustrative arithmetic and process examples are original, not actual supplier or lab records.
- [x] Extend counts, related route checks, worksheet structure, FAQ and review gate regression coverage.
- [x] Verify full disposable CI: [50960086741](https://github.com/imrejaul007/House-of-Fragrance-Oils/actions/runs/50960086741), [PR #11 merged](https://github.com/imrejaul007/House-of-Fragrance-Oils/pull/11).
- [ ] Obtain independent subject-matter editorial review before publishing.

## Phases 00C / 14B — Capacity preflight and safe refusal

- [x] Add read-only capacity estimates for local Docker, backup and exact dedicated database filesystems; group shared devices and check free blocks and inodes.
- [x] Refuse unsafe, unavailable or foreign host observations before provisioning or upgrade; re-check after image build before stopping the app.
- [x] Check repeat-backup destination and isolated restore headroom before creating the partial archive.
- [x] Add synthetic unit and disposable CI regression for oversized reserve refusal preserving the currently running app.
- [x] Verify full disposable CI: [50962801536](https://github.com/imrejaul007/House-of-Fragrance-Oils/actions/runs/50962801536), [PR #12 merged](https://github.com/imrejaul007/House-of-Fragrance-Oils/pull/12).
- [ ] Run the preflight on the authorized VPS. Capacity estimate does not reserve space, guarantee restore or authorize any cleanup.

## Phase 13B — Eight additional country buying guides

- [x] Add Egypt, Morocco, Pakistan, Bangladesh, Vietnam, Thailand, Chile and Colombia original English buying guides; 24 new source-linked buyer FAQs, destination links and reference currencies.
- [x] Include qualitative candidate buyer vocabulary in Arabic, French, Urdu, Bengali, Vietnamese, Thai and Spanish, without search-volume, ranking or delivery claims.
- [x] Extend exact destination alias, review-gate, route and catalogue-link tests.
- [x] Verify full disposable CI: [50963443949](https://github.com/imrejaul007/House-of-Fragrance-Oils/actions/runs/50963443949), [PR #13 merged](https://github.com/imrejaul007/House-of-Fragrance-Oils/pull/13).
- [ ] Native editorial review and shipment-specific importer/provider confirmation remain required.

## Phases 05B / 07B — Product-page multi-pack quote planning

- [x] Add native keyboard-accessible multi-pack selection for products with two to thirty pack options; preserve individual pack and quick-SKU order controls.
- [x] Bind rendered single and multiple pack identities to the browser's form token; check current product name, SKU, label and recorded weight without implying price or stock commitment.
- [x] Enforce all-or-nothing quote basket updates, 30 distinct SKUs, 10,000 packs per SKU and cross-product rejection. No reservation or payment.
- [x] Add original purchasing questions for all seven departments and explicit fragrance application collections, clearly separate from verified technical specifications.
- [x] Extend isolated server and keyboard/no-JavaScript desktop/mobile regression coverage.
- [x] Verify full disposable CI: [50965135879](https://github.com/imrejaul007/House-of-Fragrance-Oils/actions/runs/50965135879), [PR #14 merged](https://github.com/imrejaul007/House-of-Fragrance-Oils/pull/14).
- [ ] Validate actual production purchasing workflows; supplier-specific evidence and confirmed commercial terms remain necessary.

## Phase 07C — Selective repeat purchase from verified order history

- [x] Add private review and selection of original pack quantities from owned fulfilled orders; page at most 30 lines, show exact historical descriptions and current listing status, and skip legacy or changed packs.
- [x] Add adjustable quote quantities, current basket count, all-or-nothing validation of selected lines, ownership/verified account checks and existing whole-order shortcut.
- [x] Add isolated regression tests for stale lines, wrong account, draft order, malformed quantities and unchanged stock/history.
- [x] Verify full disposable CI: [50965624275](https://github.com/imrejaul007/House-of-Fragrance-Oils/actions/runs/50965624275), [PR #15 merged](https://github.com/imrejaul007/House-of-Fragrance-Oils/pull/15).
- [ ] Actual buyer/operations acceptance required; no stock reservation, payment or quote creation.

## Phases 03B / 08B / 12D — Explicit technical-document revision management

- [x] Migration 031 adds immutable replacement history and prevents re-verification of superseded documents. Existing records are not automatically changed.
- [x] Staff-only replacement review shows old and candidate revision, source impact and retained history; requires same product, kind, exact issuer, current replacement, reason, CSRF and both record versions.
- [x] Preserve all historical claims, batches and test links; suppress old source from public discovery. Never infer equivalence or auto-transfer approvals. COAs and tests remain individually reviewed.
- [x] Add exact issuer and revision filters to document hub, discovery API and MCP; preserve public current-document scope and noindex for filtered pages.
- [x] Extend isolated document and least-privilege regression tests.
- [x] Full disposable CI [50968788846](https://github.com/imrejaul007/House-of-Fragrance-Oils/actions/runs/50968788846), [PR #16 merged](https://github.com/imrejaul007/House-of-Fragrance-Oils/pull/16).
- [ ] Real supplier review required. No actual supplier files superseded or approved by code changes.

## Phases 09C / 10C / 13C — Evidence, maker methods and buyer-intent content

- [x] Write 16 original practical guides with 32 additional FAQ answers, and six proposed study protocols with worksheets and source links.
- [x] Add 12 destination guides (Sweden, Denmark, Norway, Finland, Belgium, Austria, Greece, Romania, Czechia, Hungary, Sri Lanka and Taiwan) with local search terms, sources and 36 additional buyer questions.
- [x] Extend the 13 localized buying guides with 26 original draft sections and support native destination aliases, including two-character non-ASCII searches.
- [x] Expand content integrity and publication-boundary regression coverage.
- [ ] Independent editorial/native review and real laboratory studies remain prerequisites for publication. Search intent and source references are editorial research, not measured keyword volumes, supplier quotes or verified delivery coverage.

- [x] Full disposable CI [50970826665](https://github.com/imrejaul007/House-of-Fragrance-Oils/actions/runs/50970826665), [PR #17 merged](https://github.com/imrejaul007/House-of-Fragrance-Oils/pull/17).

## Phase 14C — Malformed requests and bounded concurrent reads

- [x] Reject duplicate, malformed and oversized CSRF form values in shared mutation routes and the separate contact token workflow.
- [x] Add state-preservation and normal valid-token regression tests.
- [x] Add a bounded isolated concurrent-read regression: 12 requests to six endpoints, capped at three workers; validate status, noindex, response sizes, readiness and FAQ limits.
- [ ] Full production load, accessibility, TLS and security acceptance remains required. The bounded regression is not a capacity benchmark.

## Phase 10D / 12E — Project sourcing directory and review controls

- [x] Expand the six original application landing pages into 100 distinct project sourcing checklists covering nine application/workflow groups.
- [x] Grouped directory with accessible query/group filters, project-specific enquiry routing, material collection links, evidence questions and appropriate planning tools.
- [x] Share the same reviewed catalogue across HTML, read-only REST, MCP, approval register, launch report and sitemap. Unreviewed records cannot be indexed or retrieved publicly. Keep six featured home cards stable.
- [ ] Independent specialist review, real product evidence, actual completed research, and production acceptance remain required. These are project sourcing checklists, not validated finished-product recipes.

- [x] Full CI [50973037559](https://github.com/imrejaul007/House-of-Fragrance-Oils/actions/runs/50973037559); [PR #19 merged](https://github.com/imrejaul007/House-of-Fragrance-Oils/pull/19).

## Phase 13D — Nineteen-language starter catalogue and buyer workflows

- [x] Add Turkish, Dutch, Korean, Thai, Vietnamese and Indonesian original six-section buying guides.
- [x] Add localized catalogue UI, five product-pack and document controls, all 34 enquiry labels including validation and receipt status, and nine quote-basket controls per locale.
- [x] Integrate supported locales with existing product translation intake/review, buyer approval digests, alternate URLs and readiness reporting.
- [ ] Native specialist and UI review before launch; no product translations, local stock, freight confirmations or complete site-wide translations are asserted.

- [x] Full CI [50974105238](https://github.com/imrejaul007/House-of-Fragrance-Oils/actions/runs/50974105238); [PR #20 merged](https://github.com/imrejaul007/House-of-Fragrance-Oils/pull/20).

## Phase 00D / 15A — Host-side staging poller

- [x] Add explicit opt-in, exact-origin/main, clean checkout and verified-current-deployment checks.
- [x] Use fast-forward only, share staging and database-operation locks across checkout and deployment, retain a recovery marker on any failed or interrupted update, and never auto-restore or reset.
- [x] Reuse capacity, restore-verified backup, migrations, role grants, health, noindex and loopback checks. Private staging only; unchanged source does not rebuild.
- [x] Supply example systemd service/timer and isolated local Git regression tests (no real remote or production activity).
- [ ] Install and verify once on the actual authorized host. Public activation, reverse proxy, live payments, production rollback plan and operational approval remain separate.

- [x] Full CI [50974568574](https://github.com/imrejaul007/House-of-Fragrance-Oils/actions/runs/50974568574); [PR #21 merged](https://github.com/imrejaul007/House-of-Fragrance-Oils/pull/21).

## Phase 13E — Sixteen more destination buying guides

- [x] Source-linked original country guides for Tanzania, Uganda, Rwanda, Ghana, Ethiopia, Senegal, Cameroon, Algeria, Tunisia, Jordan, Kazakhstan, Argentina, Peru, Ecuador, Uruguay and Costa Rica.
- [x] Forty-eight additional buyer answers, localized candidate search wording and eight native aliases. Keep existing exact country codes, editorial approval, FAQ discovery, sitemap and country-topic tests.
- [ ] Qualitative search phrases require native buyer validation; authority links are research references, not measured search volumes, customs advice, price or shipping guarantees. Review each draft and any active importer/route independently.

- [x] Full CI [50975299634](https://github.com/imrejaul007/House-of-Fragrance-Oils/actions/runs/50975299634); [PR #22 merged](https://github.com/imrejaul007/House-of-Fragrance-Oils/pull/22).

## Phases 10E / 12F — Complete 500-answer buyer FAQ source target

- [x] Add 103 original application-specific buyer questions to the 100 project sourcing checklists. Every project has at least one distinct question; three broader workflows have a second.
- [x] Surface the questions in each project detail page, project API/MCP and shared FAQ search. Add project-source and FAQ-hub approval gating; a changed project digest withdraws unreviewed answers.
- [x] Validate unique answer anchors, original source paths, API/MCP parity, exact-digest review and 500 total draft FAQ answers.
- [ ] Independent factual and specialist review remain required. The numeric draft target is not a claim of approved answer coverage or ranking.

## Phase 09D / 10F — Application science and observation methods

- [x] Add 20 original, reference-linked proposed studies across candle, wax melt, diffuser, spray, fine fragrance, sensory and cosmetic applications. The 40-protocol planning target is now met; no actual experiments or results are asserted.
- [x] Add eight practical methods for designing comparisons, coded sensory assessment, visual observations, pump records, burn-report review, stability scheduling, change control and exclusions.
- [x] Add 20 study-specific worksheets, extend source counts and review-gate regression coverage. Total: 140 learning entries, 40 proposed protocols, 46 worksheets, 500 buyer FAQ entries unchanged.
- [x] Previous full disposable CI [50999737208](https://github.com/imrejaul007/House-of-Fragrance-Oils/actions/runs/50999737208), [PR #24 merged](https://github.com/imrejaul007/House-of-Fragrance-Oils/pull/24).
- [ ] Obtain qualified method and native editorial review. Actual experiments, measurements and independently reviewed results remain outstanding.

## Phases 10G / 07D — Procurement operations academy

- [x] Add sixteen original source-linked sourcing and quality-record guides, including distinct pack, lot, receipt, transfer, allocation and purchasing metric decisions with bounded hypothetical examples.
- [x] Extend source count, distinctness, reference integrity and exact-digest publication regression coverage. Total: 156 learning entries, 40 proposed protocols, 500 FAQ answers, and 46 worksheets.
- [ ] Independently review technical and editorial content; verify operational workflows using actual approved supplier and inventory records. No commercial acceptance or public approval inferred.

## Phases 10H / 13F — Initial full academy and destination coverage

- [x] Add 144 distinct practical learning guides (300 total) and 127 destination buying guides (196 total) with application-specific checklists and review instructions.
- [x] Define exact 196-destination coverage (193 UN members plus two observer states and Taiwan as a commercial destination); preserve the broader ISO enquiry directory.
- [x] Add 381 country questions for 881 buyer FAQ entries; update draft-count tests and exercise content and exact-digest publication boundaries.
- [ ] Verify current local regulatory, native-language, trade, payment, freight and editorial evidence before publication. Common research portals and candidate wording are not local professional advice or measured search volumes. Actual stock, reviews, laboratory studies, and complete translations remain independent requirements.

## Remaining phases and acceptance dependencies

| Phase | Existing foundation | Next implementation batch | Acceptance / dependency |
|---|---|---|---|
| 00 | CI, staging scripts, readiness | Validate actual environment, approvals | Host access, restore and external evidence |
| 01 | Shared forest/ivory tokens, original mark variants, four editable proofs | Final component and artwork review, product-specific labels and assets | Approved original assets, verified photography and printer/regulatory acceptance |
| 02 | Predictive search, application navigation, result counts and expanded filters | Production UX/accessibility and performance review | Browser, accessibility and production performance acceptance |
| 03 | 31 migrations, 7 departments, 62 collections | Structured attributes, pack identity, compatibility links | Verified supplier attributes |
| 04 | 24 private candidates, catalogue gap register | Qualify pilot, then 100/250/500/850 verified products | Supplier records, images, stock, prices |
| 05 | PDP gallery, notes, pack planner and evidence | Further verified category-specific attributes and supplier data | Verified data per released PDP |
| 06 | Quote checkout, exact single and multi-SKU offers | General cart, destination rates, refunds, invoices | Provider tests and explicit live approval |
| 07 | Quotes, procurement, accounts | Further trade tiers, warehouse and supplier workflows | Operational reconciliation |
| 08 | Document finder and batch records | Review real renewal records and applicability | Genuine current supplier documents |
| 09 | 40 draft protocols with worksheets, research publication | Qualified method review, actual observations and reviewed reports | 40 actual studies still require real lab work |
| 10 | 300 guides, 881 FAQ entries | Independent specialist review and evidence-backed refresh | 300-guide draft target and 500-answer target exceeded; 100 project checklists drafted, review pending |
| 11 | 25 arithmetic tools and selectors | Verified calculations, product-linked tools and workspace | 25 arithmetic tools implemented; production and privacy acceptance pending |
| 12 | Canonicals, sitemaps, discovery API/MCP | External crawl, feeds, accessibility and monitoring | Approved public content, verified offers |
| 13 | 196 destination buying guides, locale workflow | Local authority, native/editorial and importer review | 196-guide draft target reached; actual coverage, freight and complete translation remain unverified |
| 14 | Disposable CI and browser smoke tests | Security, concurrency, load, accessibility, recovery | No critical defects; operational evidence |
| 15 | Staging release procedure | Authorized public deployment, monitoring and growth | DNS/TLS, approvals, live acceptance |

Targets are planning goals, not current inventory, scientific findings, delivery
coverage or paid service authorization. Keep staging noindex and live payments
disabled until the existing approval gates and external checks are satisfied.
Do not upload private data, credentials, unlicensed assets or invented certificates.

## Batch policy

Before each batch: reconcile main and current open PRs; make narrowly scoped
changes; run relevant tests on isolated infrastructure; review CI results;
merge only the validated revision; record remaining blockers separately.
Never increase a paid CI budget without authorization.

## December master reconciliation and operational launch batch

- [x] Add whole-master atomic intake, count/digest verification and read-only
  19-locale product translation coverage and reviewer worklists.
- [x] Provide an opt-in, staging-only systemd installer with live-check
  prerequisites, no privileged-account creation and no conflicting unit overwrite.
- [ ] Run the protected six-snapshot 14,086-row import on the actual dedicated
  DB (source data remains outside Git). Review old candidate crosswalk and
  resolve unmapped identities. Do not treat names as proof of product equivalence.
- [ ] Review actual sale SKUs, pack grades, pricing, source units, photos,
  certificates, stock and technical claims; source rows are not product records.
- [ ] Complete native language product and editorial review and all remaining
  public UI localization after actual product approval.
- [ ] Install and observe the staging timer on the actual host, then complete
  DNS/TLS, paid-provider, seller, editorial, laboratory and production release
  acceptance separately. CI on a disposable environment is not live verification.
