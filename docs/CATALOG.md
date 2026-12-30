# Catalogue intake and publication

Use the dedicated maintenance service and keep originals, data files and reports outside the repository. No demonstration stock or seller data is included.

## Prepare a batch

Generate blank UTF-8 CSV files in a writable directory with `python manage.py catalog-templates DIRECTORY`. Existing sheets are preserved. For the commands below replace /secure/import with a directory on the host that the container user can read. Only the template command needs write access to that directory.

```bash
docker compose run --rm -v /secure/import:/import maintenance python manage.py catalog-templates /import
docker compose run --rm -v /secure/import:/import:ro maintenance python manage.py catalog-batch /import
docker compose run --rm -v /secure/import:/import:ro maintenance python manage.py catalog-batch /import --apply
```

The second command is a read-only preview. Review the JSON counts and correct any reported files and lines. The third command rechecks the files against current records and applies the batch in a single transaction. Even a late error rolls back every row. When applied is false, new counts describe candidate records only. Matching records are unchanged. A conflicting SKU, slug, image, document revision or duplicate row fails the batch. Split large photo libraries into smaller directories to limit memory and transaction duration.

Any subset of the following files can be included. Omit optional headers or leave their cells empty. Use a comma separator, quote text with commas or line breaks, and include the header row. Use the slugs from the target department and collection URLs.

| File | Required columns | Optional columns |
|---|---|---|
| products.csv | slug, name, department, collection | description, fragrance_family, origin_country, notes_top, notes_middle, notes_base |
| variants.csv | product_slug, sku, pack_label, price_minor, currency, available_qty | weight_g |
| collections.csv | product_slug, department, collection | |
| images.csv | product_slug, filename, alt_text | sort_order, sha256 |
| translations.csv | product_slug, locale, name, description | |
| documents.csv | product_slug, filename, kind, revision, issuer | issued_on, expires_on, sha256 |
| specifications.csv | product_slug, label, value, document_kind, document_revision | |

- Products enter as drafts. Use a two-letter origin code only when documented. Slugs use lowercase letters, digits and internal hyphens.
- New pack and secondary collection assignments require a draft. Packs start inactive. Use whole counts and integer minor currency units with a three-letter currency code; if pricing is unconfirmed, leave BOTH price_minor and currency blank. Never substitute zero for an unknown price. The optional weight_g is a recorded weight in grams, positive with at most three decimal places. Do not infer weight from volume. SKU matching is case-sensitive. Keep quick-order separators out of SKUs.
- Optional top, middle and base note fields are descriptive scent impressions, not ingredient or allergen disclosure.
- Specification rows must point to the exact product, document kind and revision already in the database or supplied in this batch. A claim is staged with no approval even when its source has been verified. Duplicate labels and conflicting revisions reject the batch. Older sheets may omit new optional columns; omitted columns never overwrite existing data.
- Translation rows accept the 19 catalog language codes. Each new translation starts as a draft. An identical repeat leaves the current approval intact. Conflicting text, unsupported languages or duplicate product and language pairs reject the entire batch. Open the staff product review and select Review product translations to compare the draft with the source.
- Asset filenames are relative to the import directory. Absolute paths, parent traversal and links outside it are rejected. Optional SHA-256 values refer to the original file. Keep the inputs mounted read-only while processing.
- Use still images up to 15 MiB and 25 million pixels. The importer corrects orientation, flattens transparent areas on white, writes a JPEG without source metadata and generates four display sizes. Supply a descriptive caption. A lower sort order appears earlier.
- PDF files up to 8 MiB are accepted for SDS, IFRA, COA, ALLERGEN, SPEC, ORIGIN and TEST records. Use YYYY-MM-DD for dates. File checks cannot authenticate the issuer, content or applicability. All new documents start unverified.
- The single-file import-catalog and import-variants commands retain their stricter duplicate rejection. Individual files can also be attached with attach-image and attach-document. Use render-images for old missing display sizes.

## Review a product

Open /staff/readiness/ or /staff/catalog/ and follow the product review link. The tabs show only the selected product, in pages of 50 records. Verify the source, rights and accuracy of each photograph, current documents, pack details, prices, stock and permissions. Refresh the review if another staff member has changed the record. Changing the caption or gallery order of an approved photo updates the public display immediately. Hide a photo before editing if another review is needed.

The primary collection is protected. Removing an additional membership leaves the product, pack stock and primary URL intact. Apply the current runtime grants before using removal. Review the product claims before changing publication status. No import command approves product claims, activates a pack, publishes a photo or verifies a document.

### Review technical claims and document renewals

Migration 030 allows pending and withdrawn specification claims, with individual review attribution. Previously approved records retain their dates; reviewer attribution for historical claims must not be invented.

Open the product review **Technical specifications** tab. Compare the exact label, value, units and applicability with the current verified source. Approve or withdraw the claim with a version check; a withdrawn or expired source also suppresses the claim from the PDP, product JSON-LD and exact SKU discovery. Approving a source document does not approve draft claims. A correction or new source requires an explicit review. A stale or conflicting edit is rejected.

Open [the staff document queue](/staff/catalog/?section=documents) to filter by unverified, expired, due within 30 days, not yet effective, no expiry recorded, or currently valid. Expired and expiring lists are ordered by date. A missing expiry is not evidence of indefinite validity. Review actual supplier renewal documents and record new revisions before replacing claims. These private queues do not email suppliers or auto-approve renewals.

## Check publication

Compare the product page, catalogue card, exact SKU discovery endpoint and MCP lookup. The canonical product sitemap carries up to eight approved image URLs per listing in gallery order. The product page and exact lookup expose the full approved gallery. Public social previews use the first approved image. Withdrawn images must disappear from newly generated output. External crawlers and social preview caches can retain older snapshots.


## Maintain commercial details

Use the pack editor to enter a missing currency and the price in minor units. Retire existing volume prices without a verified currency before setting one. Once assigned, a different currency or pack requires a new SKU. Current volume prices can be updated or retired at their threshold. Changes affect future quotations. The original price, name and size stay on each issued quotation. A stale edit returns a conflict so staff can reload the latest data. Stock changes require a correction reference.


## Catalogue gap register

Open /staff/readiness/ and filter by primary department, record status or a literal search phrase. The breakdown counts flagged product records, including the approved subset; it is not a certification or automatic rejection. Missing stock and renewal alerts require operational review, not an assumption that every listed product must be immediately purchasable. The CSV uses spreadsheet-safe text and exports up to 1,000 flagged records per request. For more rows use the returned X-Next-After cursor and Link header, preserving the filters. For a complete consistent read-only snapshot from the dedicated app service, use:

```bash
docker compose exec -T app python readiness.py --catalogue-csv > catalogue-gaps.csv
docker compose exec -T app python readiness.py --catalogue-csv --state approved --department fragrance-oils > approved-oil-gaps.csv
```

Keep these operational registers private. The launch readiness JSON includes the aggregate gap counts. Neither export changes product status or approves evidence.

### Explicit document replacement (migration 031)

Staff can open **Revision history and replacement review** for a verified record. The page shows referenced approved claims, tests and batch records and only current, verified candidate revisions with the same product, document kind and exact issuer. A reason, explicit scope confirmation and both observed row versions are required. SDS, IFRA, ALLERGEN, SPEC and ORIGIN records are eligible; COAs and TEST records require individual review due to their lot/experiment scope. An expired original can be replaced if previously verified. No automatic assumption based on revision number or dates is made.

The operation records the original approval and reviewer (when known) in the append-only supersession history and withdraws the old public approval in one transaction. The original file and its links remain private; linked claims are suppressed until independently reviewed against an appropriate current source. No links or approvals transfer to the new revision. Superseded records cannot be reverified; if a decision was wrong, create and independently review a correct revision rather than deleting history. Migrate and refresh runtime privileges before using this workflow. The document finder and read-only API/MCP support exact issuer and revision filters; no unpublished or superseded record is exposed.

## Private source-list reconciliation (migration 032)

A stock or supplier price list is **not** an approved House catalogue. Import only
exact source identity, never source costs, confidential commercial terms, invented
House SKUs, pack prices, availability, claims, or supplier marks into public pages.
Keep originals and the sanitized CSV outside Git and outside public asset directories.

The maintenance-only source intake accepts exactly these columns:
`source_row,source_code,source_label`. Each source row and code must be unique.
Use a new stable reference when the source revision changes. Labels are stored as
private source labels, not as customer-facing names. Preview is read-only; apply is
atomic and replays of identical content are idempotent. A changed file with the
same reference is rejected. Neither operation creates a product, pack or document.

```bash
docker compose run --rm -v /secure/import:/import:ro maintenance python manage.py source-intake oil-list-revision-001 /import/source.csv
docker compose run --rm -v /secure/import:/import:ro maintenance python manage.py source-intake oil-list-revision-001 /import/source.csv --apply
```

An operator must verify the exact source code and approved House identity against
private evidence. Create appropriate drafts with the normal catalogue-batch flow.
Record a reviewed explicit link; this is a reconciliation decision, not
publication or certification. No name-based or fuzzy match is performed. One
candidate and one product per snapshot can be linked; repeats must be identical.
Corrections require a new reviewed snapshot rather than silent remapping.

```bash
docker compose run --rm maintenance python manage.py source-link oil-list-revision-001 EXACT-SOURCE-CODE house-product-slug internal-review-reference
umask 077
docker compose run --rm -T maintenance python manage.py source-report oil-list-revision-001 > /secure/import/source-review.csv
```

The private export lists unmapped candidates and, for linked products, recorded
stock, pack price, approved-photo and missing rendition checks and current SDS,
IFRA, allergen, SPEC and COA records. A missing record is an evidence request;
document applicability, batch scope, authenticity and approval must still be
reviewed by a qualified person. The report is not a compliance certificate or a
release approval. Keep the report private. The web runtime has no source-table
privileges. Existing staff publication review now additionally flags approved
photos whose four responsive display sizes are incomplete; run the existing
`render-images` maintenance command and recheck. Real photos must be rights-cleared
and linked to the actual product. Do not use AI-generated pack images as evidence.

### Reconcile the whole selected catalogue without name-based matching

For a large intake use distinct, immutable references for the actual private source
files. The example below assumes 700 oil candidates and 51 other candidates;
the files and commercial evidence must be supplied by an authorized operator.
Always use the exact source snapshots rather than reconstructing labels from memory.

```bash
# Run from the verified dedicated checkout using its maintenance service.
docker compose run --rm -T -v /secure/import:/import:ro maintenance python manage.py source-intake oils-r1 /import/oils.csv
docker compose run --rm -T -v /secure/import:/import:ro maintenance python manage.py source-intake specialty-r1 /import/specialty.csv
# Inspect both preview counts before explicitly applying each snapshot.
docker compose run --rm -T -v /secure/import:/import:ro maintenance python manage.py source-intake oils-r1 /import/oils.csv --apply
docker compose run --rm -T -v /secure/import:/import:ro maintenance python manage.py source-intake specialty-r1 /import/specialty.csv --apply
docker compose run --rm -T maintenance python manage.py source-summary oils-r1 specialty-r1 --expect-candidates 751
umask 077
docker compose run --rm -T maintenance python manage.py source-link-template oils-r1 specialty-r1 > /secure/import/review-links.csv
```

The private template contains exact source reference/code pairs for unmapped
candidates. Review an actual product identity against the original source and
the approved sellable range, then fill in its exact existing House product slug
and a traceable private review reference. Remove unreviewed rows from the import
copy; blank entries are rejected rather than linked by inference. Preserve the
full review template separately. Do not include costs or credentials.

```bash
docker compose run --rm -T -v /secure/import:/import:ro maintenance python manage.py source-link-batch /import/reviewed-links.csv
docker compose run --rm -T -v /secure/import:/import:ro maintenance python manage.py source-link-batch /import/reviewed-links.csv --apply
docker compose run --rm -T maintenance python manage.py source-summary oils-r1 specialty-r1 --expect-candidates 751
```

Preview is read-only. Apply repeats validation in one transaction and rolls back
all links if any record conflicts, is invalid or lacks an existing non-archived
product. Replays of identical mappings are unchanged. Candidate and product pairs
must be unique within each snapshot. This does not create, approve or activate
products or assets. The summary verifies stored identities against their snapshot
digest and count before reporting mapping states and evidence gaps. Totals count
entries in the explicitly selected snapshots, not unique physical inventory
across revisions. Unmapped entries are not claimed to have technical evidence.
A linked record without recorded gaps is still not an approval, safety or
compliance guarantee. Review product-specific originals, permitted photography,
batch-specific documentation and the actual commercial details in the normal
catalogue workflow.

### Multi-supplier master: atomic import and translation review

Use the separately prepared private, price-free intake CSVs (one per supplier
section). The exact section counts are 1,879, 2,405, 1,616, 1,603, 2,728 and
3,855, totaling 14,086 source entries in the reviewed December master. These
counts are source rows, not approved House products, physical stock quantities
or sellable packs. Source row identities are opaque and do not replace supplier
codes. Preserve the original source document and private crosswalk separately.
Some source rows have no supplier code or stated unit; an unnamed row requires
review. Neither name-only matches nor code-only matches authorize linking.

From the verified maintenance checkout, mount the private import directory
read-only. Preview the complete set before applying:

```bash
docker compose run --rm -T -v /secure/import:/import:ro maintenance python manage.py source-intake-set \
  --source master-20261208-s01 /import/master-s01-intake.csv 1879 \
  --source master-20261208-s02 /import/master-s02-intake.csv 2405 \
  --source master-20261208-s03 /import/master-s03-intake.csv 1616 \
  --source master-20261208-s04 /import/master-s04-intake.csv 1603 \
  --source master-20261208-s05 /import/master-s05-intake.csv 2728 \
  --source master-20261208-s06 /import/master-s06-intake.csv 3855 \
  --expect-candidates 14086
```

Append `--apply` only after reviewing the counts and digests. The command
validates every snapshot before starting database writes and then uses a single
transaction. Any conflicting stored snapshot or bad input rejects the whole
set; exact repeats do not create duplicate entries. The single-snapshot command
remains available. Use source-summary with the six references and
`--expect-candidates 14086` after importing. Do not include older or superseded
snapshots in that total. No intake or link operation creates public product
claims, pricing, photos, stock or certificates.

Prioritize the actual approved House catalogue subset; review grades,
pack-specific currency and price, stock, source evidence, sale rights, image
rights and current technical documents before approving the catalogue records.

### Translation coverage and reviewer worklists

Run the read-only commands on the verified dedicated database:

```bash
docker compose run --rm -T maintenance python manage.py translation-coverage
umask 077
docker compose run --rm -T maintenance python manage.py translation-worklist fr --limit 1000 > /secure/import/fr-review.csv
```

The JSON counts missing, draft and reviewed translations for each of the 19
supported locale codes, separately for draft and approved House products. It
does not treat private supplier rows as products. Worklists default to approved
products; use `--product-state draft` for private catalogue review. Paginate
using the last product_id as `--after-id`. Each row gives source text and a
source-content fingerprint, existing unapproved text if any, and a blank review
reference. These CSVs are private review aids, not direct import templates.
Check the source fingerprint is still current before transferring translation
drafts to the existing catalogue batch translation sheet and undertaking native
language review. Do not translate brand or grade identities by inference.
Product translations must still be approved in staff review; this report never
writes translations. Complete site UI, country and technical localization
require separate content review.

## Exact December 2026 private ZIP handoff

The reviewed private package (14,086 rows) remains outside Git. The optional package command verifies its whole-archive checksum and size, extracts only the six bounded source intake CSVs in a private temporary directory and rejects any count, sequence or member mismatch. The identity index is read in memory to verify IDs and retain only the page, pricing basis and name-presence flag alongside each candidate. Supplier prices and supplier identities stay out of the public catalogue.

An authorized operator may securely copy the exact saved package to the dedicated private host directory, for example `/root/hfo-import/HFO-private-master-reconciliation-2026-12-27.zip`, and keep it mode 600. Use the following on the verified staging checkout:

```sh
bash scripts/import-master-package.sh --check /root/hfo-import/HFO-private-master-reconciliation-2026-12-27.zip
HOUSE_IMPORT_MASTER=1 bash scripts/import-master-package.sh --apply /root/hfo-import/HFO-private-master-reconciliation-2026-12-27.zip
````

The wrapper requires a clean exact-revision private staging deployment, an external non-symlink private file, and holds the shared deployment and database-operation locks. It streams the archive to the maintenance container, never committing it or exposing it through the web server. Apply rechecks the input; the six snapshots and count verification occur in one transaction. This does not create sale products or approve matches, pricing, inventory, photographs, translations or certificates. A later approved master package needs a deliberately reviewed new manifest, not a changed checksum bypass.

### Private unit reconciliation

Migration 034 checks the six existing December snapshots by both their recorded
digests and their current rows. On an exact match it restores the source page,
basis category and name-presence flag. A clean installation or incomplete set
requires the verified private package import above. Run the preview first.
The package command also checks imports made under earlier reference names and
does not duplicate the same snapshot. A conflict stops the transaction.

The source basis records the supplier's pricing convention only. A kilogram
basis does not establish a one-kilogram pack. Volume columns do not establish
which sizes are stocked. Leave an unconfirmed amount empty and request the
document for the exact grade. A source with names and codes only still needs a
unit even if the same name occurs in another section.

Export the open list outside the checkout using the maintenance account. The
web role can see aggregate counts only. Protect these files as private records.

```sh
umask 077
docker compose run --rm --no-deps -T maintenance python source_units.py --export > /root/hfo-import/open-units.csv
docker compose run --rm --no-deps -T maintenance python source_units.py --check < /root/hfo-import/reviewed-units.csv
docker compose run --rm --no-deps -T maintenance python source_units.py --apply < /root/hfo-import/reviewed-units.csv
docker compose run --rm --no-deps -T maintenance python product_readiness.py readiness
docker compose exec -T app python launch_readiness.py
```

Keep the candidate ID and PDF page unchanged. Enter the supplier-confirmed
amount, unit (g, kg, ml or L), private document reference, reviewer and review
date (YYYY-MM-DD). An empty line of evidence on an identified candidate is
skipped. Partial evidence, duplicate IDs, unknown records, changed dates and
conflicting prior decisions are rejected. Preview and apply take the same CSV.
An exact repeat creates no new records. Unit confirmation cannot set a House
pack, stock balance, selling price or publication status. Review those separately
against the warehouse, quotation and pack image records.

Keep both checkout providers off during the quotation-only release. Verify
the running revision and health check, staff counts and mobile quote journey
before reporting a deployment. Private staging must remain access restricted.

### Offline check for the original December unit sheet

Run `python source_units.py --audit-sheet < /private/Unit-Confirmations.csv`
before splitting the original list. This checks all 7,074 identities, pages and
evidence formats without database access. Filled rows still require evidence
review. For partial returns use --check and --apply as above. Both validate
the page of every supplied ID, even blank rows, before opening a connection.

### Photo and document review

Generate a fresh private manifest with `python product_readiness.py template`.
Older templates need an `allergen_reference` column immediately after
`ifra_reference`. Enter a verified reference for each product. Use forward
slashes and paths relative to the photo directory.

```sh
python product_readiness.py manifest-validate /private/evidence.csv --photo-root /private/photos
```

The optional directory check verifies each file's location, SHA-256 and image
decoding. Without the directory, the result reports `photos_checked: false`.
Neither mode signs off artwork, approves a technical claim or publishes a pack.
For the full master, review unresolved units, unnamed records and unmapped
candidates in the launch report. The stock check requires at least one active
pack per approved product with an SKU, pack label, positive quantity, positive
price and supported currency on that same pack.
