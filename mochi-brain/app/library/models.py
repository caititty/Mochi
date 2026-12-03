from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class Page(Model):
    offset: int = Field(default=0, ge=0, le=10000)


class MemoryList(Page):
    op: Literal["memory_list"]
    status: Literal["all", "candidate", "conflict", "confirmed", "rejected", "superseded"] = "all"


class MemoryAdd(Model):
    op: Literal["memory_add"]
    kind: Literal["semantic", "event"] = "semantic"
    key: str = Field(min_length=1, max_length=80)
    content: str = Field(min_length=1, max_length=500)
    importance: float = Field(default=0.6, ge=0, le=1)


class MemoryDecision(Model):
    op: Literal["memory_decide"]
    id: UUID
    revision: int = Field(ge=1)
    confirm: bool


class MemoryEdit(Model):
    op: Literal["memory_edit"]
    id: UUID
    revision: int = Field(ge=1)
    content: str = Field(min_length=1, max_length=500)


class MemoryDelete(Model):
    op: Literal["memory_delete"]
    id: UUID
    revision: int = Field(ge=1)


class MemorySearch(Model):
    op: Literal["memory_search"]
    query: str = Field(min_length=1, max_length=1000)
    since: AwareDatetime | None = None
    until: AwareDatetime | None = None


class HistoryList(Page):
    op: Literal["history_list"]


class HistoryRead(Page):
    op: Literal["history_read"]
    id: UUID


class HistoryDelete(Model):
    op: Literal["history_delete"]
    id: UUID


DocumentCategory = Literal["general", "study", "work", "life"]
DocumentCategoryFilter = Literal["all", "general", "study", "work", "life"]
AnswerStyle = Literal["extract", "strict_cite", "explain", "quiz"]


class DocumentList(Page):
    op: Literal["document_list"]
    category: DocumentCategoryFilter = "all"


class DocumentImport(Model):
    op: Literal["document_import"]
    name: str = Field(min_length=1, max_length=128)
    text: str = Field(min_length=1, max_length=12000)
    allow_external: bool = False
    expected_version: int | None = Field(default=None, ge=1)
    category: DocumentCategory = "general"


class DocumentDelete(Model):
    op: Literal["document_delete"]
    id: UUID
    version: int = Field(ge=1)


class DocumentPermission(Model):
    op: Literal["document_permission"]
    id: UUID
    version: int = Field(ge=1)
    allow_external: bool


class DocumentRead(Model):
    op: Literal["document_read"]
    citation: str = Field(min_length=1, max_length=100)


class KnowledgeQuery(Model):
    op: Literal["knowledge_query"]
    query: str = Field(min_length=1, max_length=1000)
    external: bool = False
    rerank: bool = False
    category: DocumentCategoryFilter = "all"
    answer_style: AnswerStyle | None = None
    custom_prompt: str = Field(default="", max_length=300)


class ReminderList(Model):
    op: Literal["reminder_list"]


class ReminderAdd(Model):
    op: Literal["reminder_add"]
    title: str = Field(min_length=1, max_length=200)
    due_at: AwareDatetime


class ReminderDecision(Model):
    op: Literal["reminder_confirm", "reminder_cancel", "reminder_ack"]
    id: UUID


class MCPRequest(Model):
    op: Literal["mcp_request"]
    request: dict


LibraryRequest = Annotated[
    MemoryList
    | MemoryAdd
    | MemoryDecision
    | MemoryEdit
    | MemoryDelete
    | MemorySearch
    | HistoryList
    | HistoryRead
    | HistoryDelete
    | DocumentList
    | DocumentImport
    | DocumentDelete
    | DocumentPermission
    | DocumentRead
    | KnowledgeQuery
    | ReminderList
    | ReminderAdd
    | ReminderDecision
    | MCPRequest,
    Field(discriminator="op"),
]


class LibraryResult(Model):
    request_id: UUID
    op: str = Field(max_length=50)
    data: dict


class ReminderNotice(Model):
    id: UUID
    title: str = Field(max_length=200)
    due_at: AwareDatetime
