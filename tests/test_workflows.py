import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier

try:
    import flask_sqlalchemy
except ModuleNotFoundError as error:
    if error.name not in ('flask', 'flask_sqlalchemy'):
        raise
    raise unittest.SkipTest('Install the web dependencies to run parking integration tests.') from error

from werkzeug.security import generate_password_hash

from app import create_app
from models import ParkingLot, ParkingSpot, Reservation, User, db


class ParkingWorkflows(unittest.TestCase):
    def setUp(self):
        self.app = create_app(dict(TESTING=True, SECRET_KEY='test-only',
                                   SQLALCHEMY_DATABASE_URI='sqlite://'))
        self.client = self.app.test_client()
        with self.app.app_context():
            driver = User(username='driver', name='Test Driver', role='user',
                          password=generate_password_hash('drive-test'))
            admin = User(username='operator', name='Test Operator', role='admin',
                         password=generate_password_hash('admin-test'))
            lot = ParkingLot(prime_location_name='Market Garage', address='River Road',
                             pin_code='560001', price=40, max_spots=2, num_floors=1, premium=False)
            lot.spots = [ParkingSpot(spot_number=1), ParkingSpot(spot_number=2)]
            db.session.add_all([driver, admin, lot])
            db.session.commit()
            self.lot_id = lot.id
            self.first_spot, self.second_spot = [spot.id for spot in lot.spots]

    def post(self, path, **fields):
        with self.client.session_transaction() as session:
            csrf = session.get('csrf_token')
            if not csrf:
                csrf = session['csrf_token'] = 'test-form-token'
        return self.client.post(path, data=dict(fields, csrf_token=csrf))

    def sign_in(self, username='driver', password='drive-test'):
        self.assertEqual(self.client.get('/login').status_code, 200)
        self.assertEqual(self.post('/login', username=username, password=password).status_code, 302)

    def reserve(self):
        response = self.post(f'/user/reserve_first/{self.lot_id}', vehicle_number=' ab 12 ',
                             mobile_number='98765-43210')
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            row = Reservation.query.one()
            self.assertEqual((row.vehicle_number, row.spot.spot_number), ('AB 12', 1))
            return row.id

    def test_driver_can_find_reserve_release_and_export(self):
        self.sign_in()
        response = self.client.get('/user/dashboard?q=River&available=1&sort=price')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Market Garage', response.data)
        self.assertEqual(self.client.get(f'/user/lot/{self.lot_id}').status_code, 200)

        reservation_id = self.reserve()
        self.post(f'/user/reserve_manual/{self.second_spot}', vehicle_number='AB 13',
                  mobile_number='9876543210')
        with self.app.app_context():
            self.assertEqual(Reservation.query.count(), 1)
            self.assertEqual(db.session.get(ParkingSpot, self.second_spot).status, 'A')

        self.assertEqual(self.client.get(f'/user/release/{reservation_id}').status_code, 405)
        self.assertEqual(self.post(f'/user/release/{reservation_id}').status_code, 302)
        with self.app.app_context():
            row = db.session.get(Reservation, reservation_id)
            self.assertEqual((row.total_cost, row.spot.status), (40, 'A'))
        self.assertEqual(self.client.get(f'/user/receipt/{reservation_id}').status_code, 200)
        response = self.client.get('/user/parking_history.csv?status=completed&range=7d')
        self.assertEqual(response.mimetype, 'text/csv')
        self.assertIn(b'Market Garage', response.data)
        self.assertIn(b'Completed,40.00', response.data)

    def test_admin_can_manage_maintenance_and_filter_exports(self):
        self.sign_in('operator', 'admin-test')
        self.assertEqual(self.client.get('/admin/').status_code, 200)
        self.assertEqual(self.client.post(f'/admin/spots/{self.first_spot}/maintenance').status_code, 400)
        self.assertEqual(self.post(f'/admin/spots/{self.first_spot}/maintenance').status_code, 302)
        with self.app.app_context():
            self.assertEqual(db.session.get(ParkingSpot, self.first_spot).status, 'M')
        self.assertEqual(self.client.get(f'/admin/view_spots/{self.lot_id}?status=M').status_code, 200)
        self.assertEqual(self.client.get('/admin/reservations?status=active').status_code, 200)
        self.assertEqual(self.client.get('/admin/reservations.csv?status=active').mimetype, 'text/csv')

    def test_admin_cannot_remove_a_lot_with_completed_history(self):
        self.sign_in()
        reservation_id = self.reserve()
        self.post(f'/user/release/{reservation_id}')
        self.post('/logout')
        self.sign_in('operator', 'admin-test')
        self.assertEqual(self.post(f'/admin/delete_lot/{self.lot_id}').status_code, 302)
        with self.app.app_context():
            self.assertIsNotNone(db.session.get(ParkingLot, self.lot_id))
            self.assertIsNotNone(db.session.get(Reservation, reservation_id).spot)

    def test_admin_counts_recorded_spots_when_legacy_capacity_differs(self):
        with self.app.app_context():
            db.session.add(ParkingSpot(lot_id=self.lot_id, spot_number=3))
            db.session.commit()
        self.sign_in('operator', 'admin-test')
        overview = self.client.get('/admin/')
        self.assertIn(b'3</strong> of <span class="admin-number">3</span> available', overview.data)
        spots = self.client.get(f'/admin/view_spots/{self.lot_id}?status=A')
        self.assertIn(b'Showing <span class="admin-number">3</span> spots', spots.data)

    def test_releasing_one_legacy_booking_does_not_free_a_shared_spot(self):
        self.sign_in()
        reservation_id = self.reserve()
        with self.app.app_context():
            other = User(username='other-driver', name='Other Driver',
                         password='legacy-password', role='user')
            db.session.add(other)
            db.session.flush()
            db.session.add(Reservation(spot_id=self.first_spot, user_id=other.id,
                                       vehicle_number='CD 34', mobile_number='9876543210',
                                       cost_per_hour=40, total_cost=0))
            db.session.commit()

        self.post(f'/user/release/{reservation_id}')
        with self.app.app_context():
            spot = db.session.get(ParkingSpot, self.first_spot)
            self.assertEqual(spot.status, 'R')
            spot.status = 'A'  # A stale status left by an older app version.
            db.session.commit()
        self.post(f'/user/reserve_manual/{self.first_spot}', vehicle_number='AB 12',
                  mobile_number='9876543210')
        with self.app.app_context():
            self.assertEqual(Reservation.query.count(), 2)

    def test_signup_and_change_password(self):
        self.assertEqual(self.client.get('/register').status_code, 200)
        self.assertEqual(self.post('/register', name='New Driver', username='new-driver',
                                   password='first-password').status_code, 302)
        self.sign_in('new-driver', 'first-password')
        self.assertEqual(self.client.get('/profile').status_code, 200)
        self.post('/profile/details', name='Updated Name')
        self.post('/profile/password', current_password='first-password',
                  password='second-password', confirm_password='second-password')
        self.post('/logout')
        self.sign_in('new-driver', 'second-password')
        with self.app.app_context():
            account = User.query.filter_by(username='new-driver').one()
            self.assertEqual(account.name, 'Updated Name')
            self.assertNotEqual(account.password, 'second-password')

    def test_demo_seed_is_repeatable_and_creates_no_accounts(self):
        runner = self.app.test_cli_runner()
        for _ in range(2):
            result = runner.invoke(args=['seed-demo'])
            self.assertEqual(result.exit_code, 0, result.output)
        with self.app.app_context():
            self.assertEqual(User.query.count(), 2)
            self.assertEqual(ParkingLot.query.count(), 4)
            seeded = ParkingLot.query.filter_by(prime_location_name='Riverside Demo').one()
            self.assertEqual(len(seeded.spots), seeded.max_spots)

    def test_legacy_accounts_keep_access_and_upgrade_password_storage(self):
        username, password = 'u' * 90, 'p' * 140
        with self.app.app_context():
            db.session.add(User(username=username, name='Legacy Driver', password=password, role='user'))
            db.session.commit()
        self.sign_in(username, password)
        self.assertEqual(self.client.get('/user/dashboard').status_code, 200)
        with self.app.app_context():
            self.assertNotEqual(User.query.filter_by(username=username).one().password, password)

    def test_two_drivers_cannot_book_the_same_spot(self):
        with TemporaryDirectory() as folder:
            uri = 'sqlite:///' + (Path(folder) / 'race-test.db').as_posix()
            app = create_app(dict(TESTING=True, SECRET_KEY='test-only',
                                  SQLALCHEMY_DATABASE_URI=uri))
            with app.app_context():
                lot = ParkingLot(prime_location_name='Race Test', address='Test Road',
                                 pin_code='560003', price=20, max_spots=1, num_floors=1, premium=False)
                spot = ParkingSpot(spot_number=1)
                lot.spots = [spot]
                users = [User(username=f'thread-{i}', name=f'Driver {i}', password='unused', role='user')
                         for i in range(2)]
                db.session.add_all([lot, *users])
                db.session.commit()
                spot_id = spot.id
                ids = [user.id for user in users]
            both_ready = Barrier(2)

            def submit(user_id):
                with app.test_client() as client:
                    with client.session_transaction() as session:
                        session.update(user_id=user_id, role='user', csrf_token='test-form-token')
                    both_ready.wait(timeout=5)
                    return client.post(f'/user/reserve_manual/{spot_id}', data=dict(
                        vehicle_number=f'TEST {user_id}', mobile_number='9876543210',
                        csrf_token='test-form-token',
                    )).status_code

            try:
                with ThreadPoolExecutor(max_workers=2) as pool:
                    self.assertEqual(list(pool.map(submit, ids)), [302, 302])
                with app.app_context():
                    self.assertEqual(Reservation.query.count(), 1)
                    self.assertEqual(db.session.get(ParkingSpot, spot_id).status, 'R')
            finally:
                with app.app_context():
                    db.engine.dispose()
