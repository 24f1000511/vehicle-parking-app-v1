from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from models.User import db, User
from models.ParkingLot import ParkingLot
from models.ParkingSpot import ParkingSpot
from models.Reservation import Reservation
from functools import wraps

from sqlalchemy import func, or_

from controllers.reservations import filtered_reservations, reservation_export
from controllers.transactions import begin_parking_write
from lot_rules import desired_floors, parse_lot_details, plan_existing_spots

admin_frame = Blueprint('admin', __name__, url_prefix='/admin')

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session or session.get('role') != 'admin':
            flash('Admin access required.')
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return decorated_function

@admin_frame.route('/')
@admin_required
def admin_dashboard():
    lots = ParkingLot.query.order_by(func.lower(ParkingLot.prime_location_name), ParkingLot.id).all()
    users = User.query.order_by(func.lower(User.name), User.id).all()
    active_by_user = {}
    for reservation in Reservation.query.filter_by(release_time=None).order_by(Reservation.id.desc()):
        active_by_user.setdefault(reservation.user_id, reservation.spot)
    for user in users:
        user.active_spot = active_by_user.get(user.id)

    grouped = db.session.query(
        ParkingSpot.lot_id, ParkingSpot.status, func.count(ParkingSpot.id)
    ).group_by(ParkingSpot.lot_id, ParkingSpot.status)
    by_lot = {}
    for lot_id, status, count in grouped:
        by_lot.setdefault(lot_id, {})[status] = count

    overview = dict(lots=len(lots), spots=0, available=0, reserved=0, maintenance=0)
    for lot in lots:
        counts = by_lot.get(lot.id, {})
        lot.available_spots = counts.get('A', 0)
        lot.reserved_spots = counts.get('R', 0)
        lot.maintenance_spots = counts.get('M', 0)
        lot.current_spot_count = sum(counts.values())
        overview['spots'] += lot.current_spot_count
        overview['available'] += lot.available_spots
        overview['reserved'] += lot.reserved_spots
        overview['maintenance'] += lot.maintenance_spots
    return render_template('admin_dashboard.html', lots=lots, users=users, overview=overview)


@admin_frame.route('/add_parking_lot', methods=['GET', 'POST'])
@admin_required
def add_parking_lot():
    if request.method == 'POST':
        try:
            details = parse_lot_details(request.form)
        except ValueError as error:
            flash(str(error), 'error')
            return render_template('add_parking_lot.html', form_values=request.form), 400

        lot = ParkingLot(**details)
        for number, floor in desired_floors(lot.max_spots, lot.num_floors).items():
            lot.spots.append(ParkingSpot(spot_number=number, floor=floor, premium=lot.premium))
        db.session.add(lot)
        db.session.commit()
        flash('Parking lot and spots created.', 'success')
        return redirect(url_for('admin.admin_dashboard'))

    return render_template('add_parking_lot.html')


@admin_frame.route('/edit_lot/<int:lot_id>', methods=['GET', 'POST'])
@admin_required
def edit_lot(lot_id):
    if request.method == 'GET':
        return render_template('edit_parking_lot.html', lot=db.get_or_404(ParkingLot, lot_id))

    begin_parking_write()
    lot = db.get_or_404(ParkingLot, lot_id)
    try:
        details = parse_lot_details(request.form)
        if bool(lot.premium) != details['premium'] and Reservation.query.join(ParkingSpot).filter(
            ParkingSpot.lot_id == lot.id, Reservation.release_time.is_(None)
        ).first():
            raise ValueError('Release active reservations before changing the lot type.')

        if lot.max_spots != details['max_spots'] or lot.num_floors != details['num_floors']:
            historic_ids = {
                spot_id for (spot_id,) in db.session.query(Reservation.spot_id).join(ParkingSpot)
                .filter(ParkingSpot.lot_id == lot.id).distinct()
            }
            plan = plan_existing_spots(details['max_spots'], details['num_floors'], [
                (spot.spot_number, spot.floor, spot.id in historic_ids or spot.status != 'A')
                for spot in lot.spots
            ])
            for spot in list(lot.spots):
                if spot.spot_number in plan:
                    spot.floor = plan.pop(spot.spot_number)
                else:
                    lot.spots.remove(spot)
            for number, floor in plan.items():
                lot.spots.append(ParkingSpot(spot_number=number, floor=floor))
    except ValueError as error:
        flash(str(error), 'error')
        db.session.rollback()
        return render_template('edit_parking_lot.html', lot=lot, form_values=request.form), 400

    for field, value in details.items():
        setattr(lot, field, value)
    for spot in lot.spots:
        spot.premium = lot.premium
    db.session.commit()
    flash('Parking lot updated.', 'success')
    return redirect(url_for('admin.admin_dashboard'))


@admin_frame.get('/view_spots/<int:lot_id>')
@admin_required
def view_spots(lot_id):
    lot = db.get_or_404(ParkingLot, lot_id)
    floor = request.args.get('floor', 0, type=int)
    if not 1 <= floor <= lot.num_floors:
        floor = 0
    status = request.args.get('status', 'all')
    if status not in ('all', 'A', 'R', 'M'):
        status = 'all'
    query = ParkingSpot.query.filter_by(lot_id=lot.id)
    if floor:
        query = query.filter_by(floor=floor)
    if status != 'all':
        query = query.filter_by(status=status)
    spots = query.order_by(ParkingSpot.floor, ParkingSpot.spot_number).all()
    return render_template(
        'view_spots.html', lot=lot, spots=spots, selected_floor=floor, selected_status=status
    )


@admin_frame.post('/spots/<int:spot_id>/maintenance')
@admin_required
def toggle_maintenance(spot_id):
    begin_parking_write()
    spot = db.get_or_404(ParkingSpot, spot_id)
    if spot.status not in ('A', 'M') or Reservation.query.filter_by(
        spot_id=spot.id, release_time=None
    ).first():
        flash('Release the active reservation before changing this spot.', 'error')
    else:
        spot.status = 'M' if spot.status == 'A' else 'A'
        db.session.commit()
        if spot.status == 'M':
            flash(f'Spot {spot.spot_number} is now out of service.', 'success')
        else:
            flash(f'Spot {spot.spot_number} is available for booking.', 'success')
    return redirect(url_for('admin.view_spots', lot_id=spot.lot_id))


@admin_frame.route('/spot_details/<int:spot_id>')
@admin_required
def spot_details(spot_id):
    spot = db.get_or_404(ParkingSpot, spot_id)
    reservation = Reservation.query.filter_by(spot_id=spot.id, release_time=None).first()
    user = reservation.user if reservation else None
    return render_template('spot_details.html', spot=spot, user=user)

@admin_frame.route('/delete_lot/<int:lot_id>', methods=['POST'])
@admin_required
def delete_lot(lot_id):
    begin_parking_write()
    lot = db.get_or_404(ParkingLot, lot_id)
    has_history = Reservation.query.join(ParkingSpot).filter(ParkingSpot.lot_id == lot.id).first()
    if has_history:
        flash('Lots with reservation history cannot be deleted. Mark their spots out of service instead.', 'error')
    else:
        db.session.delete(lot)
        db.session.commit()
        flash('Parking lot deleted.', 'success')
    return redirect(url_for('admin.admin_dashboard'))


@admin_frame.route('/users')
@admin_required
def user_list():
    users = User.query.all()
    for user in users:
        active = next((r for r in user.reservations if r.release_time is None), None)
        user.active_spot = active.spot if active else None
    return render_template('user_list.html', users=users)

@admin_frame.route('/user_history/<int:user_id>')
@admin_required
def user_history(user_id):
    user = db.get_or_404(User, user_id)
    history = Reservation.query.filter_by(user_id=user.id).order_by(Reservation.parking_time.desc()).all()
    return render_template('user_history.html', user=user, history=history)

@admin_frame.route('/search')
@admin_required
def search():
    query = request.args.get('q', '').strip()[:100]
    users, lots = [], []
    if query:
        users = User.query.filter(or_(
            User.name.icontains(query, autoescape=True),
            User.username.icontains(query, autoescape=True),
            User.reservations.any(Reservation.vehicle_number.icontains(query, autoescape=True)),
        )).order_by(func.lower(User.name), User.id).all()
        lots = ParkingLot.query.filter(or_(
            ParkingLot.prime_location_name.icontains(query, autoescape=True),
            ParkingLot.pin_code.icontains(query, autoescape=True),
            ParkingLot.address.icontains(query, autoescape=True),
        )).order_by(func.lower(ParkingLot.prime_location_name), ParkingLot.id).all()
    return render_template('admin_search.html', query=query, users=users, lots=lots)


ADMIN_WINDOWS = {'all': None, 'last_7_days': 7, 'last_30_days': 30}


def _reservation_selection():
    period = request.args.get('filter', 'all')
    if period not in ADMIN_WINDOWS:
        period = 'all'
    status = request.args.get('status', 'all')
    if status not in ('all', 'active', 'completed'):
        status = 'all'
    return period, status, filtered_reservations(
        Reservation.query, days=ADMIN_WINDOWS[period], status=status
    )


@admin_frame.get('/reservations')
@admin_required
def all_reservations():
    period, status, query = _reservation_selection()
    return render_template(
        'reservations.html', reservations=query.all(), filter=period, selected_status=status
    )


@admin_frame.get('/reservations.csv')
@admin_required
def export_reservations():
    _, _, query = _reservation_selection()
    return reservation_export(query, 'parking-reservations.csv')
