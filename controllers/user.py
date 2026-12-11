import re

from flask import Blueprint, render_template, request, redirect, url_for, session, flash

from sqlalchemy import func, or_

from controllers.reservations import filtered_reservations, reservation_export
from controllers.transactions import begin_parking_write
from models.ParkingLot import ParkingLot
from models.ParkingSpot import ParkingSpot
from models.Reservation import Reservation
from models import db
from datetime import datetime
from functools import wraps
from parking_rules import parking_charge

user_frame = Blueprint('user', __name__, url_prefix='/user')

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session or session.get('role') != 'user':
            flash('User login required.')
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return decorated_function

def _listed_lots(query='', kind='all', available=False, sort='name'):
    availability = db.session.query(
        ParkingSpot.lot_id, func.count(ParkingSpot.id).label('available')
    ).filter(
        ParkingSpot.status == 'A',
        ~ParkingSpot.reservations.any(Reservation.release_time.is_(None)),
    ).group_by(ParkingSpot.lot_id).subquery()
    open_spots = func.coalesce(availability.c.available, 0)
    lots = db.session.query(ParkingLot, open_spots).outerjoin(
        availability, ParkingLot.id == availability.c.lot_id
    )
    if query:
        lots = lots.filter(or_(
            ParkingLot.prime_location_name.icontains(query, autoescape=True),
            ParkingLot.address.icontains(query, autoescape=True),
            ParkingLot.pin_code.icontains(query, autoescape=True),
        ))
    if kind == 'premium':
        lots = lots.filter(ParkingLot.premium.is_(True))
    elif kind == 'standard':
        lots = lots.filter(ParkingLot.premium.is_not(True))
    if available:
        lots = lots.filter(open_spots > 0)
    if sort == 'price':
        lots = lots.order_by(ParkingLot.price)
    elif sort == 'availability':
        lots = lots.order_by(open_spots.desc())
    lots = lots.order_by(func.lower(ParkingLot.prime_location_name), ParkingLot.id)

    result = []
    for lot, available_spots in lots.all():
        lot.available_spots = available_spots
        result.append(lot)
    return result


@user_frame.route('/dashboard')
@login_required
def user_dashboard():
    query = request.args.get('q', '').strip()[:100]
    kind = request.args.get('kind', 'all')
    if kind not in ('all', 'standard', 'premium'):
        kind = 'all'
    sort = request.args.get('sort', 'name')
    if sort not in ('name', 'price', 'availability'):
        sort = 'name'
    available = request.args.get('available') == '1'
    lots = _listed_lots(query, kind, available, sort)
    active = Reservation.query.filter_by(user_id=session['user_id'], release_time=None).first()

    current_cost = 0
    if active:
        elapsed = (datetime.now() - active.parking_time).total_seconds()
        lot = active.spot.lot if active.spot else None
        current_cost = parking_charge(
            elapsed, active.cost_per_hour, premium=bool(lot and lot.premium)
        ).total

    return render_template(
        'user_dashboard.html', lots=lots, active=active, current_cost=current_cost,
        q=query, kind=kind, available=available, sort=sort,
    )


@user_frame.route('/lot/<int:lot_id>')
@login_required
def view_lot(lot_id):
    lot = db.get_or_404(ParkingLot, lot_id)
    spots = ParkingSpot.query.filter_by(lot_id=lot_id).order_by(
        ParkingSpot.floor, ParkingSpot.spot_number
    ).all()
    active = Reservation.query.filter_by(user_id=session['user_id'], release_time=None).first()
    return render_template('view_lot.html', lot=lot, spots=spots, active=active)

def _reserve(lot, spot=None):
    vehicle = ' '.join(request.form.get('vehicle_number', '').upper().split())
    mobile = re.sub(r'[ -]', '', request.form.get('mobile_number', '').strip())
    lot_page = url_for('user.view_lot', lot_id=lot.id)

    if not re.fullmatch(r'[A-Z0-9][A-Z0-9 -]{1,19}', vehicle):
        flash('Enter a vehicle number with 2–20 letters, numbers, spaces or hyphens.', 'error')
        return redirect(lot_page)
    if len(mobile) > 15 or not re.fullmatch(r'\+?[0-9]{7,15}', mobile):
        flash('Enter a valid mobile number with 7–15 digits.', 'error')
        return redirect(lot_page)

    user_id = session['user_id']
    if Reservation.query.filter_by(user_id=user_id, release_time=None).first():
        flash('Release your current spot before making another reservation.', 'error')
        return redirect(url_for('user.user_dashboard'))

    open_spots = ParkingSpot.query.filter(
        ParkingSpot.lot_id == lot.id,
        ParkingSpot.status == 'A',
        ~ParkingSpot.reservations.any(Reservation.release_time.is_(None)),
    )
    if spot:
        open_spots = open_spots.filter(ParkingSpot.id == spot.id)
    spot = open_spots.order_by(ParkingSpot.floor, ParkingSpot.spot_number).first()
    if not spot:
        flash('This spot is no longer available. Select an available spot or another lot.', 'error')
        return redirect(lot_page)

    spot.status = 'R'
    db.session.add(Reservation(
        spot_id=spot.id, user_id=user_id, vehicle_number=vehicle,
        mobile_number=mobile, cost_per_hour=lot.price, total_cost=0,
    ))
    db.session.commit()
    flash(f'Spot {spot.spot_number} is reserved at {lot.prime_location_name}.', 'success')
    return redirect(url_for('user.user_dashboard'))


@user_frame.post('/reserve_first/<int:lot_id>')
@login_required
def reserve_first(lot_id):
    begin_parking_write()
    return _reserve(db.get_or_404(ParkingLot, lot_id))


@user_frame.post('/reserve_manual/<int:spot_id>')
@login_required
def reserve_manual(spot_id):
    begin_parking_write()
    spot = db.get_or_404(ParkingSpot, spot_id)
    return _reserve(spot.lot, spot)


@user_frame.post('/release/<int:reservation_id>')
@login_required
def release_spot(reservation_id):
    begin_parking_write()
    reservation = Reservation.query.filter_by(
        id=reservation_id, user_id=session['user_id']
    ).first_or_404()

    if reservation.release_time is not None:
        flash('This reservation is already closed.', 'info')
        return redirect(url_for('user.user_dashboard'))

    reservation.release_time = datetime.now()
    duration_seconds = (reservation.release_time - reservation.parking_time).total_seconds()
    duration_hours = max(0, duration_seconds / 3600)
    spot = db.session.get(ParkingSpot, reservation.spot_id)
    lot = spot.lot if spot else None
    charge = parking_charge(
        duration_seconds, reservation.cost_per_hour, premium=bool(lot and lot.premium)
    )
    reservation.total_cost = charge.total

    if spot and spot.status != 'M':
        still_reserved = Reservation.query.filter(
            Reservation.spot_id == spot.id,
            Reservation.id != reservation.id,
            Reservation.release_time.is_(None),
        ).first()
        spot.status = 'R' if still_reserved else 'A'

    db.session.commit()

    formatted_start = reservation.parking_time.strftime('%d %b %Y, %I:%M %p')
    formatted_end = reservation.release_time.strftime('%d %b %Y, %I:%M %p')

    full_message = (
        f"Spot released.\n"
        f"Start: {formatted_start}\n"
        f"End: {formatted_end}\n"
        f"Duration: {duration_hours:.2f} hours\n"
        f"Total Cost: ₹{reservation.total_cost:.2f}"
    )

    if charge.fine:
        full_message += f"\nLate fee: ₹{charge.fine:.2f} after 36 hours."

    flash(full_message, 'success')
    return redirect(url_for('user.parking_history'))

HISTORY_WINDOWS = {'all': None, '7d': 7, '30d': 30}


def _history_selection():
    range_filter = request.args.get('range', 'all')
    if range_filter not in HISTORY_WINDOWS:
        range_filter = 'all'
    status = request.args.get('status', 'all')
    if status not in ('all', 'active', 'completed'):
        status = 'all'
    query = Reservation.query.filter_by(user_id=session['user_id'])
    return range_filter, status, filtered_reservations(
        query, days=HISTORY_WINDOWS[range_filter], status=status
    )


@user_frame.get('/parking_history')
@login_required
def parking_history():
    range_filter, status, query = _history_selection()
    return render_template(
        'parking_history.html', history=query.all(),
        selected_range=range_filter, selected_status=status,
    )


@user_frame.get('/parking_history.csv')
@login_required
def export_history():
    _, _, query = _history_selection()
    return reservation_export(query, 'parking-history.csv')


@user_frame.get('/receipt/<int:reservation_id>')
@login_required
def receipt(reservation_id):
    reservation = Reservation.query.filter_by(
        id=reservation_id, user_id=session['user_id']
    ).filter(Reservation.release_time.is_not(None)).first_or_404()
    duration = max(0, (reservation.release_time - reservation.parking_time).total_seconds() / 3600)
    return render_template('receipt.html', reservation=reservation, duration_hours=duration)


@user_frame.get('/search')
@login_required
def search():
    query = request.args.get('q', '').strip()[:100]
    return render_template('user_search.html', query=query, lots=_listed_lots(query))
