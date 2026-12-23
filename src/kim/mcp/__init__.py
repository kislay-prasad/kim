"""MCP (Model Context Protocol) layer for KIM."""

from kim.mcp.client import MCPClient
from kim.mcp.protocol import MCPError, MCPNotification, MCPRequest, MCPResponse
from kim.mcp.server import MCPServer
from kim.mcp.transport import (
    InProcessTransport,
    MCPTransport,
    SSETransport,
    StdioTransport,
    StreamableHTTPTransport,
)

__all__ = [
    "MCPClient",
    "MCPError",
    "MCPNotification",
    "MCPRequest",
    "MCPResponse",
    "MCPServer",
    "MCPTransport",
    "InProcessTransport",
    "SSETransport",
    "StdioTransport",
    "StreamableHTTPTransport",
]
