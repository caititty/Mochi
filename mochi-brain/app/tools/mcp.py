"""Device-scoped MCP tool adapter. Transport is the Mochi bridge, not a public server."""

from app.providers.policy import ProviderError
from app.tools.registry import ToolRegistry


class MCPBridge:
    def __init__(self, tools: ToolRegistry):
        self.tools, self.initialized = tools, False

    async def dispatch(self, request: dict):
        identity = request.get("id")
        if (
            request.get("jsonrpc") == "2.0"
            and request.get("method") == "notifications/initialized"
            and "id" not in request
        ):
            return None
        if (
            request.get("jsonrpc") != "2.0"
            or isinstance(identity, bool)
            or not isinstance(identity, (str, int))
        ):
            return {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32600, "message": "Invalid request"},
            }
        method, params = request.get("method"), request.get("params", {})
        try:
            if method == "initialize":
                if not isinstance(params, dict) or params.get("protocolVersion") != "2025-03-26":
                    raise ValueError("Unsupported protocol version")
                self.initialized = True
                result = {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "mochi-local-tools", "version": "0.5.0"},
                }
            elif not self.initialized:
                raise ValueError("Initialize the bridge first")
            elif method == "tools/list":
                result = {
                    "tools": [
                        {"name": s.name, "description": s.description, "inputSchema": s.parameters}
                        for s in self.tools.specs()
                        if self.tools.tools[s.name].permission == "read"
                    ]
                }
            elif method == "tools/call":
                if (
                    not isinstance(params, dict)
                    or not isinstance(params.get("name"), str)
                    or not isinstance(params.get("arguments", {}), dict)
                ):
                    raise ValueError("Invalid tool call")
                response = await self.tools.call(
                    params["name"], params.get("arguments", {}), {"read"}
                )
                result = {"content": [{"type": "text", "text": response.text}], "isError": False}
            elif method == "ping":
                result = {}
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": identity,
                    "error": {"code": -32601, "message": "Method not found"},
                }
            return {"jsonrpc": "2.0", "id": identity, "result": result}
        except (TimeoutError, ProviderError):
            return {
                "jsonrpc": "2.0",
                "id": identity,
                "result": {
                    "isError": True,
                    "content": [{"type": "text", "text": "Tool temporarily unavailable"}],
                },
            }
        except ValueError:
            return {
                "jsonrpc": "2.0",
                "id": identity,
                "error": {"code": -32602, "message": "Invalid parameters or permission denied"},
            }
