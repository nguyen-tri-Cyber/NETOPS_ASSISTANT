"""Private production AI agent. The portal authenticates every chat request."""
from fastapi import FastAPI
from shared.contracts import VERSION
from services.agent.product import install_product_agent

app = FastAPI(title="NetOps Agent", version=VERSION)
install_product_agent(app)

@app.get('/health')
def health():
    return {'status': 'ok', 'service': 'agent', 'mode': 'real', 'contract_version': VERSION}
