import re

from app.library.models import ReminderAdd
from app.memory.engine import MemoryEngine
from app.rag.engine import KnowledgeEngine
from app.scheduler.parsing import parse_reminder
from app.scheduler.reminders import Reminders
from app.tools.mcp import MCPBridge
from app.tools.registry import Query, Tool, ToolResult, default_tools


class LibraryRuntime:
    def __init__(self, store, owner, providers, settings):
        self.memory = MemoryEngine(store, owner, settings.max_saved_turns)
        self.knowledge = KnowledgeEngine(store, owner, providers, settings.allow_external_documents)
        self.reminders = Reminders(store, owner)
        self.tools = default_tools()

        async def memory_query(params):
            hits = self.memory.search(params.query)
            text = "\n".join(f"用户确认的记忆 [{hit['id'][:8]}]：{hit['content']}" for hit in hits)
            return ToolResult(text=text or "没有找到已确认的相关记忆；候选内容不作为事实使用。")

        async def knowledge_query(params):
            answer = await self.knowledge.answer(params.query)
            return ToolResult(text=answer["text"])

        async def search(params):
            if not getattr(providers.searcher, "is_remote", False):
                return ToolResult(text="联网搜索与天气服务尚未配置，没有查询实时信息。")
            result = await providers.search(params.query)
            if result.simulated:
                return ToolResult(text="搜索返回模拟结果，不能作为实时信息使用。", simulated=True)
            return ToolResult(
                text="\n".join(
                    f"{hit.title}\n{hit.snippet}\n来源：{hit.url}" for hit in result.hits
                )
                or "未检索到结果。"
            )

        self.tools.tools["memory_query"] = Tool(
            Query, memory_query, "查询当前设备已确认的记忆，仅本机执行"
        )
        self.tools.tools["knowledge_query"] = Tool(
            Query, knowledge_query, "本机检索私人文档并给出可追溯原文"
        )
        self.tools.tools["web_search"] = Tool(
            Query, search, "查询显式配置的联网搜索服务，未配置则说明不可用"
        )
        self.tools.tools["weather"] = Tool(
            Query, search, "通过已配置搜索接口查询天气来源；不编造实时数据"
        )

        async def propose_reminder(params):
            self.reminders.propose(params.title, params.due_at.timestamp())
            return ToolResult(
                text=f"已创建待确认提醒：{params.title}，时间{params.due_at.isoformat()}。请在管理端确认后启用。"
            )

        self.tools.tools["set_reminder"] = Tool(
            ReminderAdd, propose_reminder, "提出待确认提醒；不会自动启用", "confirm"
        )
        self.mcp = MCPBridge(self.tools)

    async def routed_answer(self, intent, text):
        category = "all"
        stripped = text.strip()
        for prefix, cat in (
            ("学习知识库", "study"),
            ("学习文档", "study"),
            ("工作知识库", "work"),
            ("工作文档", "work"),
            ("生活知识库", "life"),
            ("生活资料库", "life"),
        ):
            if stripped.startswith(prefix):
                category = cat
                break
        query = (
            re.sub(
                r"^(?:学习知识库|学习文档|工作知识库|工作文档|生活知识库|生活资料库|知识库|文档|资料库|记忆|回忆|你还记得|以前我)[：:，,\s]*",
                "",
                stripped,
            ).strip()
            or text
        )
        query = query[:1000]
        if intent == "private_knowledge":
            return (await self.knowledge.answer(query, category=category))["text"]
        if intent == "memory":
            return (await self.tools.call("memory_query", {"query": query}, {"read"})).text
        if intent == "reminder":
            parsed = parse_reminder(text)
            if parsed:
                try:
                    return (
                        await self.tools.call(
                            "set_reminder", {"op": "reminder_add", **parsed}, {"confirm"}
                        )
                    ).text
                except ValueError:
                    return "提醒没有创建：请检查时间与提醒数量，再在管理端操作。"
            if self.memory.owner.startswith("body:"):
                return "请在本机管理端填写提醒时间并确认；当前消息没有创建提醒。"
            return "请在「记忆与知识」的提醒表单中填写具体时间，再点击确认；当前消息没有创建提醒。"
        return None

    async def request(self, data):
        op = data.op
        if op == "memory_list":
            return {"items": self.memory.list(data.status, data.offset), "offset": data.offset}
        if op == "memory_add":
            return {"id": self.memory.add(data.kind, data.key, data.content, data.importance)}
        if op == "memory_decide":
            self.memory.decide(str(data.id), data.revision, data.confirm)
        elif op == "memory_edit":
            self.memory.edit(str(data.id), data.revision, data.content)
        elif op == "memory_delete":
            self.memory.delete(str(data.id), data.revision)
        elif op == "memory_search":
            if data.since and data.until and data.since > data.until:
                raise ValueError("Start time must precede end time")
            return {
                "items": self.memory.search(
                    data.query,
                    data.since.timestamp() if data.since else None,
                    data.until.timestamp() if data.until else None,
                )
            }
        elif op == "history_list":
            return {"items": self.memory.history(data.offset), "offset": data.offset}
        elif op == "history_read":
            return {
                "items": self.memory.session_turns(str(data.id), data.offset),
                "offset": data.offset,
            }
        elif op == "history_delete":
            self.memory.delete_history(str(data.id))
        elif op == "document_list":
            return {
                "items": self.knowledge.list(data.offset, data.category),
                "offset": data.offset,
                "category": data.category,
                "allow_external": self.knowledge.allow_external,
            }
        elif op == "document_import":
            if not data.name.lower().endswith((".txt", ".md")):
                raise ValueError("Use binary file upload for PDF/DOCX")
            return await self.knowledge.ingest(
                data.name,
                data.text.encode(),
                data.allow_external,
                data.expected_version,
                data.category,
            )
        elif op == "document_delete":
            self.knowledge.delete(str(data.id), data.version)
        elif op == "document_permission":
            self.knowledge.permission(str(data.id), data.version, data.allow_external)
        elif op == "document_read":
            return self.knowledge.read(data.citation)
        elif op == "knowledge_query":
            return await self.knowledge.answer(
                data.query,
                data.external,
                data.rerank,
                data.category,
                data.answer_style,
                data.custom_prompt,
            )
        elif op == "reminder_list":
            return {"items": self.reminders.list()}
        elif op == "reminder_add":
            return {"id": self.reminders.propose(data.title, data.due_at.timestamp())}
        elif op.startswith("reminder_"):
            self.reminders.decide(str(data.id), op.removeprefix("reminder_"))
        elif op == "mcp_request":
            result = await self.mcp.dispatch(data.request)
            return result if result is not None else {"notification": True}
        return {"ok": True}
