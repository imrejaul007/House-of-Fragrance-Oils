"""Department-specific purchasing questions, never product specifications or test claims."""
DEPARTMENTS = {
    'fragrance-oils': (
        'What is the exact material identity and supported finished-product application?',
        'Which current safety, application and batch documents match this material?',
        'What net amount, pack unit and lot identification will the supplier confirm?'),
    'wax': (
        'What is the wax type and intended candle or wax melt format?',
        'Which supplier specification describes the wax and its processing guidance?',
        'What net mass and batch identification are supplied?'),
    'containers': (
        'What are the measured internal dimensions, capacity, material and closure?',
        'Which compatibility, thermal or packaging tests are available for the intended use?',
        'What is the case quantity and packaging configuration?'),
    'wicks-and-tools': (
        'What are the exact dimensions, material, model or size designation?',
        'What application guidance, equipment tolerances or maintenance instructions are available?',
        'What pack count is supplied, and which replacement components fit?'),
    'home-fragrance': (
        'What is the intended diffuser, spray or room-fragrance format and base?',
        'Which compatibility and application records match the exact material or component?',
        'What net pack or component count will the supplier confirm?'),
    'body-and-bath': (
        'What is the exact ingredient or component identity and intended finished product?',
        'Which current supplier records describe relevant use, handling and application restrictions?',
        'What net quantity, lot identification and packaging are available?'),
    'kits': (
        'Which exact components, quantities and instructions are included?',
        'Which components have current ingredient, handling and application documents?',
        'Which materials or tools must be purchased separately?'),
}
FRAGRANCE_APPLICATIONS = {
    'candle-and-wax-melt-oils': 'Which wax systems and test conditions are documented for the fragrance?',
    'soap-and-body-oils': 'Which actual soap or cosmetic base and intended use are covered by supplier evidence?',
    'reed-diffuser-oils': 'Which diffuser base, reed system and evaluation conditions are documented?',
    'room-and-linen-spray-oils': 'Which spray base, package and stability or compatibility evidence are available?',
    'fine-fragrance-oils': 'Is the material a concentrate or a finished perfume, and what application evidence covers the intended use?',
    'laundry-and-home-care-oils': 'Which cleaning formulation or substrate is supported by the recorded application evidence?',
    'discovery-sets': 'Which specific material codes and net amounts are included in the set?',
    'blending-accords': 'What is the supplied accord identity and supported application?',
}

def questions(department, collection):
    prompts=DEPARTMENTS.get(department,())
    if department=='fragrance-oils' and collection in FRAGRANCE_APPLICATIONS:
        return (FRAGRANCE_APPLICATIONS[collection],*prompts)
    return prompts
