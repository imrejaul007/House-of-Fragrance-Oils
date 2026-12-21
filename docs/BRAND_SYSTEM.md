# House of Fragrance Oils — brand system v1
Phase 01A · Original storefront identity and editable proofs. This is not a product launch or approval for commercial printing.

## Identity and positioning
Keep the existing floral mark and accessible two-line wordmark. The mark's signature orange is a decorative identifier. Forest and reversed white variants are for print, dark panels and single-color reproduction. Use the actual house name in commercial documents; do not imply a new registered entity, lab accreditation or manufacturing origin.

| Role | Color | Use |
|---|---|---|
| Forest | #244b3f | Primary controls, navigation, headers |
| Ink | #192e29 | Main text |
| Muted | #495c53 | Secondary text |
| Brass | #795322 | Focus, accents, text links |
| Paper | #ffffff | Primary reading surface |
| Ivory | #f8f5ed | Packaging and warm backgrounds |
| Sage | #f0f4ef | Cards and secondary surfaces |
| Hero | #e8efe7 | Main editorial panel |
| Line | #d4ddd5 | Decorative dividers only |
| Field border | #78877d | Input boundary |
| Signature | #e84d16 | Original mark, not ordinary text |

Use local system fonts (Arial/Helvetica for commerce, Georgia for editorial emphasis, Courier New for short specimen labels). No external font download or tracking. Use sentence case and short functional labels; distinguish reviewed evidence, quote-only offers and draft content in words. Maintain the same design across LTR and RTL layouts.

## Source assets and implementation
- `static/brand/tokens.css`: single public palette and semantic tokens, loaded before the storefront styles on the main, account, maker and localized templates.
- `static/atelier/mark.svg`: unchanged primary mark.
- `static/brand/mark-forest.svg` and `static/brand/mark-reverse.svg`: same original shape, alternate colorways; no outside asset rights needed beyond existing project mark.
- Quotation print uses the forest mark. Its existing non-invoice disclaimer and commercial data remain intact.
- Existing approved photographs and artwork remain untouched. Staff screens retain their separate styles.

### Components
Use the semantic variables for buttons, headings, catalogue cards, forms, evidence labels, section spacing and focus. Text/background contrast for specified palette pairs is verified by tests; not a claim of full WCAG conformance. Use 46 px minimum primary button height, visible focus, native control labels and reduced motion. Preserve responsive layout and keyboard navigation; test actual browser pages.

## Editable packaging proofs
`docs/brand/` holds four vector SVG sources: fragrance front, other materials front, technical back and discovery-kit sleeve. They are outside the public static directory and explicitly marked NOT FOR SALE. Sizes are proposed panel sizes, not printer-approved dielines.

| Proof | Illustrative panel size |
|---|---|
| Fragrance oil front label | 52 × 66 mm |
| Wax, base and maker supply label | 75 × 95 mm |
| Technical back label | 65 × 105 mm |
| Discovery kit sleeve panel | 120 × 85 mm |

Before commercial production:
1. Confirm the exact bottle, closure, carton, print process and dieline, including bleed, safe area and adhesive compatibility.
2. Populate actual product/pack identity, net quantity, SKU and batch from the verified catalogue; use actual seller/supplier contact and language.
3. Have a qualified reviewer prepare the applicable regulatory content from actual material classification and market rules. Do not automatically derive a label from a generic SDS or assume a single label works globally. No fictitious hazard pictograms, certification, composition, test result or origin claim.
4. Approve the final proof, physical fit, readability, colour reproduction and barcode scan where used.
5. Store the approved version, date and scope, and link it to the exact SKU and batch where applicable. Only then photograph or render the actual product accurately.

Image standard: preserve actual pack and label; no generated stock claims. Use approved genuine photography for primary images, neutral background and consistent lighting, with supplementary context images explicitly identified where illustrative. Add accurate alt text and responsive renditions; never use a proposed label proof as a product photo.

## Acceptance
Run the repository tests, mobile and desktop browser smoke suite, and independently review the visual screenshots. Verify packaging with the operator/printer and the relevant technical reviewer. Phase 01B still requires final packaging approvals, approved photography, campaign layouts and additional component design. No publication gates, payment settings or database records are changed.
