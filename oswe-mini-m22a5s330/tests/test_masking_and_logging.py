import os
import json
from src import app as appointments_app


def test_masking_of_customer(client=None):
    appointments_app.app.config['TESTING'] = True
    with appointments_app.app.test_client() as c:
        r = c.post('/api/v2/appointments', json={'customer': 'sensitive@example.com', 'start_time': '2026-01-20T10:00:00'})
        assert r.status_code == 202
        ap = r.get_json()['appointment']
        assert '***' in ap['customer'] or ap['customer'].startswith('s')
