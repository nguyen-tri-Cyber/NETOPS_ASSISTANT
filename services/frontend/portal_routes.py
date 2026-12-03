"""Serve the production portal from the Monitoring API's single origin."""
from pathlib import Path
from fastapi.staticfiles import StaticFiles

PORTAL_DIR = Path(__file__).parent / 'portal'

def portal_html():
    return (PORTAL_DIR / 'index.html').read_text(encoding='utf-8')

class NoCacheStaticFiles(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers['Cache-Control'] = 'no-cache'
        return response

def install_portal(app):
    app.mount('/portal-assets', NoCacheStaticFiles(directory=PORTAL_DIR), name='portal-assets')
