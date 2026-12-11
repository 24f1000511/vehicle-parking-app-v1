# Parking App

Parking App is a Flask and SQLite reservation system for drivers and parking operators. It uses the existing Jinja views and local styles and assets.

## Start locally

Use Python 3.10 or later and install the web dependencies in a virtual environment.

```text
python -m pip install -r requirements.txt
python -m flask --app app auth set-admin admin
python -m flask --app app seed-demo
python -m flask --app app run
```

The admin command prompts privately for a password. The demo command is optional and adds three fictional lots without creating accounts. Open [the local app](http://127.0.0.1:5000) and register for a driver account or sign in as the administrator.

The app initializes `instance/parking.db` at startup. Back up any existing database before replacing the local copy. Previously used account passwords are upgraded to hashes when those accounts sign in. Reset an old default admin password with the admin command.

Set `PARKING_SECRET_KEY` to a stable random secret when you need sessions to survive restarts or share multiple processes. Set `PARKING_SECURE_COOKIES=1` when serving over HTTPS.

## Driver tools

- Filter live availability by location, address, PIN, and lot type. Sort by rate, name, or availability.
- Reserve the first open spot or select one by floor. Release it from the dashboard when you leave.
- Filter history by date and status, export the current view as CSV, or print a receipt for a completed reservation.
- Update your display name and password and review usage in the stats view.

## Operator tools

- See open, occupied, and out-of-service capacity by lot.
- Create and edit lots, filter spaces by floor and status, and take free spots out of service.
- Search by driver, vehicle, location, street, or PIN. Filter reservations and export them as CSV.
- Lot edits preserve historically used space numbers and floors. Lots with reservation history stay in the database.

## Parking charges

Charges are in INR and use the hourly rate captured at booking. Estimates and receipts apply the same tariff. Standard parking has a one-hour minimum and charges ₹100 per started 24-hour block after eight hours. Premium parking caps the hourly portion at 24 hours and charges a ₹500 fine per started 24-hour block after 36 hours. Overtime starts as soon as the stated limit is exceeded.

## Checks

```text
python -m unittest discover -s tests -v
```

The integration tests use temporary databases and synthetic accounts.
