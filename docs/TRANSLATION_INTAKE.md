# Product translation intake and review

Unlike the general catalogue batch for initial product setup, this intake
requires the current source fingerprint on every returned draft.
The 19-language product workflow is separate from the translated buying guides,
site UI, private supplier snapshot and technical document language. Source records
are not House products. No translation is inferred from a source name.

## Return translator drafts privately

1. Export a current worklist from the dedicated maintenance environment with
   `python manage.py translation-worklist fr --product-state draft`. Use the
   supported locale, state and paging options as required. Repeat for approved
   products as needed.
2. Have a qualified translator prepare only the following exact columns in UTF-8
   CSV. Copy the product ID, locale and source digest from the worklist as text
   without modifying them. Use the translated name and description (not the
   source English text or raw supplier claims).

   ```csv
   product_id,locale,source_sha256,draft_name,draft_description
   ```

   Each returned row must have both non-empty fields. Quote CSV fields containing
   commas, quotation marks or newlines. Use plain text, not spreadsheet formulas.
   Never include costs, credentials, supplier names, review decisions or approval
   fields. Preserve the worklist privately; do not commit it to Git.
3. From the authorized server checkout, use the existing maintenance Compose
   service on the dedicated database. Store the input in a root-only directory
   with file mode 600. First preview; then apply only on explicit authorization.

   ```sh
   bash scripts/import-translation-drafts.sh --check /root/hfo-import/translation-drafts.csv
   HOUSE_IMPORT_TRANSLATIONS=1 bash scripts/import-translation-drafts.sh --apply /root/hfo-import/translation-drafts.csv
   ```

   The host wrapper refuses an unverified or dirty deployment, requires a private
   mode-600 file outside Git, and holds staging and database-operation locks.
   Preview runs the exact inserts inside a transaction and rolls back. Apply
   commits all rows or none. Maximum 20,000 rows and 32 MiB per file. Duplicate
   identities, unknown or archived products, stale source hashes, reviewed
   translations, conflicting existing drafts and malformed inputs reject the
   entire batch. A repeat of an exact unapproved draft is a no-op. Different
   drafts must be resolved using the staff review screen, never overwritten here.
   Only counts and record numbers are written to command output.
4. Staff checks each imported draft against the current source in the existing
   product translation review screen before approving. The existing migration 024
   withdraws reviewed translations on an actual change to the English name or
   description, in the same database transaction, without erasing the text.
   Re-review and approval are required. Unchanged writes, price edits and
   unrelated fields do not withdraw existing approvals. This workflow adds no
   migration or blanket withdrawal.
5. Inspect `python manage.py translation-coverage`. Approved translations only
   are eligible for localized product routes/catalogue/alternate links; counts
   do not certify linguistic accuracy or publication readiness.

This workflow imports submitted text, not machine-generated content, technical
certifications, useful translations for nonexistent products, or approvals.
The normal staging/backup restrictions remain in effect.
