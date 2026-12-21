"""Bounded, read-only storefront suggestions from the existing publication model."""
from flask import url_for
import catalog
import release
from taxonomy import GROUPS, slug
from projects import PROJECTS
from content_library import GUIDE_CONTENT

PRODUCT_LIMIT = 5
RESOURCE_LIMIT = 5


def normalize_query(raw):
    if not isinstance(raw, str) or len(raw) > 120 or any(ord(c) < 32 for c in raw):
        raise ValueError("Invalid suggestion query")
    return raw.strip()


def resource_matches(q):
    """Return navigation links, never application approval or delivery claims."""
    terms = q.casefold().split()
    if not terms:
        return []
    rows = []
    def add(name, path, kind):
        label = name.casefold()
        if all(term in label for term in terms):
            rank = (label != q.casefold(), not label.startswith(q.casefold()),
                    {"Project": 0, "Collection": 1, "Guide": 2}[kind], label, path)
            rows.append((rank, dict(name=name, url=path, kind=kind)))
    for department, children in GROUPS.items():
        root = "/collections/" + slug(department) + "/"
        if not release.live() or release.review(root):
            add(department, root, "Collection")
        for child in children:
            path = root + slug(child) + "/"
            if not release.live() or release.review(path):
                add(child, path, "Collection")
    for key, project in PROJECTS.items():
        add(project[0], "/projects/" + key + "/", "Project")
    for key, guide in GUIDE_CONTENT.items():
        path = "/learn/" + key + "/"
        if release.available(path):
            add(guide["title"], path, "Guide")
    return [item for _, item in sorted(rows, key=lambda row: row[0])[:RESOURCE_LIMIT]]


def suggest(c, q):
    # Keep the dropdown bounded; the normal search form supports longer queries.
    if len(q) < 2 or len(q.split()) > 8:
        return []
    matches = catalog.search(c, q=q, limit=PRODUCT_LIMIT, sort='relevance')
    products = [dict(name=p["name"], url=url_for("detail", product=p["slug"]),
                     kind="Product") for p in matches[:PRODUCT_LIMIT]]
    return products + resource_matches(q)
