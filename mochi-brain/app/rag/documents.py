"""Bounded text extraction with source locations; no filesystem paths from clients."""

import asyncio
import io
import json
import re
import sys
import zipfile
from pathlib import PurePosixPath

MAX_BYTES = 5 * 1024 * 1024
MAX_TEXT = 200_000


async def extract_isolated(name: str, raw: bytes, deadline_s=10) -> list[tuple[str, str]]:
    filename(name)
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError("Document size limit exceeded")
    # Each parser gets its own process: no concurrent PyMuPDF threads or unbounded worker lifetime.
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "app.rag.worker",
        name,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        output, _ = await asyncio.wait_for(process.communicate(raw), deadline_s)
    except BaseException:
        if process.returncode is None:
            process.kill()
        await process.wait()
        raise
    if process.returncode or len(output) > 2 * 1024 * 1024:
        raise ValueError("Document parser rejected the input")
    blocks = json.loads(output)
    if (
        not isinstance(blocks, list)
        or not blocks
        or any(
            not isinstance(item, list)
            or len(item) != 2
            or not all(isinstance(value, str) for value in item)
            for item in blocks
        )
    ):
        raise ValueError("Invalid document extraction result")
    if sum(len(text) for _, text in blocks) > MAX_TEXT:
        raise ValueError("Extracted text limit exceeded")
    return [(location, text) for location, text in blocks]


def filename(value: str) -> str:
    if (
        not value
        or len(value) > 128
        or value != PurePosixPath(value).name
        or "\\" in value
        or any(ord(c) < 32 for c in value)
    ):
        raise ValueError("Use a plain filename, at most 128 characters")
    if PurePosixPath(value).suffix.lower() not in {".pdf", ".docx", ".md", ".txt"}:
        raise ValueError("Supported formats: PDF, DOCX, Markdown and UTF-8 TXT")
    return value


def extract(name: str, raw: bytes) -> list[tuple[str, str]]:
    suffix = PurePosixPath(filename(name)).suffix.lower()
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError("Document must be between 1 byte and 5 MiB")
    blocks = []
    if suffix == ".pdf":
        import pymupdf

        try:
            with pymupdf.open(stream=raw, filetype="pdf") as document:
                if document.needs_pass or len(document) > 200:
                    raise ValueError("Encrypted PDF or more than 200 pages is unsupported")
                total = 0
                for page in document:
                    text = page.get_text(sort=True)
                    total += len(text)
                    if total > MAX_TEXT:
                        raise ValueError("Extracted document exceeds 200000 characters")
                    blocks.append((f"第 {page.number + 1} 页", text))
        except (RuntimeError, pymupdf.FileDataError) as exc:
            raise ValueError("PDF cannot be parsed") from exc
    elif suffix == ".docx":
        from docx import Document

        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                entries = archive.infolist()
                if (
                    len(entries) > 2000
                    or sum(info.file_size for info in entries) > 20 * 1024 * 1024
                ):
                    raise ValueError("DOCX expanded size limit exceeded")
                if any(info.flag_bits & 1 for info in entries):
                    raise ValueError("Encrypted DOCX is unsupported")
            document = Document(io.BytesIO(raw))
            for index, item in enumerate(document.iter_inner_content(), 1):
                if hasattr(item, "rows"):
                    text = "\n".join(
                        " | ".join(cell.text for cell in row.cells) for row in item.rows
                    )
                else:
                    text = item.text
                blocks.append((f"段落/表格 {index}", text))
        except (zipfile.BadZipFile, KeyError, OSError) as exc:
            raise ValueError("DOCX cannot be parsed") from exc
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValueError("TXT/Markdown must be UTF-8") from exc
        if "\0" in text:
            raise ValueError("Binary data is not a text document")
        heading, paragraph = "正文", 0
        for block in re.split(r"\n\s*\n", text):
            if block.strip():
                paragraph += 1
                if suffix == ".md":
                    headers = re.findall(r"^#{1,6}\s+(.+)$", block, re.M)
                    if headers:
                        heading = headers[-1][:100]
                blocks.append((f"{heading} · 段 {paragraph}", block))
    if sum(len(text) for _, text in blocks) > MAX_TEXT:
        raise ValueError("Extracted document exceeds 200000 characters")
    if not any(text.strip() for _, text in blocks):
        raise ValueError("No readable text; image-only scans need OCR before import")
    return [(location, text.strip()) for location, text in blocks if text.strip()]


def chunk(blocks: list[tuple[str, str]], size=800, overlap=100):
    result = []
    for location, text in blocks:
        start = 0
        while start < len(text):
            end = min(len(text), start + size)
            if end < len(text):
                boundary = max(
                    text.rfind("\n", start + size // 2, end),
                    text.rfind("。", start + size // 2, end),
                )
                if boundary >= start + size // 2:
                    end = boundary + 1
            result.append((f"{location} · 字符 {start + 1}–{end}", text[start:end]))
            if end == len(text):
                break
            start = end - overlap
    if len(result) > 500:
        raise ValueError("Document has too many fragments (maximum 500)")
    return result
