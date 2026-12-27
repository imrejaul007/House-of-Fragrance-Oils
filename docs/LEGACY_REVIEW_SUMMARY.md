# Legacy reconciliation evidence summary

After the six private master snapshots have been imported and verified, the
legacy crosswalk can be audited separately without creating products, modifying
the database or exposing source labels, codes, or candidate IDs:

```sh
python3 master_package.py --review-summary < /root/hfo-import/HFO-private-master-reconciliation-2026-12-27.zip
```

The command checks the reviewed ZIP digest, bounds the crosswalk size, checks
its exact header and row count, rejects duplicate source identities and
unknown review states, and reports counts by legacy review status and missing
evidence field. The result describes the immutable archive, not current live
product approval. Keep the archive outside Git and the public web root.

Name-only or ambiguous matches remain review work; an absent exact match does
not authorize an invented SKU. Approved sale identities, pack/grade, stock and
price evidence, photographs, and authentic product/lot-specific technical
documents must be verified before product publication. Translation coverage
is tracked separately against actual House products in all 19 supported locales;
supplier rows are not translations or sale products.
