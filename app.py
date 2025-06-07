from flask import Flask
from controllers.auth import auth_bp
from models.models import db

app = Flask(__name__)
app.secret_key = 'keep-it-secret'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///parking.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)
app.register_blueprint(auth_bp)

@app.route('/')
def home():
    return "Welcome to Vehicle Parking App. <a href='/login'>Login</a> or <a href='/register'>Register</a>"

with app.app_context():
    db.create_all()  

if __name__ == '__main__':
    app.run(debug=True)
