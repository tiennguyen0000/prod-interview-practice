#!/usr/bin/env python3
"""Embed normalized knowledge chunks and index them into OpenSearch Serverless."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from dotenv import load_dotenv
from opensearchpy.exceptions import NotFoundError

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.langgraph.service.rag.opensearch_retriever import get_retriever


def recreate_index(client, index_name: str, vector_dimension: int) -> None:
    try:
        if client.indices.exists(index=index_name):
            client.indices.delete(index=index_name)
    except NotFoundError:
        pass

    client.indices.create(
        index=index_name,
        body={
            "settings": {"index.knn": True},
            "mappings": {
                "properties": {
                    "embedding": {
                        "type": "knn_vector",
                        "dimension": vector_dimension,
                        "method": {
                            "name": "hnsw",
                            "engine": "faiss",
                            "space_type": "cosinesimil",
                        },
                    },
                    "chunk_id": {"type": "keyword"},
                    "doc_id": {"type": "keyword"},
                    "source_id": {"type": "keyword"},
                    "title": {"type": "text"},
                    "text": {"type": "text"},
                    "labels": {"type": "keyword"},
                    "metadata": {"type": "object", "enabled": True},
                }
            },
        },
    )


def main() -> int:
    root = ROOT
    load_dotenv(root / ".env")
    retriever = get_retriever()
    client = retriever.client
    chunks_path = root / "knowledge" / "local" / "chunks.jsonl"

    recreate_index(client, retriever.index_name, retriever.vector_dimension)

    indexed = 0
    failed_chunks: list[dict[str, str]] = []
    with chunks_path.open("r", encoding="utf-8") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line:
                continue
            chunk = json.loads(line)
            try:
                document = {
                    "chunk_id": chunk["chunk_id"],
                    "doc_id": chunk["doc_id"],
                    "source_id": chunk["source_id"],
                    "title": (chunk.get("metadata") or {}).get("title", chunk["source_id"]),
                    "text": chunk["text"],
                    "labels": chunk.get("labels") or [],
                    "metadata": chunk.get("metadata") or {},
                    "embedding": retriever.embed_text(chunk["text"]),
                }
                client.index(
                    index=retriever.index_name,
                    body=document,
                    refresh=False,
                )
                indexed += 1
                if indexed % 25 == 0:
                    print(
                        json.dumps(
                            {
                                "progress": indexed,
                                "last_chunk_id": chunk["chunk_id"],
                            }
                        ),
                        flush=True,
                    )
            except Exception as exc:
                failed_chunks.append(
                    {"chunk_id": chunk["chunk_id"], "error": str(exc)}
                )
                print(
                    json.dumps(
                        {
                            "failed_chunk_id": chunk["chunk_id"],
                            "error": str(exc),
                        }
                    ),
                    flush=True,
                )

    print(
        json.dumps(
            {
                "index_name": retriever.index_name,
                "collection_name": retriever.collection_name,
                "indexed_documents": indexed,
                "failed_documents": len(failed_chunks),
                "failures": failed_chunks[:20],
                "source_file": str(chunks_path),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
