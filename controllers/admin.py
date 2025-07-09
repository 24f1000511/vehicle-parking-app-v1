from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from models.User import db, User
from models.ParkingLot import ParkingLot
from models.ParkingSpot import ParkingSpot
from models.Reservation import Reservation
from datetime import datetime, timedelta
from functools import wraps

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
    lots = ParkingLot.query.all()
    users = User.query.all()
    for user in users:
        active = next((r for r in user.reservations if r.release_time is None), None)
        user.active_spot = active.spot if active else None
    return render_template('admin_dashboard.html', lots=lots, users=users)

@admin_frame.route('/add_parking_lot', methods=['GET', 'POST'])
@admin_required
def add_parking_lot():
    if request.method == 'POST':
        prime_location_name = request.form['prime_location_name'].strip()
        address = request.form['address'].strip()
        pin_code = request.form['pin_code'].strip()
        price = float(request.form['price'])
        max_spots = int(request.form['max_spots'])
        num_floors = int(request.form['num_floors'])
        premium = 'premium' in request.form

        new_lot = ParkingLot(
            prime_location_name=prime_location_name,
            address=address,
            pin_code=pin_code,
            price=price,
            max_spots=max_spots,
            num_floors=num_floors,
            premium=premium
        )
        db.session.add(new_lot)
        db.session.commit()

        current_spot_number = 1
        spots_per_floor = max_spots // num_floors
        remaining = max_spots % num_floors

        for floor in range(1, num_floors + 1):
            count = spots_per_floor + (1 if floor <= remaining else 0)
            for _ in range(count):
                db.session.add(ParkingSpot(
                    lot_id=new_lot.id,
                    floor=floor,
                    spot_number=current_spot_number,
                    premium=premium
                ))
                current_spot_number += 1

        db.session.commit()
        flash('Parking lot added and spots auto-generated!')
        return redirect(url_for('admin.admin_dashboard'))

    return render_template('add_parking_lot.html')

@admin_frame.route('/edit_lot/<int:lot_id>', methods=['GET', 'POST'])
@admin_required
def edit_lot(lot_id):
    lot = ParkingLot.query.get_or_404(lot_id)

    if request.method == 'POST':
        lot.prime_location_name = request.form['prime_location_name']
        lot.address = request.form['address']
        lot.pin_code = request.form['pin_code']
        lot.price = float(request.form['price'])
        new_max_spots = int(request.form['max_spots'])
        new_num_floors = int(request.form['num_floors'])
        lot.premium = 'premium' in request.form

        if lot.max_spots != new_max_spots or lot.num_floors != new_num_floors:
            existing_spots = ParkingSpot.query.filter_by(lot_id=lot.id).all()

            reserved_spots = []
            free_spots = []

            for s in existing_spots:
                has_reservation = Reservation.query.filter_by(spot_id=s.id).first()
                if has_reservation:
                    reserved_spots.append(s)
                else:
                    db.session.delete(s)
            db.session.commit()

            reserved_count = len(reserved_spots)
            remaining_spots = new_max_spots - reserved_count
            current_spot_number = 1

            for spot in reserved_spots:
                spot.spot_number = current_spot_number
                current_spot_number += 1

            spots_per_floor = remaining_spots // new_num_floors
            extra = remaining_spots % new_num_floors

            for floor in range(1, new_num_floors + 1):
                count = spots_per_floor + (1 if floor <= extra else 0)
                for _ in range(count):
                    db.session.add(ParkingSpot(
                        lot_id=lot.id,
                        floor=floor,
                        spot_number=current_spot_number,
                        premium=lot.premium
                    ))
                    current_spot_number += 1

            lot.max_spots = new_max_spots
            lot.num_floors = new_num_floors

        db.session.commit()
        flash("Parking lot updated.")
        return redirect(url_for('admin.admin_dashboard'))

    return render_template('edit_parking_lot.html', lot=lot)


@admin_frame.route('/view_spots/<int:lot_id>')
@admin_required
def view_spots(lot_id):
    lot = ParkingLot.query.get_or_404(lot_id)
    spots = ParkingSpot.query.filter_by(lot_id=lot.id).all()
    return render_template('view_spots.html', lot=lot, spots=spots)

@admin_frame.route('/spot_details/<int:spot_id>')
@admin_required
def spot_details(spot_id):
    spot = ParkingSpot.query.get_or_404(spot_id)
    reservation = Reservation.query.filter_by(spot_id=spot.id, release_time=None).first()
    user = reservation.user if reservation else None
    return render_template('spot_details.html', spot=spot, user=user)

@admin_frame.route('/delete_lot/<int:lot_id>', methods=['POST'])
@admin_required
def delete_lot(lot_id):
    lot = ParkingLot.query.get_or_404(lot_id)
    db.session.delete(lot)
    db.session.commit()
    flash('Parking lot deleted successfully!')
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
    user = User.query.get_or_404(user_id)
    history = Reservation.query.filter_by(user_id=user.id).order_by(Reservation.parking_time.desc()).all()
    return render_template('user_history.html', user=user, history=history)

@admin_frame.route('/search')
@admin_required
def search():
    query = request.args.get('q', '').strip().lower()
    users = User.query.filter(User.name.ilike(f"%{query}%")).all()
    reservations = Reservation.query.filter(Reservation.vehicle_number.ilike(f"%{query}%")).all()
    users_from_vehicles = {r.user for r in reservations if r.user}

    combined_users = list(set(users + list(users_from_vehicles)))
    lots = ParkingLot.query.filter(ParkingLot.prime_location_name.ilike(f"%{query}%")).all()
    return render_template('admin_search.html', query=query, users=combined_users, lots=lots)

@admin_frame.route('/reservations')
@admin_required
def all_reservations():
    filter = request.args.get('filter', 'all')
    now = datetime.now()

    if filter == 'last_7_days':
        cutoff = now - timedelta(days=7)
        reservations = Reservation.query.filter(Reservation.parking_time >= cutoff).order_by(Reservation.parking_time.desc()).all()
    elif filter == 'last_30_days':
        cutoff = now - timedelta(days=30)
        reservations = Reservation.query.filter(Reservation.parking_time >= cutoff).order_by(Reservation.parking_time.desc()).all()
    else:
        reservations = Reservation.query.order_by(Reservation.parking_time.desc()).all()

    return render_template('reservations.html', reservations=reservations, filter=filter)
