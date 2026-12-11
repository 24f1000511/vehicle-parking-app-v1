import re
from decimal import Decimal, InvalidOperation


def parse_lot_details(form):
    name = form.get('prime_location_name', '').strip()
    address = form.get('address', '').strip()
    pin = form.get('pin_code', '').strip()
    if not (1 <= len(name) <= 100 and 1 <= len(address) <= 255):
        raise ValueError('Enter a lot name and street address.')
    if not re.fullmatch(r'[0-9]{6}', pin):
        raise ValueError('Enter a six-digit PIN code.')
    try:
        price = Decimal(form.get('price', ''))
        precise = price.is_finite() and 0 <= price <= 999999 and price == price.quantize(Decimal('0.01'))
    except InvalidOperation:
        precise = False
    if not precise:
        raise ValueError('Enter an hourly price from ₹0 to ₹999,999 with at most two decimals.')
    try:
        spots = int(form.get('max_spots', ''))
        floors = int(form.get('num_floors', ''))
    except ValueError:
        raise ValueError('Enter whole numbers for capacity and floors.') from None
    if not 1 <= spots <= 5000 or not 1 <= floors <= min(spots, 100):
        raise ValueError('Set 1–5,000 spots and 1–100 floors, with at least one spot per floor.')
    return dict(prime_location_name=name, address=address, pin_code=pin, price=float(price),
                max_spots=spots, num_floors=floors, premium='premium' in form)


def desired_floors(spots, floors):
    per_floor, extra = divmod(spots, floors)
    floor_slots = (
        floor
        for floor in range(1, floors + 1)
        for _ in range(per_floor + (floor <= extra))
    )
    return dict(enumerate(floor_slots, 1))
