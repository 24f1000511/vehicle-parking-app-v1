from sqlalchemy import text

from models import db


def begin_parking_write():
    # Acquire SQLite's writer lock before reading availability or lot capacity.
    # The Flask-SQLAlchemy teardown rolls back any early return.
    db.session.execute(text('BEGIN IMMEDIATE'))
