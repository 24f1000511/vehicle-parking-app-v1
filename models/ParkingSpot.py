from . import db

class ParkingSpot(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    lot_id = db.Column(db.Integer, db.ForeignKey('parking_lot.id'), nullable=False)
    status = db.Column(db.String(1), nullable=False, default='A')  # A = available, O = occupied
    floor = db.Column(db.Integer, nullable=False, default=1)

    reservation = db.relationship('Reservation', backref='spot', uselist=False)
