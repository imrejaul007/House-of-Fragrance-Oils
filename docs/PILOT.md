# House of Fragrance Oils pilot

## Current decision

Keep public mode off while the seller, inventory and release reviews are unconfirmed. The pilot is a sourcing shortlist selected for comparison coverage, not a verified range. It contains 24 candidate oils, split into two proposed 12-material enquiries. Each reference identifies a comparison brief. No pack identity, supplier cost, ingredient declaration, origin claim, stock, test result or seller approval has been imported.

The private staging pages are /pilot/, /pilot/candle/ and /pilot/fine/. Public mode returns 404 for these three paths. Keep staging behind the existing access restriction. Candidate descriptions and educational materials are part of the application source. Keep confidential data out of them.

The candle brief covers fruit and gourmand comparisons. The fine fragrance brief covers floral, woody, aromatic and fruity comparisons. Each card opens an editable sourcing request for a single sample. Each set opens a component list in the form, without selecting a pack, charging a card or reserving goods. Buyers must confirm grade, net contents, unit, charge, minimum, freight and any substitution before proceeding.

The sole seller is House of Fragrance Oils. The draft uses the existing 100 ml per fragrance and USD 300 wholesale order minimums. Discovery proposals require a separate quote. The seller email, dispatch point, privacy wording and response window are still blank. The commercial and returns summaries need review. The manifest contains no invented approvals.

## Phase 1 operating register

| Task | Implemented control or document | Evidence to obtain on the actual environment |
| --- | --- | --- |
| 01 | Application health compares the full migration history to source. | Record preferred HTTPS URL, staging URL, running commit, deployment owner, proxy result and health response. |
| 02 | Migration 023 preserves historical observations as unclassified. Run the staging workflow and scripts/verify-backup.sh on a trusted disposable copy. | Record the exact CI run, migration history, isolated restore result and rollback drill. |
| 03 | phase_one.py lists the missing fields without exposing their values. | Obtain seller name, monitored email, dispatch location, privacy, returns, terms, sample rules, minimums and first-response commitment from the business. |
| 04 | release.py computes content fingerprints. | Record real reviewer, date and digest for seller, About, Policies, Samples and Wholesale. Review eight collections and six guides individually. Never invent reviewer names or dates. |
| 05 | Read-only pack export and distinct oil counts are available. | Reconcile the proposed shortlist to confirmed House grades and packs. Record actual demand, lead time and replenishment evidence before committing inventory. |
| 06 | Product records distinguish sensory notes, test reports, document types and lot links. | For each intended use obtain matching documentation and supplier identity. Retire unsupported statements. |
| 07 | Staff must enter substrate and result category. Catalog filters match application and outcome on one current approved test. | Inspect failed, inconclusive, legacy and expired test cases. A pass has the scope of one recorded test. |
| 08 | Homepage selection requires an approved photo with alt text and a current verified file. | Confirm image rights, actual pack, crop and text. Record a front, label or scale detail, and intended-use view. |
| 09 | Candidate requests follow a quotation workflow. | Confirm sample and production net quantities, currency, minimum per grade, terms, response commitment, offer expiry and operational ownership. |
| 10 | Existing integration tests cover quote workflows. Pilot tests cover staging routes and application outcomes. | Run the five scenarios below using the deployed revision. Keep references and times in a private release log. |
| 11 | Test fixture simulates staff mail failure, retries and checks ten deliveries without sending email. | Verify real routing with an approved test inbox, retry logs and escalation owner. |
| 12 | Staff readiness JSON includes pending mail, counts and weekly outcomes. | Reconcile ten known submissions against enquiry records, quotes and outcomes. Distinguish simulated from actual results. Verify consent choices. |

## Operator sequence

Use a clean checkout on a restricted staging environment. Back up first, run the maintenance migration procedure in docs/VPS.md and recheck the runtime role before restarting the app. Never run test fixtures against an operational database.

    python phase_one.py
    python review_inventory.py
    python phase_one.py --database
    python phase_one.py --packs > /private/path/pack-review.jsonl

The last command exports commercially sensitive records. Use a private writable directory outside Git with restrictive permissions. The operator can also visit /staff/readiness/phase-one.json after signing in. Counts use distinct oil products including secondary collection membership. The pack export covers all departments. A missing pack produces a null SKU. A recorded stock count or document type by itself cannot establish availability or suitability.

For an isolated *preview* database only, set up an empty temporary directory and generate a products-only batch. Do not combine these fictional trial identifiers with supplier pack records.

    trial_dir="$(mktemp -d)"
    python pilot.py > "$trial_dir/products.csv"
    python manage.py catalog-batch "$trial_dir"

The preview is read-only. To exercise the importer in the disposable database, append --apply after reviewing the preview. This creates drafts without packs, prices or claims. Create or match real commercial products separately. Use manage.py catalog-templates and catalog-batch with approved inputs under the normal staff approval process. Do not run --apply against production to seed this shortlist.

## Evidence record per product

Record trial reference, seller and manufacturer identifiers, formula revision, proposed family, lot, supplier record date, intended use and base. Store notes separately from disclosed ingredients. Check current SDS, applicable IFRA document, allergen information, specifications, actual test result and the matching COA when a lot is selected. Capture grade-specific limits and units from reviewed originals only. Keep missing, conflicting and expired evidence visible to the reviewer. Keep commercial terms and media authorization separate. Record a batch label image, approved alt text and approval date before promoting the pack. Record a rejection reason or a named next step if incomplete.

## Five staged journeys

1. Guest opens one trial, edits destination and documents, sends the brief, refreshes and retries the same submission. Expect one persisted reference.
2. Open a 12-material set. Confirm its exact names, remove one material from the editable brief, and confirm the resulting request contains the remaining eleven. No product or pack is silently selected.
3. Use a verified test account with actual fixture packs. Check quotation totals, destination, freight expiry and a superseding quote. Reject the obsolete acceptance.
4. Accept a valid test quote twice, then confirm once as staff. Verify one reservation and unchanged quantities on the repeated action. Do not capture a real payment.
5. Record a fulfilled fixture under the approved test process. Reorder with one inactive pack and one changed price. Confirm a fresh quote and clear exception handling.

## Editorial review

The eight collection pages cover all oils, candles and melts, soap and body, reed diffusers, room and linen sprays, fine fragrance, laundry and home care, and discovery sets. The six guides cover fundamentals, candle selection, reed systems, supplier documents, wholesale sourcing and sample evaluation. Each has a comparison table, a printable worksheet and links to its sources. Examples illustrate arithmetic and decisions only. They are not supplier data, laboratory findings or recommended formulation levels. Reviewers must check the current source documents, the intended jurisdiction and any technical wording before approval. Only reviewed pages should enter the public launch cohort.
