"""Packaging illustrations. These never alter stock, evidence or publication."""
import base64
from functools import lru_cache
from html import escape
from pathlib import Path
import re
import textwrap

ROOT = Path(__file__).resolve().parent / "static" / "house"
# Design stem, centre of the blank name area in the 1254-unit artwork, usable width.
PACKS = {
    "12ml": ("01-12ml", 874, 430), "25ml": ("02-25ml", 854, 440),
    "50ml": ("03-50ml", 844, 433), "100ml": ("04-100ml", 837, 438),
    "250ml": ("05-250ml", 845, 425), "500ml": ("06-500ml", 846, 405),
    "1kg": ("11-1kg", 814, 460),
    "1l": ("07-1l", 824, 460), "5l": ("08-5l", 802, 638),
    "10l": ("09-10l", 784, 670), "25kg": ("10-25kg", 751, 595),
}
ALIASES = {"1000g": "1kg", "1000ml": "1l", "5000ml": "5l", "10000ml": "10l", "25000g": "25kg"}


def pack_key(label):
    match = re.fullmatch(r"(\d+)(?:\.0+)?\s*(ml|l|litres?|liters?|kg|g)",
                         str(label).strip().lower())
    if not match:
        return None
    amount, unit = match.groups()
    key = amount + ("l" if unit.startswith("l") else unit)
    key = ALIASES.get(key, key)
    return key if key in PACKS else None


@lru_cache(maxsize=len(PACKS))
def backdrop(key):
    return base64.b64encode((ROOT / (PACKS[key][0] + ".webp")).read_bytes()).decode("ascii")


def illustration(name, key):
    _, center, width = PACKS[key]
    name = " ".join(str(name).split())
    rows = textwrap.wrap(name, width=18, break_on_hyphens=False)
    size = min(48, 140 // max(len(rows), 1), int(width / max(1, *(len(r) * .67 for r in rows)))) if rows else 0
    if size < 12:
        return None
    parts = []
    for index, row in enumerate(rows):
        y = center + (index - (len(rows)-1)/2) * size * 1.13 + size * .31
        parts.append(f'<text x="627" y="{y:.1f}" font-size="{size}" text-anchor="middle">{escape(row)}</text>')
    return ('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            'viewBox="0 0 1254 1254" width="1254" height="1254">'
            f'<title>{escape(name)} · {key} · Packaging illustration</title>'
            f'<image width="1254" height="1254" xlink:href="data:image/webp;base64,{backdrop(key)}"/>'
            '<g fill="#244b3f" font-family="Georgia,serif">' + ''.join(parts) + '</g></svg>')


KITS = {
    'candle-starter-kits': ['candle-making-kit'],
    'reed-diffuser-kits': ['reed-diffuser-kit'],
    'perfume-making-kits': ['perfume-making-kit'],
    'soap-making-kits': ['soap-making-kit'],
    'fragrance-discovery-kits': ['discovery-set', 'professional-set'],
}
SUPPLIES = {'soy-wax':'soy-wax', 'cotton-wicks':'cotton-wicks', 'diffuser-bases':'diffuser-base',
            'melt-and-pour-soap-bases':'soap-base', 'glass-candle-jars':'candle-jar'}
PACKAGING = ['retail-carton', 'shopping-bag', 'mailer', 'shipping-carton']
ALL_KITS = [item for items in KITS.values() for item in items]


def collection_art(dept, slug):
    if dept == 'kits':
        return KITS.get(slug, []) if slug else ALL_KITS
    if slug == 'discovery-sets':
        return KITS['fragrance-discovery-kits']
    if slug == 'packaging-and-labels':
        return PACKAGING
    if slug in SUPPLIES:
        return [SUPPLIES[slug]]
    return []
