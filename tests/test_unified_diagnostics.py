from tests.test_unified_auth import api, login


def test_diagnostics_is_scoped_and_does_not_reconfigure_device(api):
    auth=login(api)
    h={'X-CSRF-Token':auth['csrf_token']}
    device=api.post('/api/v2/devices',json={'name':'Diag target','host':'127.0.0.1','service_type':'tcp','port':1,'authorized':True},headers=h).json()
    response=api.post(f"/api/v2/devices/{device['id']}/diagnostics",json={'protocol':'tcp','port':1},headers=h)
    assert response.status_code==200
    assert response.json()['source']=='monitoring.probe'
    assert response.json()['result']['ok'] is False
    assert api.get(f"/api/v2/devices/{device['id']}").json()['status']=='unknown'
    assert len(api.get(f"/api/v2/devices/{device['id']}/diagnostics").json())==1
    assert api.get('/api/v2/topology').json()['links']==[]
    assert api.get('/api/v2/telemetry').json()['source']=='postgresql.metrics'


def test_uncleared_device_and_viewer_cannot_run_diagnostics(api):
    auth=login(api);h={'X-CSRF-Token':auth['csrf_token']}
    d=api.post('/api/v2/devices',json={'name':'No permission','host':'127.0.0.1','service_type':'http'},headers=h).json()
    assert api.post(f"/api/v2/devices/{d['id']}/diagnostics",json={'protocol':'http'},headers=h).status_code==403
    api.post('/api/v2/auth/logout',headers=h)
    viewer={'Authorization':'Bearer legacy-test-viewer'}
    assert api.post(f"/api/v2/devices/{d['id']}/diagnostics",json={'protocol':'http'},headers=viewer).status_code==403
