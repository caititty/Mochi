"""Small tool registry shared by the harness and future MCP adapters."""

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from time import perf_counter
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, ValidationError

from app.gateway.messages import Action, StrictModel
from app.providers.base import ToolSpec


class NoArgs(StrictModel):
    pass


class Query(StrictModel):
    query: str = Field(min_length=1, max_length=1000)


class ToolResult(StrictModel):
    text: str
    simulated: bool = False
    action: Action | None = None


@dataclass
class Tool:
    parameters: type[BaseModel]
    function: Callable[[BaseModel], Awaitable[ToolResult]]
    description: str
    permission: str = "read"


class ToolRegistry:
    def __init__(self):
        self.tools: dict[str, Tool] = {}
        self.records = deque(maxlen=100)

    def register(self, name: str, tool: Tool):
        if name in self.tools:
            raise ValueError("Duplicate tool")
        self.tools[name] = tool

    def specs(self, permissions: set[str] | None = None) -> list[ToolSpec]:
        return [
            ToolSpec(
                name=name, description=t.description, parameters=t.parameters.model_json_schema()
            )
            for name, t in self.tools.items()
            if permissions is None or t.permission in permissions
        ]

    async def call(self, name: str, arguments: dict, permissions: set[str]) -> ToolResult:
        tool = self.tools.get(name)
        if tool is None or tool.permission not in permissions:
            raise ValueError("Tool unavailable or permission denied")
        try:
            params = tool.parameters.model_validate(arguments)
        except ValidationError:
            raise ValueError("Invalid tool arguments") from None
        start, status = perf_counter(), "failed"
        try:
            async with asyncio.timeout(2):
                result = await tool.function(params)
                status = "ok"
                return result
        finally:
            self.records.append(
                {
                    "name": name,
                    "status": status,
                    "elapsed_ms": round((perf_counter() - start) * 1000, 2),
                }
            )


def default_tools() -> ToolRegistry:
    tools = ToolRegistry()

    async def current_time(_):
        now = datetime.now(ZoneInfo("Asia/Shanghai"))
        return ToolResult(text=f"现在是北京时间 {now:%Y年%m月%d日 %H:%M}。")

    async def action(params):
        return ToolResult(
            text="已提交动作请求，执行结果以设备回执为准。", simulated=True, action=params
        )

    async def unavailable(_):
        return ToolResult(text="这项能力尚未接入；没有执行任何外部操作。")

    tools.register("current_time", Tool(NoArgs, current_time, "查询当前北京时间"))
    tools.register("pet_behavior", Tool(Action, action, "请求白名单高层动作", "behavior"))
    for name in ("weather", "web_search", "knowledge_query", "memory_query"):
        tools.register(name, Tool(Query, unavailable, "尚未接入，不可据此编造事实"))
    tools.register("set_reminder", Tool(Query, unavailable, "需用户确认及持久化调度器", "confirm"))
    return tools
