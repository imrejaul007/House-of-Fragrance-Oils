"""Shared supported display exponents and exact reference-price filter conversion."""
import re
from decimal import Decimal

EXPONENTS={**dict.fromkeys(('USD','EUR','GBP','AED','INR','SAR','QAR','CAD','AUD','CHF','CNY','SGD'),2),
           **dict.fromkeys(('BHD','KWD','OMR'),3),**dict.fromkeys(('JPY','KRW'),0)}

def minor_bound(value, currency):
    """Parse nonnegative major units without rounding or float arithmetic."""
    if not value:return None
    scale=EXPONENTS.get(currency)
    if scale is None or not re.fullmatch(r'[0-9]{1,12}(?:\.[0-9]{1,3})?',value):
        raise ValueError("Invalid reference price")
    if '.' in value and len(value.split('.')[1])>scale:
        raise ValueError("Too many decimal places")
    return int(Decimal(value)*10**scale)
