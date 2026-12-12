from typing import Any

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("Maintenance Copilot")


@mcp.tool()
def get_last_service(asset_code: str) -> dict[str, Any]:
    """Legacy lookup is unavailable until a scoped integration identity is configured."""
    raise RuntimeError("Anonymous maintenance lookup is disabled.")


if __name__ == "__main__":
    mcp.run(transport="stdio")
