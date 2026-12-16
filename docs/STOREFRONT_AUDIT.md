# House of Fragrance Oils storefront audit

16 December 2026 · Source review and local staging checks, including the browse and comparison work in e3c3c46

## What changed

| Area | Finding and change | How to verify |
| --- | --- | --- |
| Home and navigation | The previous shop used a dense sequence of tile grids and generic graphics. The new house mark, citrus still life, sample and wholesale paths, nine scent families, six project checklists and seven department links give customers different starting points. | Open the menu with the keyboard, visit a family, then follow its enquiry link. |
| Department and collection pages | The same thumbnail repeated across unrelated subcategories. Each department now has a directory, with separate application, family and special sections for fragrance oils. The selected collection populates an editable enquiry. | Visit /collections/fragrance-oils/floral/ and check the pack, document and test filters. Use a filter with no matches and clear it. |
| Product details | Buyers need pack quantities, stock context and documents together. A dedicated pack panel preserves exact SKU and quantity links. Scent sections are conditional. Category art is labelled and excluded from product schema and image sitemaps. | Compare two materials, inspect their evidence, change a pack quantity and check the enquiry. Inspect a product with no photograph and one with approved media. |
| Learning and geographic discovery | Long guides needed shortcuts and clearer sources. Section links now take readers to the answer, source list and buying links. Reviewed guides reuse visible references in Article markup. The 14 market guides describe buyer research and do not guarantee shipping. | Check destination handoff, visible source links, language links and Arabic reading order. |
| Search and sharing | Department listings needed structured lists and several page types lacked social previews. Added WebSite, department lists, product note properties, page numbers, preview directives and a branded share image for non-product pages. Kept the existing canonical, sitemap, language and publication checks. | Validate the rendered JSON-LD and share previews on the final HTTPS host. No invented offers, reviews or endorsements. |
| Other public routes | Shared styling now covers comparison, quote basket, quick order, account, maker tools, support, policies, localizations and empty states. Staff workflows and print documents retain separate layouts. | Test the signed-in lifecycle with a staging mailbox and conduct a real-device keyboard and screen-reader review. |

## Launch dependencies

1. Identify the exact domain, active DNS provider, target VPS and web listener. Record the existing zone before editing it. Preserve email and ownership verification entries. Validate root and www over HTTPS, the preferred-host redirect, certificate renewal and health response.
2. Verify the deployed revision, isolated database, current backup and migration status. GitHub CI uses disposable infrastructure. Confirm the seller email, dispatch point, privacy text and response window. Review the seller profile and the required About, Policies, Wholesale and Samples pages before enabling public mode.
3. The 24 trial briefs and two sets are private sourcing candidates. Obtain approved pack codes, quantities, photos and current documents for actual products. Match each disclosure and test to its exact material. Keep proposed products outside the public catalog.
4. Review and sign off collection, guide, market and language copy individually. Recheck the public sitemap against the actual catalog, submit it to search engines and inspect representative URLs. Monitor indexing, search impressions, enquiry completion, and field performance after launch.

## Local verification

The disposable PostgreSQL suite covered 63 tests, including a 100-card pagination case. The fixture release crawler checked 110 sitemap pages. Browser tests ran at 360, 390, 768 and 1440 CSS pixels. The selected hero files transferred 56,482 or 167,142 bytes in local tests. These numbers describe test data. Production rankings, traffic, TLS and field performance remain unmeasured.

Reference reading includes [Google's ecommerce navigation guidance](https://developers.google.com/search/docs/specialty/ecommerce/help-google-understand-your-ecommerce-site-structure), [product snippets](https://developers.google.com/search/docs/appearance/structured-data/product-snippet) and [generative search guidance](https://developers.google.com/search/docs/fundamentals/ai-optimization-guide).
