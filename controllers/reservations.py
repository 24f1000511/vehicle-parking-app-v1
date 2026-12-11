import csv
from datetime import datetime, timedelta
from io import StringIO

from flask import Response
from sqlalchemy.orm import joinedload

from models.Reservation import Reservation
from models.ParkingSpot import ParkingSpot


def filtered_reservations(query, *, days=None, status='all'):
    if days is not None:
        query = query.filter(Reservation.parking_time >= datetime.now() - timedelta(days=days))
    if status == 'active':
        query = query.filter(Reservation.release_time.is_(None))
    elif status == 'completed':
        query = query.filter(Reservation.release_time.is_not(None))
    return query.order_by(Reservation.parking_time.desc(), Reservation.id.desc())


def _spreadsheet_text(value):
    if value and value.lstrip().startswith(('=', '+', '-', '@')):
        return "'" + value
    if value and value.startswith(('\t', '\r', '\n')):
        return "'" + value
    return value


def reservation_export(query, filename):
    buffer = StringIO()
    writer = csv.writer(buffer)
    writer.writerow(('Reservation', 'Vehicle', 'Lot', 'Spot', 'Started', 'Released', 'Status', 'Total INR'))
    for row in query.options(joinedload(Reservation.spot).joinedload(ParkingSpot.lot)).yield_per(200):
        spot = row.spot
        lot = spot.lot if spot else None
        writer.writerow((
            row.id,
            _spreadsheet_text(row.vehicle_number),
            _spreadsheet_text(lot.prime_location_name) if lot else '',
            spot.spot_number if spot else '',
            row.parking_time.isoformat(timespec='minutes'),
            row.release_time.isoformat(timespec='minutes') if row.release_time else '',
            'Completed' if row.release_time else 'Active',
            f'{row.total_cost:.2f}' if row.release_time else '',
        ))
    return Response(
        '\ufeff' + buffer.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': f'attachment; filename="{filename}"', 'Cache-Control': 'no-store'},
    )
