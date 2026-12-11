from hmac import compare_digest

import click
from flask import Blueprint, flash, render_template, request, redirect, session, url_for
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash
from models.User import db, User
from models.ParkingLot import ParkingLot
from models.ParkingSpot import ParkingSpot
from models.Reservation import Reservation
from datetime import datetime, timedelta
from sqlalchemy import func
from collections import Counter

auth_frame = Blueprint('auth', __name__)


def is_hashed(value):
    return value.startswith(('scrypt:', 'pbkdf2:')) and value.count('$') == 2


def password_matches(user, password):
    stored = user.password
    if is_hashed(stored):
        return check_password_hash(stored, password)
    if user.username.casefold() == 'admin' and stored == 'admin':
        return False
    return compare_digest(stored.encode(), password.encode())


def valid_password(password):
    return 8 <= len(password) <= 128 and bool(password.strip())


@auth_frame.cli.command('set-admin')
@click.argument('username')
@click.option('--name', default='Administrator', show_default=True)
@click.password_option()
def set_admin(username, name, password):
    username, name = username.strip(), name.strip()
    if not (1 <= len(username) <= 80 and 1 <= len(name) <= 100):
        raise click.ClickException('Enter a username and name within their field limits.')
    if not valid_password(password):
        raise click.ClickException('Use a password with 8–128 characters.')
    user = User.query.filter_by(username=username).first()
    if user and user.role != 'admin':
        raise click.ClickException('This username belongs to a driver account.')
    if not user:
        user = User(username=username, name=name, role='admin')
        db.session.add(user)
    user.password = generate_password_hash(password)
    db.session.commit()
    click.echo('Administrator credentials saved.')


@auth_frame.route('/register', methods=['GET', 'POST'])
def register():
    error = None
    if request.method == 'POST':
        uname = request.form.get('username', '').strip()
        pword = request.form.get('password', '')
        fname = request.form.get('name', '').strip()

        if uname.lower() == 'admin':
            error = "Cannot register as admin."
            return render_template('register.html', error=error)

        if not (3 <= len(uname) <= 80 and 1 <= len(fname) <= 100):
            error = 'Enter a name and a username with 3–80 characters.'
        elif not valid_password(pword):
            error = 'Use a password with 8–128 characters.'
        elif User.query.filter_by(username=uname).first():
            error = "User already exists."
        else:
            new_user = User(username=uname, password=generate_password_hash(pword), name=fname, role='user')
            db.session.add(new_user)
            try:
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                error = 'User already exists.'
            else:
                flash('Account created. Sign in to get started.', 'success')
                return redirect(url_for('auth.login'))

    return render_template('register.html', error=error)


@auth_frame.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        uname = request.form.get('username', '').strip()
        pword = request.form.get('password', '')
        user = User.query.filter_by(username=uname).first() if 1 <= len(uname) <= 80 else None

        if user and len(pword) <= 128 and password_matches(user, pword):
            if not is_hashed(user.password):
                user.password = generate_password_hash(pword)
                db.session.commit()
            session.clear()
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


@auth_frame.post('/logout')
def logout():
    session.clear()
    return redirect(url_for('auth.login'))


@auth_frame.route('/profile')
def profile():
    user_id = session.get('user_id')
    if not user_id:
        return redirect(url_for('auth.login'))

    user = User.query.get_or_404(user_id)
    history = Reservation.query.filter_by(user_id=user.id).order_by(
        Reservation.parking_time.desc(), Reservation.id.desc()
    ).all()
    return render_template('profile.html', user=user, history=history)


@auth_frame.post('/profile/details')
def edit_profile():
    user_id = session.get('user_id')
    if not user_id:
        return redirect(url_for('auth.login'))
    user = db.get_or_404(User, user_id)
    name = request.form.get('name', '').strip()
    if not 1 <= len(name) <= 100:
        flash('Enter a display name with 1–100 characters.', 'error')
    else:
        user.name = name
        db.session.commit()
        flash('Profile updated.', 'success')
    return redirect(url_for('auth.profile'))


@auth_frame.post('/profile/password')
def change_password():
    user_id = session.get('user_id')
    if not user_id:
        return redirect(url_for('auth.login'))
    user = db.get_or_404(User, user_id)
    current = request.form.get('current_password', '')
    password = request.form.get('password', '')
    confirmation = request.form.get('confirm_password', '')
    if len(current) > 128 or not password_matches(user, current):
        flash('Your current password is incorrect.', 'error')
    elif not valid_password(password):
        flash('The new password must contain 8–128 characters.', 'error')
    elif password != confirmation:
        flash('The new passwords do not match.', 'error')
    else:
        user.password = generate_password_hash(password)
        db.session.commit()
        session.pop('csrf_token', None)
        flash('Password changed.', 'success')
    return redirect(url_for('auth.profile'))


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
