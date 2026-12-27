# International catalog
The migration seeds the 249 ISO-based country/territory registry entries from pycountry 24.6.1. This is a reference list, not a count of sovereign countries or destinations served. Country market profiles remain separate and require actual shipping, customs, sourcing and business review.
19 non-English starter catalog interfaces: French, German, Spanish, Italian, Portuguese, Polish, Arabic, Russian, Japanese, Chinese, Hausa, Swahili, Hindi, Turkish, Dutch, Korean, Thai, Vietnamese and Indonesian. English remains the main application. Staff manually enters and approves translated product names and descriptions. No automatic translation or duplicate pages are published. Localized pages use language-specific URLs and bidirectional alternate tags when PUBLIC_ORIGIN is configured. The 19 catalog languages include basket actions, pack downloads, guest request forms, validation, receipts and pagination. Technical attachments stay in the supplied language. Account and staff screens remain in English. More full application translations and country-specific catalog stock/pricing remain pending.
Google reference: https://developers.google.com/search/docs/specialty/international/localized-versions. Geographic standard: https://www.iso.org/standard/72482.html.


## Product review

Migration 024 withdraws a translation approval when the original product name or description changes. Existing text is retained. The trigger takes effect for subsequent edits. It does not certify previously approved translations.

Use the catalogue batch command for initial product setup. When returning a translator worklist for existing products, use [exact-source private translation intake](TRANSLATION_INTAKE.md), which validates the current English source fingerprint before saving drafts. Use one row per product and locale. Supported values are fr, de, es, it, pt, pl, ar, ru, ja, zh, ha, sw, hi, tr, nl, ko, th, vi and id. Open the product in staff catalog review and choose a language. The editor shows missing, draft and reviewed states for that product. Approval requires a reviewer. If another editor changed the record or the product, reload before saving. Drafts do not appear in the translated catalog, alternate links or sitemap. The primary product still needs to be eligible for publication.

Staff can open /staff/readiness/translations/ to see pending work across the catalogue. Choose the language and search by source name, localized name or slug. Counts cover every matching draft and approved product in that language. The status filter narrows the displayed rows. Each page shows at most 50 records and links directly to the selected language editor.

## Buying guide expansion

Each of the 13 supported localized buying guides now includes two additional original draft sections on technical document revisions and repeat purchase pack identity. The 26 sections require independent native review and the existing content-digest approval before public indexing. Do not treat draft text as tax, shipping, product or stock confirmation.

## Six additional starter locales

Turkish (tr), Dutch (nl), Korean (ko), Thai (th), Vietnamese (vi) and Indonesian (id) now have six-section buying guides, eight catalogue controls, five product-pack/document controls, 34 enquiry and receipt/validation strings and nine quote-basket controls each. All copy is draft pending native review. Localized product names and descriptions remain independently reviewed in the database workflow; no approved product translations or country-specific stock, payment or delivery promises have been created. English technical descriptions and any other not-yet-localized sections remain explicit. Check actual mobile layout and native phrasing before release.
