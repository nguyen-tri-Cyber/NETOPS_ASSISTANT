"""MCP proposal capabilities. Deliberately has no approval or execution tool."""
import os
from pathlib import Path
import httpx
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations, CallToolResult
from pydantic import Field
from typing import Annotated

from services.monitoring.agent_contracts import ActionRequest


def install_agent_tools(server, transport=None):
    from services.monitoring.admin_mcp import result, READ_ONLY

    async def controller(method,path,payload=None):
        try:
            authorization=Path(os.environ['CHATGPT_MCP_TOKEN_FILE']).read_text(encoding='utf-8').strip()
            base=os.getenv('AGENT_CONTROL_URL','http://monitor-api:8010').rstrip('/')
            async with httpx.AsyncClient(timeout=15,trust_env=False,transport=transport) as client:
                response=await client.request(method,base+'/api/v2/agent'+path,
                    headers={'Authorization':authorization},json=payload)
            if response.status_code>=400:
                raise ToolError(f'Approval controller rejected the request (HTTP {response.status_code}). No operation was executed.')
            return result({'source':'monitoring.approval_controller',**response.json()})
        except (OSError,KeyError,httpx.HTTPError):
            raise ToolError('Approval controller unavailable. No operation was executed.') from None

    @server.tool(annotations=READ_ONLY)
    async def get_action_catalog() -> CallToolResult:
        """Discover supported administrative actions and exact parameter schemas.
        Every action needs a separate human approval on the NetOps portal. No arbitrary shell/SSH.
        """
        return await controller('GET','/action-catalog')

    @server.tool(annotations=ToolAnnotations(read_only_hint=False,destructive_hint=False,
                                           idempotent_hint=False,open_world_hint=False))
    async def propose_action(proposal: ActionRequest) -> CallToolResult:
        """Create an expiring proposal ONLY. Does not execute the proposed action.
        Read current configuration first, use exact target ID and validated parameters.
        Tell the user to review in NetOps portal Settings -> AI approvals and authenticate there.
        Never request an admin password in chat. Chat consent alone cannot approve a proposal.
        """
        data=await controller('POST','/proposals',proposal.model_dump(mode='json'))
        return data

    @server.tool(annotations=READ_ONLY)
    async def get_action_status(proposal_id: Annotated[str,Field(pattern=r'^[0-9a-f-]{36}$')]) -> CallToolResult:
        """Read proposal status/result after the administrator reviews it on the portal.
        Pending/executing is not success. Never retry an executing proposal automatically.
        """
        return await controller('GET','/proposal-status/'+proposal_id)
