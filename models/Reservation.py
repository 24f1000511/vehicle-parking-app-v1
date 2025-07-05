from datetime import datetime
from . import db

class Reservation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    spot_id = db.Column(db.Integer, db.ForeignKey('parking_spot.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    vehicle_number = db.Column(db.String(20), nullable=False)
    mobile_number = db.Column(db.String(15), nullable=False)
    parking_time = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    release_time = db.Column(db.DateTime, nullable=True)
    cost_per_hour = db.Column(db.Float, nullable=False)
    total_cost = db.Column(db.Float, nullable=False)
