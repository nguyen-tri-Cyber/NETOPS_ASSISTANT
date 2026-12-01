"""Opt-in E2E against the dedicated netops-product-e2e stack, never an existing DB.

Run after compose.product.yaml + compose.lab.yaml + compose.product-lab.yaml on port 18130.
Creates/removes only product-e2e-* devices through the actual authenticated API.
"""
import json
from pathlib import Path
import httpx

BASE = 'http://127.0.0.1:18130'


def main():
    report = {'base':BASE, 'checks':[], 'diagnostics':[], 'ai':{}}
    created = []
    with httpx.Client(base_url=BASE, trust_env=False, timeout=180) as client:
        response = client.post('/api/v2/auth/login',json={'username':'admin','password':'product-e2e-password'})
        response.raise_for_status()
        client.headers['X-CSRF-Token'] = response.json()['csrf_token']
        def api(method,path,**kwargs):
            r=client.request(method,'/api/v2'+path,**kwargs)
            r.raise_for_status()
            return r.json() if r.status_code!=204 else None
        try:
            assert client.post('/api/v1/chat',json={'question':'test'}).status_code==404
            targets=[('http','lab-web',8080,'/'),('dns','lab-dns',5353,'/lab.test'),
                     ('tcp','lab-web',8080,'/'),('icmp','lab-web',None,'/'),('tls','lab-tls',8443,'/')]
            for protocol,host,port,path in targets:
                d=api('POST','/devices',json={'name':'product-e2e-'+protocol,'host':host,'service_type':protocol,
                                             'port':port,'path':path,'authorized':True,'interval_seconds':300})
                created.append(d['id'])
                check=api('POST',f"/devices/{d['id']}/check")
                assert check['ok'] is True, f'{protocol} real probe failed: {check.get("error_code")}'
                report['checks'].append({'protocol':protocol,'ok':check['ok']})
                diag=api('POST',f"/devices/{d['id']}/diagnostics",json={'protocol':protocol,'port':port,'path':path})
                assert diag['result']['ok'] is True, f'{protocol} diagnostic failed'
                report['diagnostics'].append({'protocol':protocol,'ok':True,'source':diag['source']})
            failed=api('POST','/devices',json={'name':'product-e2e-incident','host':'lab-web','service_type':'tcp','port':1,'authorized':True,'interval_seconds':300})
            created.append(failed['id'])
            for _ in range(3):api('POST',f"/devices/{failed['id']}/check")
            incidents=api('GET','/incidents?open_only=true')
            incident=next(i for i in incidents if i['device_id']==failed['id'])
            topology=api('GET','/topology');assert topology['links']==[]
            telemetry=api('GET','/telemetry');assert len(telemetry['metrics'])>=4
            response=client.post('/api/v2/chat',json={'question':'Kiểm tra TCP trên thiết bị của sự cố, dùng đúng cổng đã khai báo. Phân tích bằng chứng và nêu dữ liệu còn thiếu.','incident_id':incident['id']})
            response.raise_for_status()
            events=[]
            for frame in response.text.split('\n\n'):
                lines=frame.splitlines();event=next((x[6:].strip() for x in lines if x.startswith('event:')),'')
                data=next((x[5:].strip() for x in lines if x.startswith('data:')),None)
                if data:events.append((event,json.loads(data)))
            report['ai']={'events':[e for e,_ in events],
                          'sources':sorted({d['source'] for e,d in events if e=='tool_result' and 'source' in d}),
                          'tools':[d.get('name') for e,d in events if e=='tool_result'],
                          'errors':[d.get('code') for e,d in events if e=='error'],
                          'done':next((d.get('status') for e,d in reversed(events) if e=='done'),None)}
            assert report['ai']['done']=='ok', 'Real AI pipeline failed: '+str(report['ai']['errors'])
            assert 'mcp.v1' in report['ai']['sources'] and 'monitoring.mcp' in report['ai']['sources']
            assert any(e=='usage' and d.get('simulated') is False for e,d in events)
            assert api('GET','/session')['username']=='admin'
            report['passed']=True
        finally:
            Path('logs').mkdir(exist_ok=True)
            Path('logs/product-e2e.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
            for device_id in reversed(created):
                api('DELETE',f'/devices/{device_id}')
    print(json.dumps(report,ensure_ascii=False))


if __name__=='__main__':
    main()
