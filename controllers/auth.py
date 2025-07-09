from flask import Blueprint, render_template, request, redirect, session, url_for
from models.User import db, User
from models.ParkingLot import ParkingLot
from models.ParkingSpot import ParkingSpot
from models.Reservation import Reservation
from datetime import datetime, timedelta
from sqlalchemy import func
from collections import Counter

auth_frame = Blueprint('auth', __name__)

@auth_frame.route('/register', methods=['GET', 'POST'])
def register():
    error = None
    if request.method == 'POST':
        uname = request.form['username'].strip()
        pword = request.form['password']
        fname = request.form['name'].strip()

        if uname.lower() == 'admin':
            error = "Cannot register as admin."
            return render_template('register.html', error=error)

        if User.query.filter_by(username=uname).first():
            error = "User already exists."
        else:
            new_user = User(username=uname, password=pword, name=fname, role='user')
            db.session.add(new_user)
            db.session.commit()
            return redirect(url_for('auth.login'))

    return render_template('register.html', error=error)


@auth_frame.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        uname = request.form['username'].strip()
        pword = request.form['password']
        user = User.query.filter_by(username=uname, password=pword).first()

        if user:
            session['user_id'] = user.id
            session['username'] = user.username
            session['role'] = user.role

            if user.role == 'admin':
                return redirect(url_for('admin.admin_dashboard'))
            else:
                return redirect(url_for('user.user_dashboard'))
        else:
            error = "Invalid username or password."

    return render_template('login.html', error=error)


@auth_frame.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('auth.login'))


@auth_frame.route('/profile')
def profile():
    user_id = session.get('user_id')
    if not user_id:
        return redirect(url_for('auth.login'))

    user = User.query.get_or_404(user_id)
    history = user.reservations
    return render_template('profile.html', user=user, history=history)


@auth_frame.route('/stats')
def parking_stats():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))

    role = session.get('role')
    user_id = session.get('user_id')

    if role == 'admin':
        labels = []
        counts = []
        for i in range(6, -1, -1):
            day = datetime.today() - timedelta(days=i)
            labels.append(day.strftime('%Y-%m-%d'))
            count = Reservation.query.filter(func.date(Reservation.parking_time) == day.date()).count()
            counts.append(count)

        top_lots_data = (
            db.session.query(ParkingLot.prime_location_name, func.count(Reservation.id))
            .join(ParkingSpot, ParkingSpot.lot_id == ParkingLot.id)
            .join(Reservation, Reservation.spot_id == ParkingSpot.id)
            .group_by(ParkingLot.id)
            .order_by(func.count(Reservation.id).desc())
            .limit(5)
            .all()
        )

        return render_template('parking_stats.html',
            role='admin',
            reservations_by_day_labels=labels,
            reservations_by_day_counts=counts,
            top_lots_labels=[x[0] for x in top_lots_data],
            top_lots_counts=[x[1] for x in top_lots_data]
        )

    else:
        reservations = Reservation.query.filter_by(user_id=user_id).order_by(Reservation.parking_time).all()

        date_counter = Counter([r.parking_time.strftime('%Y-%m-%d') for r in reservations])
        durations = []
        labels = []

        for r in reservations:
            labels.append(f"#{r.id}")
            if r.release_time:
                hours = round((r.release_time - r.parking_time).total_seconds() / 3600, 2)
            else:
                hours = 0
            durations.append(hours)

        return render_template('parking_stats.html',
            role='user',
            user_history_dates=list(date_counter.keys()),
            user_history_counts=list(date_counter.values()),
            user_duration_labels=labels,
            user_duration_hours=durations
        )
