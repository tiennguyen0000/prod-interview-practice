#!/usr/bin/env python3
"""Normalize details.json into a knowledge bundle ready for S3 upload.

Outputs:
- manifest.json
- documents.jsonl
- chunks.jsonl
- docs/*.md

Example:
    python scripts/normalize_details_to_knowledge.py \
      --input details.json \
      --output-dir knowledge/local
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable


DEFAULT_CHUNK_LABEL_COUNT = 24
DEFAULT_MAX_LABEL_LENGTH = 240
ACRONYM_MAP = {
    "ai": "AI",
    "api": "API",
    "aws": "AWS",
    "cli": "CLI",
    "cpu": "CPU",
    "css": "CSS",
    "db": "DB",
    "dns": "DNS",
    "etl": "ETL",
    "git": "Git",
    "gpu": "GPU",
    "html": "HTML",
    "http": "HTTP",
    "https": "HTTPS",
    "id": "ID",
    "iot": "IoT",
    "jdbc": "JDBC",
    "json": "JSON",
    "jwt": "JWT",
    "kpi": "KPI",
    "llm": "LLM",
    "ml": "ML",
    "nlp": "NLP",
    "nosql": "NoSQL",
    "oop": "OOP",
    "orm": "ORM",
    "pdf": "PDF",
    "php": "PHP",
    "rag": "RAG",
    "rest": "REST",
    "rpc": "RPC",
    "sdk": "SDK",
    "seo": "SEO",
    "sql": "SQL",
    "tls": "TLS",
    "ui": "UI",
    "url": "URL",
    "ux": "UX",
    "xml": "XML",
}


@dataclass
class DocumentRecord:
    doc_id: str
    source_id: str
    slug: str
    title: str
    label_count: int
    labels: list[str]
    text: str
    metadata: dict


@dataclass
class ChunkRecord:
    chunk_id: str
    doc_id: str
    source_id: str
    chunk_index: int
    label_start: int
    label_end: int
    label_count: int
    labels: list[str]
    text: str
    metadata: dict


def slugify(value: str) -> str:
    lowered = value.strip().lower()
    lowered = re.sub(r"[^a-z0-9]+", "-", lowered)
    lowered = re.sub(r"-+", "-", lowered).strip("-")
    return lowered or "unknown"


def titleize(value: str) -> str:
    parts = re.split(r"[-_/]+", value.strip())
    normalized_parts: list[str] = []
    for part in parts:
        token = part.strip()
        if not token:
            continue
        normalized_parts.append(ACRONYM_MAP.get(token.lower(), token.title()))
    pretty = " ".join(normalized_parts)
    return pretty or value.strip()


def normalize_label(label: str, max_length: int) -> str:
    cleaned = re.sub(r"\s+", " ", str(label)).strip()
    if len(cleaned) > max_length:
        cleaned = cleaned[: max_length - 3].rstrip() + "..."
    return cleaned


def dedupe_preserve_order(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if not value or value in seen:
            continue
        seen.add(value)
        result.append(value)
    return result


def render_document_text(title: str, source_id: str, labels: list[str]) -> str:
    bullets = "\n".join(f"- {label}" for label in labels)
    return (
        f"# {title}\n\n"
        f"Source ID: {source_id}\n"
        f"Knowledge Type: roadmap-detail\n"
        f"Label Count: {len(labels)}\n\n"
        "Labels:\n"
        f"{bullets}\n"
    )


def render_chunk_text(title: str, source_id: str, chunk_index: int, labels: list[str]) -> str:
    bullets = "\n".join(f"- {label}" for label in labels)
    return (
        f"Title: {title}\n"
        f"Source ID: {source_id}\n"
        f"Chunk Index: {chunk_index}\n"
        "Chunk Labels:\n"
        f"{bullets}"
    )


def build_document(entry: dict, max_label_length: int) -> DocumentRecord:
    source_id = str(entry.get("id", "")).strip()
    slug = slugify(source_id)
    title = titleize(source_id)
    labels = dedupe_preserve_order(
        normalize_label(label, max_label_length) for label in entry.get("labels", [])
    )
    text = render_document_text(title, source_id, labels)
    return DocumentRecord(
        doc_id=f"doc:{slug}",
        source_id=source_id,
        slug=slug,
        title=title,
        label_count=len(labels),
        labels=labels,
        text=text,
        metadata={
            "source": "details.json",
            "source_id": source_id,
            "slug": slug,
            "title": title,
            "knowledge_type": "roadmap_detail",
            "label_count": len(labels),
        },
    )


def build_chunks(document: DocumentRecord, chunk_label_count: int) -> list[ChunkRecord]:
    chunks: list[ChunkRecord] = []
    for chunk_index, start in enumerate(range(0, len(document.labels), chunk_label_count)):
        labels = document.labels[start : start + chunk_label_count]
        end = start + len(labels) - 1
        chunks.append(
            ChunkRecord(
                chunk_id=f"{document.doc_id}:chunk:{chunk_index}",
                doc_id=document.doc_id,
                source_id=document.source_id,
                chunk_index=chunk_index,
                label_start=start,
                label_end=end,
                label_count=len(labels),
                labels=labels,
                text=render_chunk_text(
                    document.title,
                    document.source_id,
                    chunk_index,
                    labels,
                ),
                metadata={
                    **document.metadata,
                    "chunk_index": chunk_index,
                    "label_start": start,
                    "label_end": end,
                    "chunk_label_count": len(labels),
                },
            )
        )
    return chunks


def write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def write_jsonl(path: Path, rows: Iterable[dict]) -> None:
    with path.open("w", encoding="utf-8") as file_obj:
        for row in rows:
            file_obj.write(json.dumps(row, ensure_ascii=False) + "\n")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Normalize details.json into S3-friendly knowledge artifacts."
    )
    parser.add_argument(
        "--input",
        default="details.json",
        help="Path to the source details.json file.",
    )
    parser.add_argument(
        "--output-dir",
        default="knowledge/local",
        help="Directory where normalized artifacts will be written.",
    )
    parser.add_argument(
        "--chunk-label-count",
        type=int,
        default=DEFAULT_CHUNK_LABEL_COUNT,
        help="How many labels to place in each chunk record.",
    )
    parser.add_argument(
        "--max-label-length",
        type=int,
        default=DEFAULT_MAX_LABEL_LENGTH,
        help="Maximum length of each normalized label.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    input_path = Path(args.input)
    output_dir = Path(args.output_dir)

    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    raw_data = json.loads(input_path.read_text(encoding="utf-8"))
    if not isinstance(raw_data, list):
        raise ValueError("details.json must contain a list of objects.")

    docs_dir = output_dir / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)

    documents: list[DocumentRecord] = []
    chunks: list[ChunkRecord] = []

    for entry in raw_data:
        if not isinstance(entry, dict) or not entry.get("id"):
            continue
        document = build_document(entry, max_label_length=args.max_label_length)
        documents.append(document)
        chunks.extend(build_chunks(document, chunk_label_count=args.chunk_label_count))
        (docs_dir / f"{document.slug}.md").write_text(document.text, encoding="utf-8")

    manifest = {
        "source_file": str(input_path),
        "knowledge_type": "roadmap_detail_bundle",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "document_count": len(documents),
        "chunk_count": len(chunks),
        "chunk_label_count": args.chunk_label_count,
        "max_label_length": args.max_label_length,
        "artifacts": {
            "documents_jsonl": "documents.jsonl",
            "chunks_jsonl": "chunks.jsonl",
            "docs_dir": "docs/",
        },
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    write_json(output_dir / "manifest.json", manifest)
    write_jsonl(output_dir / "documents.jsonl", (asdict(doc) for doc in documents))
    write_jsonl(output_dir / "chunks.jsonl", (asdict(chunk) for chunk in chunks))

    print(
        json.dumps(
            {
                "output_dir": str(output_dir),
                "document_count": len(documents),
                "chunk_count": len(chunks),
                "manifest": str(output_dir / "manifest.json"),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
