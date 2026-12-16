"""Sourcing leads only. No implicit SKU, stock, price, test or ingredient mapping."""
from content_library import read

DATA = read('pilot.json')
OILS = {item['ref']: item for item in DATA['oils']}
GROUPS = {s['key']: s for s in DATA['sets']}


def groups(key=None):
    return [dict(group, oils=[OILS[ref] for ref in group['members']])
            for group in GROUPS.values() if key is None or group['key'] == key]


def request_brief(key):
    for group in groups():
        oils = [oil for oil in group['oils'] if key in (oil['ref'], group['key'])]
        if not oils:
            continue
        names = ', '.join(f"{o['name']} ({o['ref']})" for o in oils)
        return dict(
            application=group['application'],
            documents='Current SDS, IFRA statement for intended use, allergen disclosure, specification, relevant test reports and lot COA when available',
            request=(
                'Please check these sourcing references and identify matching House grades. '
                'The references are not pack SKUs.\n' + names +
                '\nQuote the smallest available evaluation pack of each separately. '
                'Confirm net contents, minimums, lead time, dispatch point and freight. '
                'Please ask before substituting any material. Include bulk reorder codes.'
            ))
    return None


def draft_rows():
    """For an isolated preview database only. No sellable packs or claims."""
    from taxonomy import slug
    for oil in OILS.values():
        yield {'slug': 'trial-' + slug(oil['name']), 'name': oil['name'],
               'department': 'fragrance-oils', 'collection': slug(oil['family']),
               'fragrance_family': oil['family']}


if __name__ == '__main__':
    import csv
    import sys
    rows = list(draft_rows())
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
