"""Run the MCP server over stdio:  uv run python -m app.mcp_server

stdio is a local process started by the person who already has the .env file, so no token.
"""

from app.db.session import engine
from app.mcp_server.server import mcp

engine.echo = False  # SQL logs on stdout would corrupt the stdio protocol
mcp.run("stdio")
