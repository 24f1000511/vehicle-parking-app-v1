from flask import Flask, redirect, session, render_template, flash
from models.User import db, User
from models.ParkingLot import ParkingLot
from controllers.auth import auth_frame
from controllers.admin import admin_frame
from controllers.user import user_frame

app = Flask(__name__)
app.secret_key = 'super-secret-key-ig'

app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///parking.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db.init_app(app)

app.register_blueprint(auth_frame, url_prefix='/')
app.register_blueprint(admin_frame)
app.register_blueprint(user_frame)
@app.before_request
def create_tables():
    with app.app_context():
        db.create_all()
        admin = User.query.filter_by(username='admin').first()
        if not admin:
            default_admin = User(username='admin', password='admin', name='Administrator', role='admin')
            db.session.add(default_admin)
            db.session.commit()

@app.route('/')
def index():
    return redirect('/login')

if __name__ == '__main__':
    app.run(debug=True)