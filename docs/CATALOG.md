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
| products.csv | slug, name, department, collection | description, fragrance_family, origin_country |
| variants.csv | product_slug, sku, pack_label, price_minor, currency, available_qty | |
| collections.csv | product_slug, department, collection | |
| images.csv | product_slug, filename, alt_text | sort_order, sha256 |
| translations.csv | product_slug, locale, name, description | |
| documents.csv | product_slug, filename, kind, revision, issuer | issued_on, expires_on, sha256 |

- Products enter as drafts. Use a two-letter origin code only when documented. Slugs use lowercase letters, digits and internal hyphens.
- New pack and secondary collection assignments require a draft. Packs start inactive. Use whole counts and integer minor currency units with a three-letter currency code. SKU matching is case-sensitive. Keep quick-order separators out of SKUs.
- Translation rows accept the 13 catalog language codes. Each new translation starts as a draft. An identical repeat leaves the current approval intact. Conflicting text, unsupported languages or duplicate product and language pairs reject the entire batch. Open the staff product review and select Review product translations to compare the draft with the source.
- Asset filenames are relative to the import directory. Absolute paths, parent traversal and links outside it are rejected. Optional SHA-256 values refer to the original file. Keep the inputs mounted read-only while processing.
- Use still images up to 15 MiB and 25 million pixels. The importer corrects orientation, flattens transparent areas on white, writes a JPEG without source metadata and generates four display sizes. Supply a descriptive caption. A lower sort order appears earlier.
- PDF files up to 8 MiB are accepted for SDS, IFRA, COA, ALLERGEN, SPEC, ORIGIN and TEST records. Use YYYY-MM-DD for dates. File checks cannot authenticate the issuer, content or applicability. All new documents start unverified.
- The single-file import-catalog and import-variants commands retain their stricter duplicate rejection. Individual files can also be attached with attach-image and attach-document. Use render-images for old missing display sizes.

## Review a product

Open /staff/readiness/ or /staff/catalog/ and follow the product review link. The tabs show only the selected product, in pages of 50 records. Verify the source, rights and accuracy of each photograph, current documents, pack details, prices, stock and permissions. Refresh the review if another staff member has changed the record. Changing the caption or gallery order of an approved photo updates the public display immediately. Hide a photo before editing if another review is needed.

The primary collection is protected. Removing an additional membership leaves the product, pack stock and primary URL intact. Apply the current runtime grants before using removal. Review the product claims before changing publication status. No import command approves product claims, activates a pack, publishes a photo or verifies a document.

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
