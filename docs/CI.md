# Verification

GitHub Actions is configured to run against a disposable PostgreSQL 16 service; it never connects to the VPS or production data. It verifies taxonomy counts, migration re-run, public routes, noindex, draft isolation and enquiry creation/CSRF. No production deployment is configured. Check the actual Actions result before claiming tests passed.

The legacy-static directory contains the recovered prototype generator, CSS, JavaScript and private browser checks. Its 130 regenerated files matched the original archive byte for byte. The 21 fictional materials stay outside the Flask catalog. Run `python legacy-static/build.py` and `python legacy-static/check_routes.py` with the application environment configured to compare the 102 remaining paths. The optional Playwright check is documented in [the prototype instructions](../legacy-static/README.md).
