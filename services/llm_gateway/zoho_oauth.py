"""Process-local OAuth cache; refresh credentials never enter prompts or URLs."""
import asyncio
import time
from urllib.parse import urlsplit


def can_refresh(setting):
    return all(setting(key) for key in ('ZOHO_CLIENT_ID', 'ZOHO_CLIENT_SECRET', 'ZOHO_REFRESH_TOKEN'))


class TokenCache:
    def __init__(self):
        self.lock = asyncio.Lock()
        self.key = None
        self.token = ''
        self.expires_at = 0

    async def get(self, setting, client, *, rejected=None):
        accounts = (setting('ZOHO_ACCOUNTS_URL') or 'https://accounts.zoho.com').rstrip('/')
        url = urlsplit(accounts)
        if url.scheme != 'https' or not url.hostname or url.username or url.password or url.query or url.fragment or url.path:
            raise ValueError('Invalid Zoho accounts URL')
        key = tuple(setting(name) for name in (
            'ZOHO_ACCESS_TOKEN', 'ZOHO_CLIENT_ID', 'ZOHO_CLIENT_SECRET', 'ZOHO_REFRESH_TOKEN')) + (accounts,)
        async with self.lock:
            if self.key != key:
                self.key, self.token, self.expires_at = key, key[0], float('inf')
            if self.token and time.monotonic() < self.expires_at and self.token != rejected:
                return self.token
            if not can_refresh(setting):
                raise ValueError('Zoho refresh credentials are required')
            response = await client.post(accounts + '/oauth/v2/token', data={
                'grant_type': 'refresh_token', 'client_id': key[1],
                'client_secret': key[2], 'refresh_token': key[3]})
            response.raise_for_status()
            body = response.json()
            if not isinstance(body, dict) or not isinstance(body.get('access_token'), str) or not body['access_token']:
                raise ValueError('Zoho OAuth refresh failed')
            expires = body.get('expires_in')
            if type(expires) is not int or expires <= 0:
                raise ValueError('Invalid Zoho OAuth lifetime')
            self.token = body['access_token']
            self.expires_at = time.monotonic() + expires - min(30, expires / 10)
            return self.token


tokens = TokenCache()
