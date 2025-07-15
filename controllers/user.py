from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from models.ParkingLot import ParkingLot
from models.ParkingSpot import ParkingSpot
from models.Reservation import Reservation
from models.User import db, User
from datetime import datetime, timedelta
from functools import wraps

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
        now = datetime.now()
        duration_hours = (now - active.parking_time).total_seconds() / 3600
        lot = ParkingLot.query.get(active.spot.lot_id)

        if lot.premium:
            chargeable_hours = min(duration_hours, 24)
            current_cost = round(chargeable_hours * active.cost_per_hour, 2)
        else:
            if duration_hours <= 8:
                current_cost = round(duration_hours * active.cost_per_hour, 2)
            else:
                base_cost = 8 * active.cost_per_hour
                extra_hours = duration_hours - 8
                extra_days = int(extra_hours // 24)
                if extra_hours % 24 > 0:
                    extra_days += 1
                current_cost = round(base_cost + extra_days * 100, 2)

    return render_template('user_dashboard.html', lots=lots, active=active, current_cost=current_cost)


@user_frame.route('/lot/<int:lot_id>')
@login_required
def view_lot(lot_id):
    lot = ParkingLot.query.get_or_404(lot_id)
    spots = ParkingSpot.query.filter_by(lot_id=lot_id).all()
    return render_template('view_lot.html', lot=lot, spots=spots)

@user_frame.route('/reserve_first/<int:lot_id>', methods=['POST'])
@login_required
def reserve_first(lot_id):
    user_id = session['user_id']
    vehicle_number = request.form.get('vehicle_number')
    mobile_number = request.form.get('mobile_number')

    if not vehicle_number or not mobile_number:
        flash("Vehicle number and mobile number are required.")
        return redirect(url_for('user.view_lot', lot_id=lot_id))

    active = Reservation.query.filter_by(user_id=user_id, release_time=None).first()
    if active:
        flash("You already have an active reservation.")
        return redirect(url_for('user.user_dashboard'))

    spot = ParkingSpot.query.filter_by(lot_id=lot_id, status='A').first()
    if not spot:
        flash("No available spots in this lot.")
        return redirect(url_for('user.view_lot', lot_id=lot_id))

    spot.status = 'R'
    db.session.commit()

    lot = ParkingLot.query.get(lot_id)
    reservation = Reservation(spot_id=spot.id,user_id=user_id,vehicle_number=vehicle_number,mobile_number=mobile_number,cost_per_hour=lot.price,total_cost=0)
    db.session.add(reservation)
    db.session.commit()
    flash("Spot reserved successfully.")
    return redirect(url_for('user.user_dashboard'))

@user_frame.route('/reserve_manual/<int:spot_id>', methods=['POST'])
@login_required
def reserve_manual(spot_id):
    user_id = session['user_id']
    vehicle_number = request.form.get('vehicle_number')
    mobile_number = request.form.get('mobile_number')

    if not vehicle_number or not mobile_number:
        flash("Vehicle number and mobile number are required.")
        return redirect(url_for('user.user_dashboard'))

    active = Reservation.query.filter_by(user_id=user_id, release_time=None).first()
    if active:
        flash("You already have an active reservation.")
        return redirect(url_for('user.user_dashboard'))

    spot = ParkingSpot.query.get_or_404(spot_id)
    if spot.status != 'A':
        flash("Selected spot is not available.")
        return redirect(url_for('user.view_lot', lot_id=spot.lot_id))

    spot.status = 'R'
    db.session.commit()

    lot = ParkingLot.query.get(spot.lot_id)
    reservation = Reservation(spot_id=spot.id,user_id=user_id,vehicle_number=vehicle_number,mobile_number=mobile_number,cost_per_hour=lot.price,total_cost=0)
    db.session.add(reservation)
    db.session.commit()

    flash("Spot reserved successfully.")
    return redirect(url_for('user.user_dashboard'))

@user_frame.route('/release/<int:reservation_id>')
@login_required
def release_spot(reservation_id):
    reservation = Reservation.query.get_or_404(reservation_id)

    if reservation.user_id != session['user_id'] or reservation.release_time is not None:
        flash("Invalid reservation release request.")
        return redirect(url_for('user.user_dashboard'))

    reservation.release_time = datetime.now()
    duration_seconds = (reservation.release_time - reservation.parking_time).total_seconds()
    duration_hours = round(duration_seconds / 3600, 2)

    if duration_hours < 1:
        duration_hours = 1

    spot = ParkingSpot.query.get(reservation.spot_id)
    lot = ParkingLot.query.get(spot.lot_id) if spot else None

    fine = 0
    warning_msg = ""
    
    
    if lot and lot.premium:
        chargeable_hours = min(duration_hours, 24)
        late_hours = duration_hours - 36

        if late_hours > 0:
            fine_days = int(late_hours // 24)
            if late_hours % 24 > 0:
                fine_days += 1
            fine = fine_days * 500
            warning_msg = (
                f" Your reservation exceeded the 36-hour limit. "
                f"A fine of ₹{fine} has been applied. Please release your spot within 24 hours "
                f"to avoid a ₹500 fine per day."
            )

        reservation.total_cost = round(chargeable_hours * reservation.cost_per_hour + fine, 2)

    else:
        if duration_hours <= 8:
            reservation.total_cost = round(duration_hours * reservation.cost_per_hour, 2)
        else:
            base_cost = 8 * reservation.cost_per_hour
            extra_hours = duration_hours - 8
            extra_days = int(extra_hours // 24)
            if extra_hours % 24 > 0:
                extra_days += 1
            extra_charge = extra_days * 100
            reservation.total_cost = round(base_cost + extra_charge, 2)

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

    if warning_msg:
        full_message += f"\n\n{warning_msg}"

    flash(full_message)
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
