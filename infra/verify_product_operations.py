"""Opt-in destructive test ONLY in a freshly created netops_ops_verify database.

Run via docker exec -i monitor-api python, feeding this file through stdin.
The parent API database is never written. Telegram is not contacted.
"""
import json
import os
import subprocess
import time

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from services.monitoring.db import Base, make_session_factory
from services.monitoring.models import Device, Incident, Notification

url = make_url(os.environ['MONITOR_DATABASE_URL']).set(database='netops_ops_verify')
engine = create_engine(url)
# Refuse an existing schema: tests must not collide with another test run.
from sqlalchemy import inspect
assert not inspect(engine).get_table_names(), 'Use a fresh dedicated verification database'
Base.metadata.create_all(engine)
sessions = make_session_factory(engine)
with sessions() as session:
    for i in range(32):
        device = Device(name='concurrent-' + str(i), host='127.0.0.1', service_type='tcp',
                        enabled=True, authorized=True)
        session.add(device)
        session.flush()
        incident = Incident(device_id=device.id, summary='verification')
        session.add(incident)
        session.flush()
        session.add(Notification(incident_id=incident.id, event='opened', channel='telegram'))
    session.commit()

env = dict(os.environ, MONITOR_DATABASE_URL=url.render_as_string(hide_password=False),
           TELEGRAM_BOT_TOKEN='verification-mock-only', TELEGRAM_CHAT_IDS='100,200',
           OPS_FIXED_TIME=str(int(time.time())))
worker = '''
import json,os
from fastapi import HTTPException
from services.monitoring.db import make_engine,make_session_factory
from services.monitoring.rate_limit import consume
from services.monitoring import rate_limit
from services.monitoring.worker import claim_due
rate_limit.time.time=lambda:float(os.environ['OPS_FIXED_TIME'])
sessions=make_session_factory(make_engine())
accepted=0
for _ in range(10):
 try:
  consume(sessions,'parallel-test',10)
  accepted+=1
 except HTTPException as e:
  assert e.status_code==429
claims=claim_due(sessions,8)
import asyncio,httpx
from services.monitoring.notify import send_pending
deliveries=[]
def respond(request):
 body=json.loads(request.content)
 deliveries.append((body['chat_id'],body['text']))
 return httpx.Response(200,json={'ok':True})
async def send():
 async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
  return await send_pending(sessions,client)
sent=asyncio.run(send())
print(json.dumps({'accepted':accepted,'claims':claims,'sent':sent,'deliveries':deliveries}))
'''
processes = [subprocess.Popen(['python', '-c', worker], env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True) for _ in range(8)]
results = []
for process in processes:
    stdout, stderr = process.communicate(timeout=60)
    assert process.returncode == 0, 'Worker failed (credentials suppressed)'
    results.append(json.loads(stdout))
claims = [did for result in results for did in result['claims']]
assert sum(result['accepted'] for result in results) == 10
assert len(claims) == len(set(claims)) == 32
deliveries = [tuple(row) for result in results for row in result['deliveries']]
assert sum(result['sent'] for result in results) == 32
assert len(deliveries) == len(set(deliveries)) == 64
print(json.dumps({'processes': 8, 'requests': 80, 'accepted': 10, 'rate_limited': 70,
                  'devices_claimed_once': 32, 'notifications_sent_once': 32,
                  'mock_deliveries': 64, 'passed': True}))
