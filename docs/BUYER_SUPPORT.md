# Buyer support

Apply all pending migrations including 016 (stock watches and returns), 017 (sourcing messages), 018 (invoice reconciliation) and 019 (message notices), then refresh runtime grants before changing workers. Back up the database before upgrade and verify restoration on an isolated database. Revert the app to the last compatible build if needed and preserve the data.

* Staff can review missing product data, evidence renewals, seller approvals and mail prerequisites at /staff/readiness/. The report is read-only. Document dates, file presence and product association are checked when listing tools and evidence. Each claim still requires human review.
* The sourcing form supports English and the 13 catalog languages, including right-to-left Arabic. Verify phrasing with native speakers before publication. Validation details, account and staff workflows remain in English.
* A guest can refresh the status of their last request during the same session. Verified customers see requests with their registered email under My account. A guest reference alone does not grant access.
* Only fulfilled orders can be copied into the quote basket. A changed SKU, withdrawn listing or basket overflow stops the entire operation. Prices and freight require a fresh quote.
* Staff review delivery and return requests under Returns. A decision only records a reply. Reconcile a real external refund separately. Confirm the actual return process and policy before launch.
* Verified accounts can watch packs that have no recorded stock. Alerts are visible in the account. The optional notification worker checks for active packs with stock. Set STOCK_ALERTS=1 only after approving email delivery and configuring the existing worker, inbox and start time as documented in AUDIT_REMEDIATION.md. Earlier subscriptions are excluded by the cut-off. Sent alerts stay visible and can be removed. A crash between SMTP acceptance and database commit can duplicate a message.
