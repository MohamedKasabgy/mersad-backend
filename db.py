import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).parent
DEMO_MODE = os.environ.get('MERSAD_DEMO_MODE') == '1'
DEMO_DIR = Path(os.environ.get('MERSAD_DEMO_DIR', ROOT / 'data' / 'demo'))
DEMO_DATABASE_ID = 0x4D525344
DATABASE = (
    DEMO_DIR / 'demo.sqlite3' if DEMO_MODE
    else Path(os.environ.get('MERSAD_DATABASE', ROOT / 'data' / 'mersad.sqlite3'))
)


def _check_database_mode(db):
    marker = db.execute('PRAGMA application_id').fetchone()[0]
    if DEMO_MODE and not marker:
        existing = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' LIMIT 1").fetchone()
        if not existing:
            db.execute(f'PRAGMA application_id={DEMO_DATABASE_ID}')
            marker = DEMO_DATABASE_ID
    if (DEMO_MODE and marker != DEMO_DATABASE_ID) or (not DEMO_MODE and marker == DEMO_DATABASE_ID):
        raise RuntimeError('MERSAD database mode does not match the server mode')

def initialize():
    DATABASE.parent.mkdir(mode=0o700 if DEMO_MODE else 0o777, parents=True, exist_ok=True)
    with connection() as db:
        db.executescript((ROOT / 'database' / 'schema.sql').read_text())
        db.execute('BEGIN IMMEDIATE')
        company_columns={r[1] for r in db.execute('PRAGMA table_info(companies)')}
        if 'status' not in company_columns:db.execute("ALTER TABLE companies ADD COLUMN status TEXT NOT NULL DEFAULT 'approved' CHECK(status IN ('pending','approved'))")
        if 'approved_at' not in company_columns:db.execute('ALTER TABLE companies ADD COLUMN approved_at TEXT')
        trip_columns={r[1] for r in db.execute('PRAGMA table_info(trips)')}
        if 'speed_limit_kph' not in trip_columns:db.execute('ALTER TABLE trips ADD COLUMN speed_limit_kph REAL')
        if 'capture_transport' not in trip_columns:db.execute("ALTER TABLE trips ADD COLUMN capture_transport TEXT NOT NULL DEFAULT 'usb'")
        columns={r[1] for r in db.execute('PRAGMA table_info(samples)')}
        if 'boot_id' not in columns:
            # Rebuild removes the v1 uniqueness rule which conflated device reboots.
            db.execute('ALTER TABLE samples RENAME TO samples_v1')
            db.execute('DROP INDEX IF EXISTS sample_trip_time')
            schema=(ROOT / 'database' / 'schema.sql').read_text()
            create=schema[schema.index('CREATE TABLE IF NOT EXISTS samples'):schema.index('CREATE TABLE IF NOT EXISTS events')]
            for statement in create.split(';'):
                if statement.strip():db.execute(statement)
            names='id,trip_id,captured_at,received_at,device_ms,source,fix_ok,latitude,longitude,speed_mps,horizontal_accuracy_m,accel,gyro,linear_accel'
            db.execute(f'INSERT INTO samples({names},position_source,position_captured_at) SELECT {names},CASE WHEN fix_ok=1 THEN \'external_gps\' END,CASE WHEN fix_ok=1 THEN captured_at END FROM samples_v1')
            db.execute('DROP TABLE samples_v1')
        columns={r[1] for r in db.execute('PRAGMA table_info(samples)')}
        for name,typ in [('sensor_age_ms','INTEGER'),('clock_uncertainty_ms','REAL'),('motion_window','TEXT')]:
            if name not in columns:db.execute(f'ALTER TABLE samples ADD COLUMN {name} {typ}')
        columns={r[1] for r in db.execute('PRAGMA table_info(users)')}
        for name in ['national_id','driving_license','commercial_registration','phone_normalized','public_rider_id','avatar_base64']:
            if name not in columns:db.execute(f'ALTER TABLE users ADD COLUMN {name} TEXT')
        from phones import normalize_phone
        for row in db.execute('SELECT id,phone FROM users').fetchall():
            db.execute('UPDATE users SET phone_normalized=? WHERE id=?',(normalize_phone(row['phone']),row['id']))
        db.execute('CREATE INDEX IF NOT EXISTS users_phone_normalized ON users(phone_normalized)')
        import hashlib
        for row in db.execute("SELECT id FROM users WHERE role='rider' AND public_rider_id IS NULL").fetchall():
            attempt=0
            while True:
                identifier='MR'+hashlib.sha256((row['id']+':'+str(attempt)).encode()).hexdigest()[:6].upper()
                if not db.execute('SELECT id FROM users WHERE public_rider_id=?',(identifier,)).fetchone():break
                attempt+=1
            db.execute('UPDATE users SET public_rider_id=? WHERE id=?',(identifier,row['id']))
        db.execute('CREATE UNIQUE INDEX IF NOT EXISTS users_public_rider_id ON users(public_rider_id) WHERE public_rider_id IS NOT NULL')
        db.execute('PRAGMA user_version=9')

@contextmanager
def connection():
    db = sqlite3.connect(DATABASE, timeout=10)
    db.row_factory = sqlite3.Row
    try:
        _check_database_mode(db)
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('PRAGMA journal_mode=WAL')
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()
