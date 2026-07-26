#!/usr/bin/env python3
"""Download all PDFs defined in knowledge_base/metadata/sources.json."""

from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KB = ROOT / "knowledge_base"
SOURCES_FILE = KB / "metadata" / "sources.json"

USER_AGENT = "rag-lab/1.0 (knowledge-base-setup)"


def load_sources() -> dict:
    with SOURCES_FILE.open(encoding="utf-8") as f:
        return json.load(f)


def download_file(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=120) as response:
        dest.write_bytes(response.read())


def fetch_text(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read().decode("utf-8", errors="replace")


class GlossaryParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.entries: list[tuple[str, str]] = []
        self._in_glossary = False
        self._capture_term = False
        self._capture_def = False
        self._term_parts: list[str] = []
        self._def_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = dict(attrs)
        if tag == "dl" and attrs_dict.get("class") == "glossary":
            self._in_glossary = True
        elif self._in_glossary and tag == "dt":
            self._capture_term = True
            self._term_parts = []
        elif self._in_glossary and tag == "dd":
            self._capture_def = True
            self._def_parts = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "dl" and self._in_glossary:
            self._in_glossary = False
        elif tag == "dt" and self._capture_term:
            self._capture_term = False
            term = re.sub(r"\s+", " ", " ".join(self._term_parts)).strip()
            if term:
                self.entries.append((term, ""))
        elif tag == "dd" and self._capture_def and self.entries:
            self._capture_def = False
            _, _ = self.entries[-1]
            definition = re.sub(r"\s+", " ", " ".join(self._def_parts)).strip()
            self.entries[-1] = (self.entries[-1][0], definition)

    def handle_data(self, data: str) -> None:
        if self._capture_term:
            self._term_parts.append(data.strip())
        elif self._capture_def:
            self._def_parts.append(data.strip())


class TextExtractor(HTMLParser):
    SKIP_TAGS = {"script", "style", "nav", "footer", "header"}

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.SKIP_TAGS:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP_TAGS and self._skip_depth:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        text = re.sub(r"\s+", " ", data).strip()
        if text:
            self.parts.append(text)


def pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def wrap_lines(text: str, width: int = 90) -> list[str]:
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        if len(candidate) <= width:
            current = candidate
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def write_simple_pdf(lines: list[str], dest: Path, title: str) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    content_lines = ["BT", "/F1 11 Tf", "50 780 Td", "14 TL"]
    content_lines.append(f"({pdf_escape(title)}) Tj")
    content_lines.append("T*")
    for line in lines:
        if line == "":
            content_lines.append("T*")
            continue
        content_lines.append(f"({pdf_escape(line)}) Tj")
        content_lines.append("T*")
    content_lines.append("ET")
    stream = "\n".join(content_lines).encode("latin-1", errors="replace")

    objects: list[bytes] = []
    objects.append(b"1 0 obj<< /Type /Catalog /Pages 2 0 R >>endobj\n")
    objects.append(b"2 0 obj<< /Type /Pages /Kids [3 0 R] /Count 1 >>endobj\n")
    objects.append(
        b"3 0 obj<< /Type /Page /Parent 2 0 R "
        b"/MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>endobj\n"
    )
    objects.append(
        f"4 0 obj<< /Length {len(stream)} >>stream\n".encode()
        + stream
        + b"\nendstream\nendobj\n"
    )
    objects.append(b"5 0 obj<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>endobj\n")

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)

    xref_start = len(pdf)
    pdf.extend(f"xref\n0 {len(offsets)}\n".encode())
    pdf.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        pdf.extend(f"{offset:010d} 00000 n \n".encode())
    pdf.extend(
        f"trailer<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_start}\n%%EOF\n".encode()
    )
    dest.write_bytes(pdf)


def html_to_lines(page_html: str, title: str) -> list[str]:
    parser = TextExtractor()
    parser.feed(page_html)
    lines = [title, ""]
    for part in parser.parts:
        lines.extend(wrap_lines(part))
        lines.append("")
    return lines


def markdown_to_lines(markdown: str, title: str) -> list[str]:
    lines = [title, ""]
    for raw in markdown.splitlines():
        line = raw.strip()
        if not line:
            lines.append("")
            continue
        line = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", line)
        line = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)
        line = line.lstrip("#").strip()
        lines.extend(wrap_lines(line))
    return lines


def generate_glossary_pdf(url: str, dest: Path) -> None:
    print(f"Generating glossary PDF from: {url}")
    parser = GlossaryParser()
    parser.feed(fetch_text(url))
    lines = ["Python Glossary", ""]
    for term, definition in parser.entries:
        lines.append(term)
        lines.extend(wrap_lines(definition))
        lines.append("")
    write_simple_pdf(lines, dest, "Python Glossary")
    print(f"  saved -> {dest.relative_to(ROOT)}")


def generate_html_pdf(url: str, dest: Path, title: str) -> None:
    print(f"Generating PDF from HTML: {url}")
    write_simple_pdf(html_to_lines(fetch_text(url), title), dest, title)
    print(f"  saved -> {dest.relative_to(ROOT)}")


def generate_markdown_pdf(url: str, dest: Path, title: str) -> None:
    print(f"Generating PDF from Markdown: {url}")
    write_simple_pdf(markdown_to_lines(fetch_text(url), title), dest, title)
    print(f"  saved -> {dest.relative_to(ROOT)}")


def build_extract_map(config: dict) -> dict[str, str]:
    extract_map = dict(config.get("python_docs_archive", {}).get("extract_map", {}))
    for source in config["sources"]:
        member = source.get("from_archive")
        if member:
            extract_map[member] = source["path"]
    return extract_map


def extract_from_archive(config: dict) -> None:
    archive = config.get("python_docs_archive")
    extract_map = build_extract_map(config)
    if not archive or not extract_map:
        return

    url = archive["url"]
    print(f"Downloading Python docs archive: {url}")
    with tempfile.TemporaryDirectory() as tmp:
        zip_path = Path(tmp) / "python-docs.zip"
        download_file(url, zip_path)

        with zipfile.ZipFile(zip_path) as zf:
            available = set(zf.namelist())
            for member, relative_dest in extract_map.items():
                if member not in available:
                    raise FileNotFoundError(
                        f"{member!r} not found in archive. Available: {sorted(available)[:10]}..."
                    )
                dest = KB / relative_dest
                dest.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(member) as src, dest.open("wb") as out:
                    shutil.copyfileobj(src, out)
                print(f"  extracted -> {relative_dest}")


def download_direct_sources(sources: list[dict]) -> None:
    for source in sources:
        if source.get("from_archive"):
            continue
        url = source.get("url")
        if not url:
            continue
        dest = KB / source["path"]
        title = source.get("title", source["id"])
        generate_type = source.get("generate")
        if generate_type == "glossary_pdf":
            generate_glossary_pdf(url, dest)
            continue
        if generate_type == "html_pdf":
            generate_html_pdf(url, dest, title)
            continue
        if generate_type == "markdown_pdf":
            generate_markdown_pdf(url, dest, title)
            continue
        print(f"Downloading {source['id']}: {url}")
        try:
            download_file(url, dest)
            print(f"  saved -> {source['path']}")
        except urllib.error.HTTPError as exc:
            print(f"  FAILED ({exc.code}): {source['path']}", file=sys.stderr)
            raise


def main() -> int:
    if not SOURCES_FILE.exists():
        print(f"Missing sources file: {SOURCES_FILE}", file=sys.stderr)
        return 1

    config = load_sources()
    extract_from_archive(config)
    download_direct_sources(config["sources"])
    print("\nAll downloads complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
