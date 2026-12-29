# Product readiness and evidence intake

The combined supplier catalogue is retained as private source intake. It does
not create public products, prices, stock, photos, technical claims or
translations. A row is publishable only after staff has recorded a reviewed
source link and the normal product workflow has approved:

- product identity and House slug;
- at least one active, priced and stocked pack;
- an approved product photo with alt text;
- current verified SDS, IFRA, allergen, lot-linked COA and specification evidence, with file digests checked against the stored bytes;
- copy reviewed in each requested locale.

`product_readiness.py` provides three safe operations:

```sh
python product_readiness.py template > approved-product-evidence.csv
python product_readiness.py manifest-validate approved-product-evidence.csv
# Run the source-linked report with the maintenance role
python product_readiness.py readiness
```

The manifest validator is deliberately strict and does not approve or publish
anything. It checks relative asset paths, SHA-256 values, evidence references,
duplicate product slugs and required columns. Staff must still upload the
actual files, verify issuer/revision/expiry and use the existing review routes.

The readiness report includes all 19 supported locales. Missing translations
remain missing; no machine-generated text is treated as an approved claim.

The readiness count joins the same approved product to a reviewed source
with a documented basis, an active priced pack with recorded stock, an approved
photo with all four display sizes, current documents and reviewed translations.
The aggregate publishable flag requires every approved product in this report
to pass. It never changes the site's public mode or approves a product.
This check cannot establish physical inventory, actual pack contents, delivery
eligibility or legal approval.
