from datetime import datetime, timedelta

from models.Reservation import Reservation


def filtered_reservations(query, *, days=None, status='all'):
    if days is not None:
        query = query.filter(Reservation.parking_time >= datetime.now() - timedelta(days=days))
    if status == 'active':
        query = query.filter(Reservation.release_time.is_(None))
    elif status == 'completed':
        query = query.filter(Reservation.release_time.is_not(None))
    return query.order_by(Reservation.parking_time.desc(), Reservation.id.desc())
