import re
GROUPS = {
'Fragrance oils':['All fragrance oils','Candle and wax melt oils','Soap and body oils','Reed diffuser oils','Room and linen spray oils','Fine fragrance oils','Laundry and home care oils','Floral','Amber and resin','Woody','Gourmand','Citrus','Fresh and marine','Fruity','Spicy','Herbal','Seasonal collections','Discovery sets','Blending accords'],
'Wax':['Soy wax','Coconut wax','Paraffin wax','Beeswax','Container wax','Pillar wax','Wax melt wax'],
'Containers':['Glass candle jars','Ceramic jars','Candle tins','Lids','Diffuser bottles','Spray bottles','Perfume bottles','Packaging and labels'],
'Wicks and tools':['Cotton wicks','Wooden wicks','Wick tabs','Wick centering tools','Pouring pitchers','Digital scales','Thermometers','Candle dyes','Wax additives'],
'Home fragrance':['Diffuser bases','Reed sticks','Diffuser collars and stoppers','Room spray bases','Wax melt molds','Home fragrance accessories'],
'Body and bath':['Melt and pour soap bases','Soap molds','Soap colorants','Soap additives','Cosmetic bases','Cosmetic packaging','Perfume bases','Perfumery ingredients'],
'Kits':['Candle starter kits','Reed diffuser kits','Perfume making kits','Soap making kits','Fragrance discovery kits']}
def slug(s):
    return re.sub(r'[^a-z0-9]+','-',s.lower()).strip('-')
GUIDES = {
'Fragrance oil fundamentals':'Fragrance oils are concentrated aromatic compositions. Select according to documented application suitability and the current supplier safety documents.',
'Choosing fragrance for candles':'Test the actual wax, vessel, wick and fragrance combination. Record cold and hot scent and burn behavior.',
'Fragrance families and notes':'Compare sensory families on blotters. Scent notes are descriptors, not ingredient disclosures.',
'Blending fragrance oils':'Measure by mass and keep a record of each component. Check the finished blend against applicable restrictions.',
'Choosing candle wax':'Select the intended candle format and compare manufacturer specifications.',
'Wick selection and burn testing':'Test candidate wicks with the actual wax, fragrance and vessel under applicable safety standards.',
'Reed diffuser formulation':'Use a documented base and fragrance combination and test clarity, evaporation and packaging.',
'Room and linen spray formulation':'Follow validated base instructions. Water-based products may require preservation and microbial testing.',
'Soap fragrance compatibility':'Test discoloration, acceleration, separation and retention in the actual soap formulation.',
'Fine fragrance formulation':'Calculate by mass and verify the intended application, usage limits, stability and labeling.',
'SDS, IFRA and allergen documents':'An SDS communicates hazards; an IFRA certificate specifies conformity for stated applications; allergen documents support labeling.',
'Wholesale fragrance sourcing':'Specify application, quantity, destination, required documentation and lead time.',
'Product costing and margins':'Include materials, packaging, freight, labor and overhead when estimating unit costs.',
'Launching a maker business':'Start with documented suppliers, tested formulations, compliant labels and genuine feedback.',
'Packaging and labeling checklist':'Check compatibility, net quantity, warnings, business identity and applicable labeling requirements.',
'International fragrance shipping':'Carrier acceptance depends on actual composition, quantity, packaging and dangerous goods classification.'}
