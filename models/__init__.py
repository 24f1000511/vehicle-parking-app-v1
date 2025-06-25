from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

from .User import User
from .ParkingLot import ParkingLot
from .ParkingSpot import ParkingSpot
from .Reservation import Reservation
