import io
import json
import zipfile

import pytest

from app.config import ProviderSettings
from app.providers.base import Embeddings, Ranking, TextChunk
from app.providers.registry import create_mock_providers
from app.rag.documents import chunk, extract, extract_isolated
from app.rag.engine import KnowledgeEngine
from app.rag.index import checked_matrix, local_vector, rrf, vector_search
from app.storage.library import LibraryStore


@pytest.fixture
def knowledge():
    store = LibraryStore()
    yield KnowledgeEngine(store, "owner", create_mock_providers(ProviderSettings()))
    store.close()


def pdf_bytes(text="Mochi uses local memory."):
    import pymupdf

    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((72, 72), text)
        return doc.tobytes()


def docx_bytes():
    from docx import Document

    document = Document()
    document.add_heading("Mochi 文档", 1)
    document.add_paragraph("默认记忆保存在本机。")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "电量"
    table.cell(0, 1).text = "80%"
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


@pytest.mark.parametrize("format", [".pdf", ".docx", ".md", ".txt"])
def test_four_import_formats_have_source_locations(format):
    raw = {
        ".pdf": pdf_bytes(),
        ".docx": docx_bytes(),
        ".md": "# 麻薯\n\n本机保存记忆。".encode(),
        ".txt": "本机保存记忆。".encode(),
    }[format]
    result = extract("test" + format, raw)
    assert result and all(location and text for location, text in result)
    assert (
        "Mochi" in "".join(text for _, text in result)
        if format == ".pdf"
        else "记忆" in "".join(text for _, text in result)
    )


@pytest.mark.parametrize(
    "name,raw",
    [
        ("../secret.txt", b"x"),
        ("a\\b.txt", b"x"),
        ("a.exe", b"x"),
        ("a.txt", b"\xff"),
        ("a.txt", b"\0"),
        ("a.txt", b""),
        ("a.txt", b"x" * (5 * 1024 * 1024 + 1)),
        ("a.pdf", b"not pdf"),
        ("a.docx", b"bad zip"),
        ("a.md", b"a" * 200001),
    ],
)
def test_invalid_or_oversized_documents_are_rejected(name, raw):
    with pytest.raises(ValueError):
        extract(name, raw)


def test_scanned_pdf_and_docx_expansion_are_rejected():
    import pymupdf

    with pymupdf.open() as doc:
        doc.new_page()
        raw = doc.tobytes()
    with pytest.raises(ValueError, match="OCR"):
        extract("scan.pdf", raw)
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("expanded.xml", b"a" * (20 * 1024 * 1024 + 1))
    with pytest.raises(ValueError, match="expanded"):
        extract("bomb.docx", output.getvalue())


def test_chunk_offsets_overlap_and_exact_faiss_rrf():
    text = "abcd" * 500
    parts = chunk([("段落1", text)])
    assert all(len(value) <= 800 for _, value in parts)
    assert parts[0][1][-100:] == parts[1][1][:100]
    assert "字符 1–800" in parts[0][0]
    rows = [
        {"id": "tea", "vector": json.dumps(local_vector("green tea"))},
        {"id": "space", "vector": json.dumps(local_vector("orbit galaxy"))},
    ]
    assert vector_search(rows, local_vector("green tea"))[0][0]["id"] == "tea"
    assert rrf(["a", "b"], ["b", "c"])[0][0] == "b"
    with pytest.raises(ValueError):
        checked_matrix([[float("nan")]])
    with pytest.raises(ValueError):
        vector_search(rows, [1, 0])


async def test_hybrid_citations_update_delete_and_owner_isolation(knowledge):
    created = await knowledge.ingest(
        "说明.md", "# Mochi\n\n麻薯的薄荷绿蝴蝶结使用柔软布料。".encode()
    )
    answer = await knowledge.answer("薄荷绿蝴蝶结", rerank=True)
    assert answer["sources"] and "[1]" in answer["text"] and answer["mode"] == "local-extract"
    citation = answer["sources"][0]["id"]
    assert knowledge.read(citation)["version"] == 1
    assert not (await knowledge.answer("galaxy orbital telescope"))["sources"]
    with pytest.raises(ValueError, match="version"):
        await knowledge.ingest("说明.md", "新内容".encode())
    other = KnowledgeEngine(knowledge.store, "other", knowledge.providers)
    assert not (await other.answer("蝴蝶结"))["sources"]
    with pytest.raises(ValueError):
        other.read(citation)
    with pytest.raises(ValueError):
        other.delete(created["id"], 1)
    updated = await knowledge.ingest(
        "说明.md", "麻薯的蝴蝶结改为紫色。".encode(), expected_version=1
    )
    assert updated["version"] == 2 and updated["id"] == created["id"]
    with pytest.raises(ValueError):
        knowledge.read(citation)
    assert not knowledge.store.rows("SELECT * FROM chunks WHERE version=1")
    assert not knowledge.store.rows("SELECT * FROM chunks_fts WHERE chunk_id=?", (citation,))
    with pytest.raises(ValueError):
        knowledge.delete(created["id"], 1)
    knowledge.delete(created["id"], 2)
    assert not knowledge.list() and not knowledge.store.rows("SELECT * FROM chunks_fts")
    assert not (await knowledge.answer("蝴蝶结"))["sources"]


async def test_failed_replacement_leaves_old_version_available(knowledge):
    created = await knowledge.ingest("notes.txt", b"Mochi old verified text")
    with pytest.raises(ValueError):
        await knowledge.ingest("notes.txt", b"\xff", expected_version=1)
    assert knowledge.list()[0]["version"] == 1
    assert (await knowledge.answer("verified"))["sources"][0]["document_id"] == created["id"]


class RemoteSpy:
    is_remote = True

    def __init__(self):
        self.calls = []

    async def embed(self, texts):
        self.calls.append(("embedding", texts))
        return Embeddings(
            vectors=[local_vector(text) for text in texts],
            model_id="remote-fixture",
            simulated=False,
        )

    async def rerank(self, query, documents):
        self.calls.append(("rerank", documents))
        return Ranking(
            items=[{"index": i, "score": 1 - i * 0.1} for i in range(len(documents))],
            simulated=False,
        )

    async def stream(self, request):
        self.calls.append(("llm", [m.content for m in request.messages]))
        yield TextChunk(text="仅依据允许的资料 [1]。", simulated=False, final=True)


async def test_default_documents_zero_external_calls_including_rerank_and_chat(knowledge):
    spy = RemoteSpy()
    knowledge.providers.embedding = knowledge.providers.reranker = knowledge.providers.llm = spy
    await knowledge.ingest("private.txt", b"Mochi PRIVATE-SECRET local data", allow_external=True)
    assert not spy.calls
    local = await knowledge.answer("Mochi", rerank=True)
    assert local["sources"] and not spy.calls
    with pytest.raises(PermissionError):
        await knowledge.answer("Mochi", external=True, rerank=True)
    assert not spy.calls


async def test_external_stages_receive_only_explicitly_allowed_documents(knowledge):
    spy = RemoteSpy()
    knowledge.allow_external = True
    knowledge.providers.embedding = knowledge.providers.reranker = knowledge.providers.llm = spy
    await knowledge.ingest("private.txt", b"Mochi PRIVATE-SECRET data")
    await knowledge.ingest("public.txt", b"Mochi PUBLIC-ALLOWED data", allow_external=True)
    result = await knowledge.answer("Mochi", external=True, rerank=True)
    assert result["mode"] == "api-grounded" and result["sources"]
    assert {hit["name"] for hit in result["sources"]} == {"public.txt"}
    serialized = json.dumps(spy.calls)
    assert "PRIVATE-SECRET" not in serialized and "PUBLIC-ALLOWED" in serialized
    assert {kind for kind, _ in spy.calls} == {"embedding", "rerank", "llm"}


async def test_permission_revoked_during_query_embedding_prevents_next_external_stage(knowledge):
    spy = RemoteSpy()
    knowledge.allow_external = True
    knowledge.providers.embedding = knowledge.providers.reranker = knowledge.providers.llm = spy
    document = await knowledge.ingest("public.txt", b"Mochi ALLOWED data", allow_external=True)
    original = spy.embed

    async def revoke(texts):
        response = await original(texts)
        knowledge.permission(document["id"], 1, False)
        return response

    spy.embed = revoke
    with pytest.raises(ValueError, match="changed"):
        await knowledge.answer("Mochi", external=True, rerank=True)
    assert not any(kind in {"rerank", "llm"} for kind, _ in spy.calls)


async def test_budget_model_mismatch_and_reopen(tmp_path):
    path = tmp_path / "library.sqlite3"
    store = LibraryStore(path)
    providers = create_mock_providers(ProviderSettings())
    knowledge = KnowledgeEngine(store, "a", providers)
    await knowledge.ingest("note.txt", ("Mochi text " * 300).encode())
    assert not await knowledge.retrieve("Mochi", budget=5)
    store.close()

    store = LibraryStore(path)
    assert (await KnowledgeEngine(store, "a", providers).answer("Mochi"))["sources"]
    store.close()


async def test_isolated_parser_rejects_binary_and_enforces_deadline():
    with pytest.raises(ValueError):
        await extract_isolated("broken.pdf", b"not a PDF")
    with pytest.raises(TimeoutError):
        await extract_isolated("note.txt", b"bounded fixture", deadline_s=0.00001)


async def test_external_answer_budget_closes_provider_stream(knowledge):
    spy = RemoteSpy()
    knowledge.allow_external = True
    knowledge.providers.llm = spy
    await knowledge.ingest("allowed.txt", b"Mochi public source", allow_external=True)
    closed = []

    async def oversized(request):
        try:
            yield TextChunk(text="x" * 2100, simulated=False)
        finally:
            closed.append(True)

    spy.stream = oversized
    with pytest.raises(ValueError, match="budget"):
        await knowledge.answer("Mochi", external=True)
    assert closed == [True]


async def test_rag_categories_answer_styles_custom_prompt_and_migration(tmp_path):
    import sqlite3

    # Verify legacy library.sqlite3 without documents.category migrates transparently.
    legacy = tmp_path / "legacy.sqlite3"
    raw_db = sqlite3.connect(legacy)
    raw_db.executescript("""
        CREATE TABLE library_meta(version INTEGER NOT NULL);
        INSERT INTO library_meta VALUES (1);
        CREATE TABLE documents(
          id TEXT PRIMARY KEY, owner TEXT NOT NULL, name TEXT NOT NULL, digest TEXT NOT NULL,
          version INTEGER NOT NULL, allow_external INTEGER NOT NULL, created REAL NOT NULL,
          raw BLOB NOT NULL, model_id TEXT NOT NULL DEFAULT 'local-hash-64-v1');
    """)
    raw_db.commit()
    raw_db.close()
    migrated = LibraryStore(legacy)
    cols = {r["name"] for r in migrated.db.execute("PRAGMA table_info(documents)")}
    assert "category" in cols
    migrated.close()

    store = LibraryStore()
    try:
        spy = RemoteSpy()
        providers = create_mock_providers(ProviderSettings())
        providers.llm = spy
        engine = KnowledgeEngine(store, "owner", providers, allow_external=True)
        await engine.ingest(
            "math.md", "微积分重点是导数与积分。".encode(), allow_external=True, category="study"
        )
        await engine.ingest(
            "okr.md", "季度重点是发布交付与质量。".encode(), allow_external=True, category="work"
        )
        assert [d["name"] for d in engine.list(category="study")] == ["math.md"]
        assert [d["name"] for d in engine.list(category="work")] == ["okr.md"]
        assert len(engine.list(category="all")) == 2

        study_only = await engine.answer("重点", category="study", answer_style="extract")
        assert study_only["mode"] == "local-extract"
        assert [s["name"] for s in study_only["sources"]] == ["math.md"]

        # extract style stays local even when external=True.
        forced_local = await engine.answer(
            "重点", external=True, category="study", answer_style="extract"
        )
        assert forced_local["mode"] == "local-extract" and not spy.calls

        captured_prompts = []

        async def capture_stream(request):
            captured_prompts.append(request.messages[0].content)
            yield TextChunk(text="这是带引用的讲解 [1]。", simulated=False, final=True)

        spy.stream = capture_stream
        explained = await engine.answer(
            "导数",
            external=True,
            category="study",
            answer_style="explain",
            custom_prompt="用两条要点总结",
        )
        assert explained["mode"] == "api-grounded" and explained["style"] == "explain"
        assert "口语" in captured_prompts[-1] and "用两条要点总结" in captured_prompts[-1]

        quizzed = await engine.answer("交付", external=True, category="work", answer_style="quiz")
        assert quizzed["mode"] == "api-grounded" and quizzed["style"] == "quiz"
        assert "复习题" in captured_prompts[-1]
        assert [s["name"] for s in quizzed["sources"]] == ["okr.md"]

        with pytest.raises(ValueError, match="category"):
            await engine.ingest("bad.txt", b"hello", category="invalid")
        with pytest.raises(ValueError, match="style"):
            await engine.answer("导数", answer_style="invalid")
    finally:
        store.close()


async def test_chat_category_prefix_routes_to_matching_rag_collection():
    from app.agent.harness import Intent, route
    from app.config import LibrarySettings
    from app.library.runtime import LibraryRuntime

    assert route("学习知识库：导数") == Intent.PRIVATE_KNOWLEDGE
    assert route("工作文档：排期") == Intent.PRIVATE_KNOWLEDGE
    store = LibraryStore()
    try:
        rt = LibraryRuntime(
            store, "owner", create_mock_providers(ProviderSettings()), LibrarySettings()
        )
        await rt.knowledge.ingest("study.txt", "学习目标：复习导数。".encode(), category="study")
        await rt.knowledge.ingest("work.txt", "工作目标：整理排期。".encode(), category="work")
        study_reply = await rt.routed_answer("private_knowledge", "学习知识库：目标")
        assert "study.txt" in study_reply and "work.txt" not in study_reply
        work_reply = await rt.routed_answer("private_knowledge", "工作文档：目标")
        assert "work.txt" in work_reply and "study.txt" not in work_reply
    finally:
        store.close()
