"""Original staging content, with no product availability or certification claims."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parent/'content'
def read(name):
    return json.loads((ROOT/name).read_text(encoding='utf-8'))
COLLECTIONS=read('collections.json')
def collection_copy(department,collection=None):
    d=COLLECTIONS['departments'][department]
    return dict(d,**COLLECTIONS['collections'][collection]) if collection else d

GUIDE_CONTENT=read('guides.json')

BUSINESS_CONTENT=read('business.json')
MARKET_GUIDES=read('market_guides.json')

TOOL_CONTENT=read('tools.json')
PLANNING_TOOLS=read('planning_tools.json')
GLOSSARY=read('glossary.json')

LOCALIZED_BUYING=read('localized_buying.json')

PROJECT_CONTENT=read('projects.json')
