from . import db

class ParkingLot(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    prime_location_name = db.Column(db.String(100), nullable=False)
    address = db.Column(db.String(255), nullable=False)
    pin_code = db.Column(db.String(6), nullable=False)
    price = db.Column(db.Float, nullable=False)
    max_spots = db.Column(db.Integer, nullable=False)
    num_floors = db.Column(db.Integer, nullable=False, default=1)
    premium = db.Column(db.Boolean, default=False) 

    spots = db.relationship('ParkingSpot', backref='lot', lazy=True, cascade='all, delete-orphan')
