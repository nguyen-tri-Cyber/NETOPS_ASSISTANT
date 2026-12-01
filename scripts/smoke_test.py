"""Run end-to-end checks against the locally running demo. No network probes."""
import json,sys,httpx,time
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.run_demo import start,stop

def events(response):
    result=[];event=None;data=[]
    for line in response.iter_lines():
        if line.startswith('event:'):event=line[6:].strip()
        elif line.startswith('data:'):data.append(line[5:].lstrip())
        elif not line:
            if event and data:result.append((event,json.loads('\n'.join(data))))
            event=None;data=[]
    return result

def main():
    p=start()
    try:
        with httpx.Client(timeout=15,trust_env=False) as c:
            for port in (3000,8000,8001,8002):
                for _ in range(60):
                    if any(proc.poll() is not None for proc in p):raise RuntimeError('service exited')
                    try:
                        r=c.get(f'http://127.0.0.1:{port}/health');r.raise_for_status();assert r.json()['contract_version']=='0.1';break
                    except httpx.HTTPError:time.sleep(.2)
                else:raise RuntimeError(f'not ready: {port}')
            assert 'NetOps Assistant' in c.get('http://127.0.0.1:3000/').text
            print('PASS health + frontend HTML')
            scenarios=[('LMS không truy cập được',{'ping_host','dns_lookup','check_port'}),('kiểm tra DNS',{'dns_lookup'}),('kiểm tra cổng 443',{'check_port'}),('đọc log mẫu',{'read_log'})]
            for q,expected in scenarios:
                with c.stream('POST','http://127.0.0.1:3000/api/v1/chat',json={'question':q}) as r:
                    r.raise_for_status();e=events(r)
                assert e[0][0]=='meta' and e[0][1]['simulated'] is True
                assert {d['name'] for t,d in e if t=='tool_result'}==expected
                assert all(d['simulated'] for t,d in e if t=='tool_result')
                assert '[MÔ PHỎNG]' in ''.join(d['text'] for t,d in e if t=='delta')
                assert e[-1]==('done',{'status':'ok'})
                print('PASS chat scenario:',q)
            for args in [{'host':'outside.invalid'},{'host':'lms.demo.local;invalid'}]:
                r=c.post('http://127.0.0.1:8002/mock/rpc',json={'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'ping_host','arguments':args}})
                assert r.json()['result']['isError'] is True
            print('PASS out-of-scope tool arguments rejected')
            assert c.post('http://127.0.0.1:8000/api/v1/chat',json={'question':''}).status_code==422
            print('PASS invalid chat input rejected')
            # Stop LLM: agent must report failure, not fabricate successful diagnostic.
            p[0].terminate();p[0].wait(timeout=5)
            with c.stream('POST','http://127.0.0.1:3000/api/v1/chat',json={'question':'DNS'}) as r:e=events(r)
            assert any(t=='error' for t,_ in e) and e[-1]==('done',{'status':'error'})
            print('PASS upstream failure reported')
        print('ALL SMOKE CHECKS PASSED (mock only)')
    finally:stop(p)
if __name__=='__main__':main()
