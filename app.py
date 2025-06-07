from flask import Flask, redirect, url_for
from models.user import db, User
from controllers.auth import auth_bp

app = Flask(__name__)
app.secret_key = 'super-secret-key-ig'

app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///parking.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db.init_app(app)

app.register_blueprint(auth_bp)

@app.before_request
def create_tables():
    db.create_all()
    admin = User.query.filter_by(username='admin').first()
    if not admin:
        default_admin = User(username='admin', password='admin', name='Administrator', role='admin')
        db.session.add(default_admin)
        db.session.commit()

@app.route('/')
def index():
    return redirect('/login')

@app.route('/user_dashboard')
def user_dashboard():
    return 'Welcome User!'

@app.route('/admin_dashboard')
def admin_dashboard():
    return 'Welcome Admin!'

if __name__ == '__main__':
    app.run(debug=True)
