import json
import os
from functools import lru_cache
from typing import Any

import boto3
from botocore.config import Config as BotoConfig
from opensearchpy import AWSV4SignerAuth, OpenSearch, RequestsHttpConnection

from backend.helper.logger import LoggerSingleton


DEFAULT_COLLECTION_NAME = "knowledge-rag"
DEFAULT_INDEX_NAME = "knowledge-chunks-v1"
DEFAULT_VECTOR_DIMENSION = 1024
DEFAULT_TOP_K = 5
SERVICE = "aoss"
BEDROCK_TIMEOUT_SECONDS = 30


class OpenSearchKnowledgeRetriever:
    def __init__(self):
        self.logger = LoggerSingleton().get_instance()
        self.region = os.getenv("AWS_REGION", "us-east-1")
        self.collection_name = os.getenv(
            "OPENSEARCH_COLLECTION_NAME", DEFAULT_COLLECTION_NAME
        )
        self.index_name = os.getenv("OPENSEARCH_INDEX_NAME", DEFAULT_INDEX_NAME)
        self.vector_dimension = int(
            os.getenv("OPENSEARCH_VECTOR_DIMENSION", str(DEFAULT_VECTOR_DIMENSION))
        )
        self.top_k = int(os.getenv("OPENSEARCH_TOP_K", str(DEFAULT_TOP_K)))
        self.embedding_model_id = os.getenv(
            "BEDROCK_EMBEDDING_MODEL_ID", "amazon.titan-embed-text-v2:0"
        )

        self._bedrock_session = boto3.session.Session(
            aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
            aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
            aws_session_token=os.getenv("AWS_SESSION_TOKEN") or None,
            region_name=self.region,
        )
        self._aoss_session = boto3.session.Session(
            aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID_S3"),
            aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY_S3"),
            aws_session_token=os.getenv("AWS_SESSION_TOKEN_S3") or None,
            region_name=self.region,
        )
        self._bedrock_runtime = self._bedrock_session.client(
            "bedrock-runtime",
            region_name=self.region,
            config=BotoConfig(
                connect_timeout=10,
                read_timeout=BEDROCK_TIMEOUT_SECONDS,
                retries={"max_attempts": 3, "mode": "standard"},
            ),
        )
        self._aoss_control = self._aoss_session.client(
            "opensearchserverless", region_name=self.region
        )
        self._collection_endpoint: str | None = None
        self._client: OpenSearch | None = None

    def embed_text(self, text: str) -> list[float]:
        body = {
            "inputText": text,
            "dimensions": self.vector_dimension,
            "normalize": True,
        }
        response = self._bedrock_runtime.invoke_model(
            modelId=self.embedding_model_id,
            body=json.dumps(body),
            contentType="application/json",
            accept="application/json",
        )
        payload = json.loads(response["body"].read())
        embedding = payload.get("embedding") or []
        if len(embedding) != self.vector_dimension:
            raise ValueError(
                f"Embedding dimension mismatch: expected {self.vector_dimension}, got {len(embedding)}"
            )
        return embedding

    def search(self, query_text: str, top_k: int | None = None) -> list[dict[str, Any]]:
        size = top_k or self.top_k
        vector = self.embed_text(query_text)
        response = self.client.search(
            index=self.index_name,
            body={
                "size": size,
                "query": {
                    "knn": {
                        "embedding": {
                            "vector": vector,
                            "k": size,
                        }
                    }
                },
                "_source": {
                    "excludes": ["embedding"],
                },
            },
        )
        hits = response.get("hits", {}).get("hits", [])
        results: list[dict[str, Any]] = []
        for rank, hit in enumerate(hits, start=1):
            source = hit.get("_source", {})
            metadata = source.get("metadata") or {}
            results.append(
                {
                    "rank": rank,
                    "score": hit.get("_score"),
                    "chunk_id": source.get("chunk_id"),
                    "doc_id": source.get("doc_id"),
                    "source_id": source.get("source_id"),
                    "title": source.get("title") or metadata.get("title"),
                    "text": source.get("text", ""),
                    "labels": source.get("labels") or [],
                    "metadata": metadata,
                }
            )
        return results

    def format_matches(self, matches: list[dict[str, Any]]) -> str:
        lines: list[str] = []
        for match in matches:
            title = match.get("title") or match.get("source_id") or "Unknown"
            labels = match.get("labels") or []
            score = match.get("score")
            score_text = f"{score:.4f}" if isinstance(score, (int, float)) else "n/a"
            lines.append(f"{title} (score={score_text})")
            for label in labels[:12]:
                lines.append(f"- {label}")
            lines.append("")
        return "\n".join(lines).strip()

    @property
    def collection_endpoint(self) -> str:
        if self._collection_endpoint:
            return self._collection_endpoint
        details = self._aoss_control.batch_get_collection(names=[self.collection_name])
        collections = details.get("collectionDetails", [])
        if not collections:
            raise ValueError(
                f"OpenSearch collection '{self.collection_name}' was not found."
            )
        status = collections[0].get("status")
        if status != "ACTIVE":
            raise ValueError(
                f"OpenSearch collection '{self.collection_name}' is not ACTIVE: {status}"
            )
        self._collection_endpoint = collections[0]["collectionEndpoint"]
        return self._collection_endpoint

    @property
    def client(self) -> OpenSearch:
        if self._client is not None:
            return self._client
        frozen = self._aoss_session.get_credentials().get_frozen_credentials()
        auth = AWSV4SignerAuth(frozen, self.region, SERVICE)
        self._client = OpenSearch(
            hosts=[
                {
                    "host": self.collection_endpoint.replace("https://", ""),
                    "port": 443,
                }
            ],
            http_auth=auth,
            use_ssl=True,
            verify_certs=True,
            connection_class=RequestsHttpConnection,
            timeout=120,
        )
        return self._client


def build_module_query(module: Any) -> str:
    aims = getattr(module, "aims", []) or []
    return "\n".join(
        [
            f"Module: {getattr(module, 'name', '')}",
            f"Description: {getattr(module, 'description', '')}",
            "Learning aims:",
            *[f"- {aim}" for aim in aims],
        ]
    ).strip()


@lru_cache(maxsize=1)
def get_retriever() -> OpenSearchKnowledgeRetriever:
    return OpenSearchKnowledgeRetriever()
