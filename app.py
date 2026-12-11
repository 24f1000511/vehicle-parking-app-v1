import os
import secrets

import click
from flask import Flask, abort, redirect, request, session, url_for

from controllers.admin import admin_frame
from controllers.auth import auth_frame
from controllers.user import user_frame
from lot_rules import desired_floors
from models import ParkingLot, ParkingSpot, db


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get('PARKING_SECRET_KEY') or secrets.token_hex(32),
        SQLALCHEMY_DATABASE_URI='sqlite:///parking.db',
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax',
        SESSION_COOKIE_SECURE=os.environ.get('PARKING_SECURE_COOKIES') == '1',
    )
    if config:
        app.config.update(config)

    db.init_app(app)
    app.register_blueprint(auth_frame)
    app.register_blueprint(admin_frame)
    app.register_blueprint(user_frame)

    def csrf_token():
        if 'csrf_token' not in session:
            session['csrf_token'] = secrets.token_urlsafe(32)
        return session['csrf_token']

    @app.context_processor
    def template_helpers():
        return {'csrf_token': csrf_token}

    @app.before_request
    def validate_form_token():
        if request.method not in {'POST', 'PUT', 'PATCH', 'DELETE'}:
            return
        expected = session.get('csrf_token', '')
        supplied = request.form.get('csrf_token', '')
        if not expected or not secrets.compare_digest(expected.encode(), supplied.encode()):
            abort(400, 'The form expired. Reload the page and try again.')

    @app.get('/')
    def index():
        return redirect(url_for('auth.login'))

    @app.cli.command('seed-demo')
    def seed_demo():
        """Add fictional example lots without creating accounts."""
        demo_lots = (
            ('Riverside Demo', '12 Example Quay', '560001', 35, 12, 2, False),
            ('Central Demo', '90 Example Station Road', '560002', 50, 16, 2, True),
            ('Garden Demo', '8 Example Garden Lane', '560003', 25, 8, 1, False),
        )
        created = 0
        for name, address, pin, price, spots, floors, premium in demo_lots:
            if ParkingLot.query.filter_by(prime_location_name=name, address=address).first():
                continue
            lot = ParkingLot(prime_location_name=name, address=address, pin_code=pin,
                             price=price, max_spots=spots, num_floors=floors, premium=premium)
            lot.spots = [
                ParkingSpot(spot_number=number, floor=floor, premium=premium)
                for number, floor in desired_floors(spots, floors).items()
            ]
            db.session.add(lot)
            created += 1
        db.session.commit()
        click.echo(f'Added {created} demo parking lots.')

    with app.app_context():
        db.create_all()

    return app


app = create_app()

if __name__ == '__main__':
    app.run()
