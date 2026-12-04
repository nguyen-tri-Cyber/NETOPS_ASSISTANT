import asyncio
import json
import httpx

from services.monitoring.agent_tools import install_agent_tools
from mcp.server.mcpserver import MCPServer


def test_mcp_can_propose_but_has_no_approval_or_execution_capability(tmp_path,monkeypatch):
    key=tmp_path/'admin.key'; key.write_text('Bearer '+'x'*48)
    monkeypatch.setenv('CHATGPT_MCP_TOKEN_FILE',str(key))
    requests=[]
    def handler(request):
        assert request.headers['Authorization']=='Bearer '+'x'*48
        requests.append((request.method,request.url.path,json.loads(request.content) if request.content else None))
        return httpx.Response(201,json={'id':'12345678-1234-1234-1234-123456789abc','status':'pending'})
    server=MCPServer('test-proposals')
    install_agent_tools(server,transport=httpx.MockTransport(handler))
    async def run():
        names={tool.name for tool in await server.list_tools()}
        assert names=={'get_action_catalog','propose_action','get_action_status'}
        result=await server.call_tool('propose_action',{'proposal':{
            'action':'device.delete','target_id':7,'parameters':{},'reason':'Requested by administrator'}})
        assert result.structured_content['status']=='pending'
        await server.call_tool('get_action_status',{'proposal_id':'12345678-1234-1234-1234-123456789abc'})
    asyncio.run(run())
    assert requests[0][:2]==('POST','/api/v2/agent/proposals')
    assert requests[1][0]=='GET'
    assert 'password' not in str(requests)
