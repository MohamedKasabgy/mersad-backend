"""A repeatable trip driven by the demo server's clock."""
from datetime import timedelta
import json
import math
import os
import secrets

from models import GPSReading, Sample

COMPANY = 'mersad-demo-company'
PREFIX = 'demo-'
SPEEDS = (0, 2.5, 5, 7.5, 10, 12.5, 15, 15, 15, 15, 15, 15,
          8, 3, 0, 0, 2, 4, 6, 8, 8, 6, 4, 2, 0)


def _route():
    # An invented short path near Jeddah, independent of any recorded trip.
    lat, lon = 21.6105, 39.1444
    points = [(lat, lon)]
    for i, speed in enumerate(SPEEDS[1:], 1):
        distance = (speed + SPEEDS[i - 1]) / 2
        heading = math.radians(70 if i < 16 else 35)
        north = distance * math.cos(heading)
        east = distance * math.sin(heading)
        lat += north / 111_320
        lon += east / (111_320 * math.cos(math.radians(lat)))
        points.append((lat, lon))
    return points


ROUTE = _route()


def samples(trip_id, started, through, after_ms=-1):
    last_second = min(len(SPEEDS) - 1, math.floor((through - started).total_seconds()))
    for second in range(after_ms // 1000 + 1, last_second + 1):
        captured = started + timedelta(seconds=second)
        lat, lon = ROUTE[second]
        yield Sample(
            captured_at=captured, device_ms=second * 1000, source='phone',
            boot_id=trip_id,
            phone_gps=GPSReading(
                captured_at=captured, fix_ok=True, latitude=lat, longitude=lon,
                speed_mps=SPEEDS[second], horizontal_accuracy_m=5,
                speed_accuracy_mps=0.2,
            ),
        )


def seed_accounts(conn, directory, password_hash, now):
    """Create a private credential file once, next to the isolated database."""
    if conn.execute('SELECT 1 FROM companies WHERE id=?', (COMPANY,)).fetchone():
        return

    credentials_path = directory / 'accounts.json'
    if not credentials_path.exists():
        accounts = {
            'manager': {'login': 'manager@mersad-demo.test', 'password': secrets.token_hex(8)},
            'riders': [
                {'login': f'MRDEMO{i}', 'password': secrets.token_hex(8)}
                for i in range(1, 6)
            ],
        }
        fd = os.open(credentials_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as file:
            json.dump(accounts, file, indent=2)
    accounts = json.loads(credentials_path.read_text())

    manager = accounts['manager']
    conn.execute(
        'INSERT INTO users(id,name,email,role,password_hash,created_at) VALUES(?,?,?,?,?,?)',
        ('demo-manager', 'Demo Manager', manager['login'], 'manager',
         password_hash(manager['password']), now),
    )
    conn.execute(
        "INSERT INTO companies(id,name,code,manager_id,status) VALUES(?,?,?,?,'approved')",
        (COMPANY, 'MERSAD Demo Team', secrets.token_hex(8).upper(), 'demo-manager'),
    )
    for number, rider in enumerate(accounts['riders'], 1):
        rider_id = f'demo-rider-{number}'
        conn.execute(
            'INSERT INTO users(id,name,email,role,password_hash,created_at,public_rider_id) '
            'VALUES(?,?,?,?,?,?,?)',
            (rider_id, f'Demo Rider {number}', f'rider{number}@mersad-demo.test', 'rider',
             password_hash(rider['password']), now, rider['login']),
        )
        conn.execute('INSERT INTO memberships VALUES(?,?)', (rider_id, COMPANY))
