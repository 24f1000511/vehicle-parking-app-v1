from . import db

class ParkingSpot(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    lot_id = db.Column(db.Integer, db.ForeignKey('parking_lot.id'), nullable=False)
    floor = db.Column(db.Integer, nullable=False, default=1)
    spot_number = db.Column(db.Integer, nullable=False) 
    premium = db.Column(db.Boolean, default=False) 
    status = db.Column(db.String(1), nullable=False, default='A')

    reservation = db.relationship('Reservation', backref='spot', uselist=False)

    __table_args__ = (db.UniqueConstraint('lot_id', 'spot_number', name='unique_spot_per_lot'),)
