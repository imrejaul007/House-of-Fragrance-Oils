"""Pure, read-only release diagnostics; not permission to publish."""

# Existing catalogue review flags that require resolution for the
# competitive-upgrade acceptance report. A negative test, missing current
# stock, renewal warning, or a generic documentation flag is not by itself
# proof that a product must be withdrawn. The oil-specific checks below
# follow the current staff evidence checklist.
BLOCKING_ISSUES = frozenset({
    "Name", "Description", "Origin", "Active pack", "Pack pricing", "Pack identity",
    "Approved photo and alt text", "Check SDS", "Check IFRA",
    "Check ALLERGEN", "Check SPEC",
})


def migration_status(expected, actual, *, registry_present=True):
    """Compare migration history without accessing newer schema tables."""
    expected, actual = list(expected), list(actual)
    contiguous = bool(expected) and expected == list(range(1, len(expected) + 1))
    return {
        "expected": expected,
        "actual": actual,
        "registry_present": registry_present,
        "expected_contiguous": contiguous,
        "missing": sorted(set(expected) - set(actual)),
        "unexpected": sorted(set(actual) - set(expected)),
        "ready": registry_present and contiguous and actual == expected,
    }


def classify_catalogue_issues(issues):
    """Count approved-record flags, not distinct products or legal defects."""
    result = {"blocking": [], "advisory": []}
    for item in issues:
        approved = item["approved_records"]
        if approved <= 0:
            continue
        bucket = "blocking" if item["issue"] in BLOCKING_ISSUES else "advisory"
        result[bucket].append({"issue": item["issue"], "approved_records": approved})
    for bucket in result.values():
        bucket.sort(key=lambda row: (-row["approved_records"], row["issue"]))
    return result


def catalogue_failures(counts, expected):
    """Full master coverage and same-pack checks for the launch report."""
    failures = []
    if counts["source_candidates"] < expected or counts["source_rows"] != counts["source_candidates"]:
        failures.append("private_master_intake")
    if counts["source_classified"] != expected or counts["source_units_pending"]:
        failures.append("source_unit_reconciliation")
    if counts["source_unmapped"] or counts["reviewed_source_links"] < expected:
        failures.append("reviewed_source_links")
    if counts["source_unnamed"]:
        failures.append("source_identity")
    approved = counts["approved_products"]
    if not approved or counts["eligible_products"] != approved or counts["products_with_ready_pack"] != approved:
        failures.append("approved_catalogue_and_stock")
    if not counts["priced_packs"] or counts["priced_packs"] != counts["approved_active_packs"]:
        failures.append("approved_pack_pricing")
    if counts["approved_products_with_photo"] < approved:
        failures.append("approved_product_photography")
    if not approved or counts["products_with_current_documents"] < approved:
        failures.append("technical_evidence")
    return failures
