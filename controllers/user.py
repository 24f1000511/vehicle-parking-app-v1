import re

from flask import Blueprint, render_template, request, redirect, url_for, session, flash

from controllers.transactions import begin_parking_write
from models.ParkingLot import ParkingLot
from models.ParkingSpot import ParkingSpot
from models.Reservation import Reservation
from models import db
from datetime import datetime, timedelta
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

@user_frame.route('/dashboard')
@login_required
def user_dashboard():
    lots = ParkingLot.query.all()
    active = Reservation.query.filter_by(user_id=session['user_id'], release_time=None).first()

    for lot in lots:
        lot.available_spots = sum(1 for spot in lot.spots if spot.status == 'A')

    current_cost = 0
    if active:
        elapsed = (datetime.now() - active.parking_time).total_seconds()
        current_cost = parking_charge(
            elapsed, active.cost_per_hour, premium=active.spot.lot.premium
        ).total

    return render_template('user_dashboard.html', lots=lots, active=active, current_cost=current_cost)


@user_frame.route('/lot/<int:lot_id>')
@login_required
def view_lot(lot_id):
    lot = ParkingLot.query.get_or_404(lot_id)
    spots = ParkingSpot.query.filter_by(lot_id=lot_id).all()
    return render_template('view_lot.html', lot=lot, spots=spots)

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

    if spot is None:
        spot = ParkingSpot.query.filter_by(lot_id=lot.id, status='A').order_by(
            ParkingSpot.floor, ParkingSpot.spot_number
        ).first()

    if not spot or spot.status != 'A':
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
    charge = parking_charge(
        duration_seconds, reservation.cost_per_hour, premium=bool(spot and spot.lot.premium)
    )
    reservation.total_cost = charge.total

    if spot:
        spot.status = 'A'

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

@user_frame.route('/parking_history')
@login_required
def parking_history():
    user_id = session['user_id']
    range_filter = request.args.get('range', 'all')
    now = datetime.now()

    if range_filter == '7d':
        start_date = now - timedelta(days=7)
    elif range_filter == '30d':
        start_date = now - timedelta(days=30)
    else:
        start_date = None

    query = Reservation.query.filter_by(user_id=user_id)
    if start_date:
        query = query.filter(Reservation.parking_time >= start_date)

    history = query.order_by(Reservation.parking_time.desc()).all()
    return render_template('parking_history.html', history=history, selected_range=range_filter)

@user_frame.route('/search')
def search():
    if 'user_id' not in session:
        flash('Login required.')
        return redirect(url_for('auth.login'))

    query = request.args.get('q', '').strip().lower()
    lots = ParkingLot.query.filter(ParkingLot.prime_location_name.ilike(f"%{query}%")).all()

    return render_template('user_search.html', query=query, lots=lots)
