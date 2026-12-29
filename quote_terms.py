"""Verify staff quote rows before any order is inserted."""
def agreed_price(row, currency):
    if (not row['active'] or row['state']!='approved' or row['currency']!=currency
        or not all(str(row.get(k) or '').strip() for k in ('name','sku','pack_label'))):
        raise ValueError('Unavailable pack')
    value=row['tier_price'] if row['tier_price'] is not None else row['price_minor']
    for amount in (row['price_minor'],value,row['quantity']):
        if type(amount) is not int or amount<=0:
            raise ValueError('Unconfirmed quote amount')
    if value*row['quantity']>9223372036854775807:
        raise ValueError('Quote line exceeds storage limit')
    return value
