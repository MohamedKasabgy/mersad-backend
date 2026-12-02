from datetime import datetime, timedelta, timezone
import json
import sqlite3

from fastapi.testclient import TestClient
import pytest

import app
import db


def demo_sign_in(client, account, role):
    response = client.post('/demo/api/auth/login', json={
        'identifier': account['login'], 'password': account['password'], 'role': role,
    })
    assert response.status_code == 200, response.text
    return {'Authorization': f"Bearer {response.json()['token']}"}


def test_demo_round_trip_is_isolated_and_repeatable(tmp_path, monkeypatch):
    real_path = tmp_path / 'real.sqlite3'
    monkeypatch.setattr(db, 'DATABASE', real_path)
    monkeypatch.setattr(db, 'DEMO_MODE', False)
    db.initialize()
    real_contents = real_path.read_bytes()

    demo_dir = tmp_path / 'demo'
    monkeypatch.setattr(db, 'DEMO_MODE', True)
    monkeypatch.setattr(db, 'DEMO_DIR', demo_dir)
    monkeypatch.setattr(db, 'DATABASE', demo_dir / 'demo.sqlite3')
    with TestClient(app.app) as client:
        assert client.get('/api/health').status_code == 404
        assert client.get('/demo/api/health').json()['mode'] == 'demo'
        accounts = json.loads((demo_dir / 'accounts.json').read_text())
        assert len(accounts['riders']) == 5
        assert (demo_dir / 'accounts.json').stat().st_mode & 0o777 == 0o600
        manager = demo_sign_in(client, accounts['manager'], 'manager')
        rider = demo_sign_in(client, accounts['riders'][0], 'rider')
        other_rider = demo_sign_in(client, accounts['riders'][1], 'rider')
        assert len(client.get('/demo/api/riders', headers=manager).json()) == 5
        assert client.post('/demo/api/demo/trips', headers=manager).status_code == 403

        route = '/demo/api/demo/trips'
        ride = client.post(route, headers=rider).json()
        assert ride['id'].startswith('demo-')
        assert client.post(route, headers=rider).json()['id'] == ride['id']
        url = '/demo/api/trips/' + ride['id']
        assert client.get(url, headers=other_rider).status_code == 404
        assert client.post(url + '/start', headers=rider, json={}).status_code == 200
        assert client.post(url + '/samples', headers=rider, json=[]).status_code == 403

        # Move this test trip's persisted clock forward without waiting for the loop.
        started = datetime.now(timezone.utc) - timedelta(seconds=26)
        with db.connection() as conn:
            conn.execute('UPDATE trips SET started_at=? WHERE id=?', (started.isoformat(), ride['id']))
            conn.execute('DELETE FROM samples WHERE trip_id=?', (ride['id'],))
        app.advance_demo_trips()
        app.advance_demo_trips()

        detail = client.get(url, headers=manager).json()
        assert len(detail['samples']) == 25
        assert max(s['speed_mps'] for s in detail['samples']) * 3.6 == 54
        assert detail['samples'][-1]['speed_mps'] == 0
        assert len({(s['latitude'], s['longitude']) for s in detail['samples']}) > 10
        assert detail['distance_m'] > 100
        assert [e['kind'] for e in detail['events']] == ['Harsh Braking']
        assert client.get('/demo/api/events', headers=manager).json()[0]['trip_id'] == ride['id']
        assert client.get('/demo/api/reports/export?type=events&format=csv', headers=manager).status_code == 200
        assert client.post(url + '/finish', headers=rider, json={}).json()['state'] == 'completed'
        assert client.post(route, headers=rider).json()['id'] != ride['id']

    assert real_path.read_bytes() == real_contents
    monkeypatch.setattr(db, 'DEMO_MODE', False)
    with pytest.raises(RuntimeError, match='database mode'):
        db.initialize()
    monkeypatch.setattr(db, 'DEMO_MODE', True)
    monkeypatch.setattr(db, 'DATABASE', real_path)
    with pytest.raises(RuntimeError, match='database mode'):
        db.initialize()
    with sqlite3.connect(real_path) as conn:
        assert conn.execute('SELECT count(*) FROM trips').fetchone()[0] == 0
        assert conn.execute('PRAGMA application_id').fetchone()[0] == 0
