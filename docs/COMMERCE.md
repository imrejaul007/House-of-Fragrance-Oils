# Commercial workflow (staging)

1. Import or create genuine draft products; review details and supporting evidence before approval. Set variants, stock, currency and wholesale tiers.
2. A guest or account holder adds packs, reviews quantities and submits the destination and application. A guest can later verify the same email to access formal quotations. This does not reserve stock.
3. Staff independently verifies the customer's control of the email and authority to purchase, then verifies commercial terms, actual carrier quote and tax. Staff creates a price snapshot from the approved variant/tier prices. Money is expressed in integer minor units; verify currency exponent before quoting.
4. Verified buyer accepts the quote. Staff confirms and atomically reserves stock. Actual settled payment must be independently reconciled before staff marks paid. Actual dispatch must be independently verified before fulfillment. Cancelling a confirmed unpaid order returns reserved stock; paid cancellation/refunds require separate audited accounting workflow.
5. A fulfilled order item permits one authentic review. Staff moderates publication. No synthetic reviews or points. Loyalty accrual/redemption and automated gateway, email, tax and shipping are not enabled.
6. Staff approval of application results requires a verified TEST document for the same product. Evidence and genuine PDFs must be provided by suppliers/laboratory. An approval action does not replace independent technical review.

No gateway charges are processed; no tax, carrier or origin estimates are invented. Need provider selection/credentials, business policies, and real product data before enabling public checkout.

Quote revisions (migration 013): staff may add, update or remove lines on open enquiries before a quotation exists. One non-cancelled quotation per enquiry is enforced by a partial unique index; a cancelled draft or unpaid confirmed order can be replaced while its snapshot and audit history remain intact. A selected freight quote is recorded and expires no later than the end of the carrier validity date (UTC), or the standard seven-day quote deadline, whichever is earlier. No automatic cancellation or payment is introduced.


## Quote basket verification

The English basket offers a guest form or an account request. Each translated product carries the language through edits, the enquiry form and its receipt. Product names fall back to the approved English material when the translation is missing. Only the selected pack and quantity are requested. Commercial prices and freight remain subject to a formal offer.

The server checks the reviewed list again before writing enquiry lines in one transaction. A changed or withdrawn pack requires another review. A successful guest submission clears the basket and keeps its receipt reference. A retry of the same submitted form cannot insert duplicate lines. Downloads are private and use current product and pack records. CSV output quotes cells and escapes spreadsheet formulas. JSON preserves exact text. Neither file contains contact details, prices or the number of packs in stock.

### Product-page pack planner

Products with two to thirty active packs display a native expandable multi-pack quote form. Leave a row blank or zero to skip it. Quantities are pack counts added to the existing basket. The form works without JavaScript. More than thirty options retain individual selection and quick order.

Single product-page and multi-pack forms bind the displayed product and pack identity (product ID, name, slug, variant ID, SKU, label, recorded weight) to the browser's session CSRF token using a domain-separated HMAC. Recheck selected identities and current listing eligibility before editing the basket. A stale, cross-product or invalid selection, or exceeded basket limit, leaves all existing lines unchanged. Price and stock are not bound to an offer; zero-recorded-stock active packs remain eligible for enquiry. No order, reservation or payment is created.

Product-page purchasing question panels are general prompts by department and collection, not supplier facts. Verified product specifications and application results remain governed by their existing document and review gates.
