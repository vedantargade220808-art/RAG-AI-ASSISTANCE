"""Persistent daily limits: D1 atomically reserves questions per anonymized network and globally."""
import hashlib
import hmac
import ipaddress
import os
from datetime import datetime, timedelta, timezone
from threading import Lock

import httpx
from cloudflare_ai import ACCOUNT_ID, TOKEN, DAILY_NEURONS, reservation_cost, CloudUnavailable
from vedantix_config import integer

DB_ID = os.environ.get('CLOUDFLARE_D1_DATABASE_ID', '')
D1_TOKEN = os.environ.get('CLOUDFLARE_D1_TOKEN', TOKEN)
SECRET = os.environ.get('VEDANTIX_QUOTA_SECRET', '')
USER_LIMIT = integer('VEDANTIX_DAILY_USER_LIMIT', 10, 1, 10)
GLOBAL_LIMIT = integer('VEDANTIX_DAILY_GLOBAL_LIMIT', 100, 1, 100)
SCHEMA = 'CREATE TABLE IF NOT EXISTS vedantix_daily (day TEXT PRIMARY KEY, total INTEGER NOT NULL, neurons INTEGER NOT NULL, clients TEXT NOT NULL)'
RESERVE_SQL = '''INSERT INTO vedantix_daily(day,total,neurons,clients) VALUES(?,1,CAST(? AS INTEGER),json_object(?,1))
ON CONFLICT(day) DO UPDATE SET total=total+1, neurons=neurons+excluded.neurons,
clients=json_set(clients, '$.' || ?, coalesce(json_extract(clients,'$.' || ?),0)+1)
WHERE total < CAST(? AS INTEGER) AND neurons+excluded.neurons <= CAST(? AS INTEGER)
AND coalesce(json_extract(clients,'$.' || ?),0) < CAST(? AS INTEGER)
RETURNING total, neurons, coalesce(json_extract(clients,'$.' || ?),0) AS used'''
READ_SQL = "SELECT total, neurons, coalesce(json_extract(clients,'$.' || ?),0) AS used FROM vedantix_daily WHERE day=?"


def configured():
    return bool(ACCOUNT_ID and DB_ID and D1_TOKEN and len(SECRET) >= 32)


def utc_today():
    return datetime.now(timezone.utc).date()


def client_key(address, day):
    try:
        ip = ipaddress.ip_address(address)
        # Privacy addresses within an IPv6 /64 share a budget; IPv4 NATs share one too.
        normalized = str(ipaddress.ip_network(f'{ip}/64', strict=False)) if ip.version == 6 else str(ip)
    except ValueError:
        normalized = 'unknown'
    return hmac.new(SECRET.encode(), f'{day}:{normalized}'.encode(), hashlib.sha256).hexdigest()


def usage_from(row, day):
    per_request = reservation_cost()
    maximum = min(GLOBAL_LIMIT, DAILY_NEURONS // per_request)
    total, used, neurons = (int(row.get(key, 0)) for key in ('total', 'used', 'neurons'))
    remaining = max(0, min(maximum - total, (DAILY_NEURONS - neurons) // per_request))
    reset = datetime.combine(day + timedelta(days=1), datetime.min.time(), timezone.utc).isoformat()
    return dict(enabled=True, remainingGlobal=remaining, remainingUser=max(0, min(USER_LIMIT - used, remaining)), dailyGlobalLimit=maximum,
                dailyUserLimit=USER_LIMIT, resetAt=reset, reservedNeurons=neurons)


class DailyQuota:
    def __init__(self):
        self.initialized = False
        self.pruned_day = None
        self.lock = Lock()

    def query(self, sql, params=()):
        if not configured():
            raise CloudUnavailable('Daily quota storage is unavailable')
        url = f'https://api.cloudflare.com/client/v4/accounts/{ACCOUNT_ID}/d1/database/{DB_ID}/query'
        with httpx.Client(timeout=httpx.Timeout(10, connect=4)) as client:
            result = client.post(url, headers={'Authorization': 'Bearer ' + D1_TOKEN}, json={'sql': sql, 'params': [str(item) for item in params]})
        if not result.is_success:
            raise CloudUnavailable('Daily quota storage is unavailable')
        try:
            payload = result.json()
            query = payload['result'][0]
            if not payload['success'] or not query['success']:
                raise ValueError('D1 error')
            return query['results']
        except (KeyError, TypeError, ValueError, IndexError) as exc:
            raise CloudUnavailable('Daily quota storage is unavailable') from exc

    def initialize(self):
        with self.lock:
            if not self.initialized:
                self.query(SCHEMA)
                self.initialized = True
            today = utc_today()
            if self.pruned_day != today:
                self.query('DELETE FROM vedantix_daily WHERE day < ?', (today - timedelta(days=7),))
                self.pruned_day = today

    def usage(self, address):
        self.initialize()
        day = utc_today()
        key = client_key(address, day)
        rows = self.query(READ_SQL, (key, day))
        return usage_from(rows[0] if rows else {}, day)

    def reserve(self, address):
        self.initialize()
        day = utc_today()
        key = client_key(address, day)
        cost = reservation_cost()
        if cost > DAILY_NEURONS:
            return False, usage_from({}, day)
        params = (day, cost, key, key, key, GLOBAL_LIMIT, DAILY_NEURONS, key, USER_LIMIT, key)
        rows = self.query(RESERVE_SQL, params)
        return (True, usage_from(rows[0], day)) if rows else (False, self.usage(address))


quota = DailyQuota()
