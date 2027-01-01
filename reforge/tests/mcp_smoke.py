import asyncio, json, sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def run():
    params = StdioServerParameters(command=sys.executable, args=["mcp_server.py"])
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as client:
            await client.initialize()
            assert [t.name for t in (await client.list_tools()).tools] == ["audit_workflow"]
            event = {"task":"demo", "scope":"dev", "kind":"workflow_approval"}
            result = await client.call_tool("audit_workflow", arguments={"events":[event,event|{"minutes":3}]})
            assert not result.isError
            data = result.structuredContent or json.loads(result.content[0].text)
            assert data["duplicate_workflow_requests"] == 1
            assert data["avoidable_minutes_estimate"] == 3
            assert data["decision"] == "review-only"
            print("MCP stdio: PASS")
if __name__ == "__main__":
    asyncio.run(run())
