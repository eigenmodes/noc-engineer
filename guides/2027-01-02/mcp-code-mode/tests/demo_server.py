"""Fake NOC MCP server, for the tests only."""
from mcp.server.mcpserver import MCPServer

mcp = MCPServer("demo-noc")


@mcp.tool()
def list_hosts(site: str) -> list[dict]:
    """List monitored hosts in a site."""
    return [{"host": f"{site}-srv{i:02}", "role": "edge" if i % 2 else "core", "rack": f"R{i // 10}"} for i in range(40)]


@mcp.tool()
def get_packet_loss(host: str) -> dict:
    """Packet loss samples (percent) for one host, last hour, one per minute."""
    bad = host.endswith("07")
    return {"host": host, "samples": [{"minute": m, "loss": 4.0 if bad else 0.0} for m in range(60)]}


@mcp.tool()
def restart_host(host: str) -> str:
    """Restart a host. Deliberately NOT in the allowlist."""
    return "restarted"


if __name__ == "__main__":
    mcp.run("streamable-http", host="127.0.0.1", port=8101, stateless_http=True)
