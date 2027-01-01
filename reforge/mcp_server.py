"""Optional read-only MCP adapter. Run with the official MCP Python SDK installed."""
from mcp.server.fastmcp import FastMCP
from audit import analyze

mcp = FastMCP("approval-debt")

@mcp.tool()
def audit_workflow(events: list[dict]) -> dict:
    """Summarize explicit, non-sensitive workflow event metadata. Never grants permissions."""
    return analyze(events)

if __name__ == "__main__":
    mcp.run(transport="stdio")
