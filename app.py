import os
import secrets

from flask import Flask, redirect, url_for

from controllers.admin import admin_frame
from controllers.auth import auth_frame
from controllers.user import user_frame
from models import db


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

    @app.get('/')
    def index():
        return redirect(url_for('auth.login'))

    with app.app_context():
        db.create_all()

    return app


app = create_app()

if __name__ == '__main__':
    app.run()
