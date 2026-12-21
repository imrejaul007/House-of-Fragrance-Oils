# House of Fragrance Oils release checklist

The application defaults to a private preview. This checklist distinguishes tests run on disposable data from acceptance on the actual store.

## 1. Database and recovery

- Take a protected backup of the dedicated database. A second run of the provisioning script takes a custom-format backup before migrations. Store an encrypted copy off the host.
- Run `bash scripts/verify-backup.sh backups/FILE.dump` on a trusted archive from this project. This starts an isolated, network-disabled PostgreSQL 16 container. It restores the data, checks the schema and taxonomy, reports counts and removes its temporary volume. Compare counts with the backup source. The test omits roles and grants. Reapply runtime grants separately.
- Set `VERIFY_RESTORE=1` when provisioning to exercise the restore before migration. GitHub Actions does this on disposable databases. Leave enough disk space for the archive and restored copy.
- Apply migrations in sequence and run `python manage.py grant-runtime` via the maintenance service before changing workers. Versions 016 through 019 add stock watches, returns, private messages, invoice references and message delivery records. Migration 020 preserves the product name and pack on each new quote line. Review and reissue outstanding older drafts before acceptance. Old records cannot reliably establish historical pack sizes. Migration 021 tracks quote notifications. Migration 022 supports retiring volume prices for future quotes. Migration 023 records application outcomes and substrate. Migration 024 returns translations to draft when source descriptions or names change. Migration 025 adds authorized live quote checkout. Migration 026 adds reviewed research records. Migration 027 adds the disabled-by-default fixed direct offer and reservation workflow. Migration 030 introduces independently reviewed technical specification claims; validate pending-claim exclusion and source withdrawal before publication. Apply all pending versions before deploying the new app or notification worker. Check that /healthz returns HTTP 200. For rollback keep the database and use the last compatible application build. Do not overwrite customer records.

## 2. Catalogue and editorial approval

Run `python review_inventory.py` to list current content hashes, missing seller fields and changed approvals as CSV. This report does not grant approval. Reviewers must inspect the matching copy and supporting evidence before entering a reviewer, review date and hash.

Use the [catalogue batch guide](CATALOG.md) to preview and import products, packs, secondary collections, photos and documents together. Identical records are preserved on repeat runs. An invalid or conflicting row rolls back the entire batch. The two older single-file CSV commands reject duplicate slugs and SKUs. Load products first when using those commands. Review the imported count and use /staff/catalog/ to search by name, SKU or product slug. Use a fresh SKU for a new size or currency. Record a correction reference when changing stock. Reload and check quantities if another edit or reservation has intervened. The same screen supports previewing images and documents, checking validity dates and withdrawing approvals.

Open /staff/readiness/ to check product information, documents due for renewal, approval coverage, HTTPS origin and mail settings. A reviewer must reconcile actual stock, photos, permitted uses, delivery routes, sample terms and commercial policy. The release manifest in content/release.json must contain genuine approved seller details and current review digests. See [audit remediation](AUDIT_REMEDIATION.md).

Verify the six /projects/ checklists against the materials available. Use /finder/ to select up to four items, then compare names, packs, documents and application tests. Check the exact SKU, destination, quantity and language on the enquiry form. A recorded stock indication still requires confirmation.

## 3. Buyer and staff acceptance

- Use a controlled buyer and staff account to verify registration, email verification, guest receipt refresh, basket retry and ownership isolation. At /account/requests/ the verified email owner can see messages and associated offers. Staff can reply from the enquiry record and use /staff/inbox/ to find conversations awaiting a reply.
- Optional `MESSAGE_NOTICES=1` adds authenticated thread links to the existing notification worker. It requires the public release, SMTP settings, SOURCING_INBOX, a timezone-aware NOTIFY_SINCE and a running schedule. This is disabled by default. No message body is included. A failed send can be retried. An interruption after SMTP acceptance but before commit can duplicate mail.
- Test quotation expiry, acceptance, staff confirmation, reservation, cancellation, payment reconciliation, shipment, return, repeat order and stock alerts. Hosted test checkout is separate; the opt-in live quotation flow requires the [merchant and provider acceptance checklist](LIVE_QUOTE_CHECKOUT.md). Accountant and carrier proofs must come from the actual providers.
- Record independently issued invoices only on paid or fulfilled orders. Currency, original total and tax must match. External cancellation requires a separate cancellation reference. The staff view at /staff/reconciliation/ exposes up to 50 orders per page and a matching JSON download. Values are minor units. Keep exports private. Reconcile refunds, references and tracking with the providers. This feature does not calculate taxes, issue invoices or execute payments.
- The staff dashboard counts the first in-portal reply or offer by enquiry week. External responses are absent. Campaign attribution and aggregate page events require configuration and session consent. Confirm that withdrawal at /cookies/ stops optional measurement.

### Optional notifications

After migration and approval of the sender, configure SMTP, SOURCING_INBOX and a timezone-aware NOTIFY_SINCE. Public mode and the reviewed seller details are required. Run `python notify_enquiries.py` once from the app service or start `docker compose --profile notifications up -d --build notifications` on the approved host. Choose one scheduling method. Stop the worker with `docker compose stop notifications`. The optional service has no exposed port.

Staff alerts run when the worker is started. BUYER_RECEIPTS, STOCK_ALERTS, QUOTE_NOTICES and MESSAGE_NOTICES are separate opt-ins set to 1. Each queue attempts up to 30 records per pass. Failed sends roll back and retry on a later pass. Check worker logs for repeated failures. A crash after mail acceptance but before database commit can repeat a notification. The worker waits a minute between passes or five minutes after an error. Test with a controlled mailbox before using real customer addresses.

## 4. Search and assistant checks

Run `python verify_public.py` on an isolated copy of the approved release with PUBLIC_SITE=1 and the canonical HTTPS origin. It uses the application in process, walks the sitemap index and checks duplicate entries, HTTP responses, canonicals, robot directives, descriptions, headings and JSON-LD parsing. It checks reciprocal language links and product identities across translated pages. It compares the primary social preview, image description and canonical sitemap image list with each product gallery. It also checks exclusion of account, basket, finder, cookie and destination utility pages. The process exits nonzero for failures. It makes no external HTTP calls. It cannot verify the edge cache, TLS or crawler access.

Compare /api/discovery/v1/projects with the project_checklist MCP tool. A destination can have separate editorial research and approved market information. Neither confirms delivery for a specific request. Cross-check country_enquiry, the market page and exact SKU lookup using real, approved evidence.

After authorized deployment, check the external HTTPS host, alternate-host redirects, robots, sitemap, canonical headers, mobile layout, Search Console and field performance. Record genuine enquiries and check delivery to the monitored inbox. Public indexing, ranking, AI citations and provider delivery require live observation.

## Applying the editorial register

Export the staff CSV or run `python review_inventory.py > ../decisions.csv` in a trusted checkout. Keep the CSV outside the Docker context. Check each page and its evidence against the exported revision. Fill only the decision, reviewer and date columns for reviewed rows. Use approve or withdraw, a reviewer name suitable for publication and YYYY-MM-DD. Leave all three blank to skip a page.

1. Preview with `python review_inventory.py ../decisions.csv`. Resolve invalid or repeated paths, incomplete seller data and stale hashes before proceeding.
2. Run `python review_inventory.py ../decisions.csv --apply` on the same checkout. This replaces the local manifest as one operation. Inspect `git diff -- content/release.json` and keep the decision record privately for withdrawal history.
3. Re-export after changes. Rebuild and test the release before deploying it. Withdrawal of a required approval prevents public startup. An already running process reads the manifest only on startup.

The register records decisions by trusted reviewers. It cannot authenticate a person's identity or verify the supplied evidence. Keep write access restricted to the release team.
