# Master intake readiness signal

The staff launch report now exposes four separate database counts:

- `source_intakes`: private snapshots accepted by the maintenance importer;
- `source_rows`: total rows across those snapshots;
- `source_candidates`: source identities retained for review;
- `reviewed_source_links`: explicit source-to-product links.

These records are not sale products. A non-zero intake count does not approve a
product, price, pack, photograph, certificate or translation. The report adds
the `private_master_intake` code gate while `source_candidates` is zero, which
keeps an empty database visibly blocked even when the static guide counts are
complete. Product publication still requires the existing catalogue, stock,
document, photo and review gates.

The command remains read-only and runs inside the existing staff-only launch
readiness endpoint or maintenance report. It never reads the private ZIP itself
and never exposes source labels to public routes.
