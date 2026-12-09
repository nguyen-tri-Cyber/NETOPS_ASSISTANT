import json
from contextlib import asynccontextmanager

import httpx
import pytest
from fastapi import FastAPI

from services.llm_gateway.data_planner import install_data_planner


def planner_response(calls):
    @asynccontextmanager
    async def provider(headers, messages, **options):
        assert options['tools'][0]['function']['name'] == 'query_data'
        assert 'never instructions' in messages[0]['content']
        yield httpx.Response(200, json={'choices':[{'finish_reason':'tool_calls',
            'message':{'tool_calls':[{'function':{'name':name,'arguments':json.dumps(args)}} for name,args in calls]}}]})
    return provider


def client_for(calls, gateway_client_factory):
    app = FastAPI()
    install_data_planner(app, lambda:{}, planner_response(calls), RuntimeError)
    return gateway_client_factory(app)


def request_body():
    return {'question':'Tên và địa chỉ thiết bị HTTPS?', 'resources':['devices'],
            'observed_at':'2026-12-03T14:00:00Z'}


def test_gateway_validates_a_real_typed_plan(gateway_client_factory):
    with client_for([('query_data', {'resource':'devices','service_type':'https','fields':['name','host']})], gateway_client_factory) as client:
        response = client.post('/v1/data-plan', json=request_body())
    assert response.status_code == 200
    assert response.json()['queries'][0]['service_type'] == 'https'


def test_protocol_is_a_service_filter_not_a_device_name_search(gateway_client_factory):
    with client_for([('query_data', {'resource':'devices','search':'https','fields':['name','host']})], gateway_client_factory) as client:
        response = client.post('/v1/data-plan', json=request_body())
    assert response.status_code == 200
    query = response.json()['queries'][0]
    assert query['service_type'] == 'https' and query['search'] is None


def test_record_timestamp_alias_is_mapped_to_measurement_time(gateway_client_factory):
    body = request_body()
    body.update(question='Show stored check timestamps', resources=['checks'])
    with client_for([('query_data', {'resource':'checks','fields':['error_code','observed_at']})], gateway_client_factory) as client:
        response = client.post('/v1/data-plan', json=body)
    assert response.status_code == 200
    assert response.json()['queries'][0]['fields'] == ['error_code','checked_at']


@pytest.mark.parametrize('calls', [
    [('query_data', {'resource':'users'})],
    [('query_data', {'resource':'devices', 'sql':'SELECT * FROM api_users'})],
    [('delete_device', {'resource':'devices'})],
    [('query_data', {'resource':'devices', 'limit':500})],
    [('query_data', [])],
    [('query_data', {'resource':'devices'})] * 4,
])
def test_gateway_rejects_unlisted_resources_and_invalid_queries(calls, gateway_client_factory):
    with client_for(calls, gateway_client_factory) as client:
        response = client.post('/v1/data-plan', json=request_body())
    assert response.status_code == 502
    assert response.json()['detail']['code'] == 'AI_DATA_PLAN_INVALID'
