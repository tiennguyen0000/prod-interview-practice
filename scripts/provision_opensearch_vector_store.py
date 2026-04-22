#!/usr/bin/env python3
"""Provision an OpenSearch Serverless vector collection and index."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import boto3
import botocore
from opensearchpy import OpenSearch, RequestsHttpConnection, AWSV4SignerAuth


COLLECTION_NAME = "knowledge-rag"
INDEX_NAME = "knowledge-chunks-v1"
VECTOR_DIMENSION = 1024
REGION = "us-east-1"
SERVICE = "aoss"


def load_env_file(env_path: Path) -> None:
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def build_session() -> boto3.session.Session:
    root = Path(__file__).resolve().parents[1]
    load_env_file(root / ".env")
    return boto3.session.Session(
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID_S3"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY_S3"),
        region_name=os.getenv("AWS_REGION", REGION),
    )


def ensure_security_policy(client, name: str, policy_type: str, description: str, policy: str):
    try:
        return client.create_security_policy(
            name=name,
            type=policy_type,
            description=description,
            policy=policy,
        )
    except botocore.exceptions.ClientError as error:
        if error.response["Error"]["Code"] != "ConflictException":
            raise
        summaries = client.list_security_policies(type=policy_type).get("securityPolicySummaries", [])
        for summary in summaries:
            if summary["name"] == name:
                return summary
        raise


def ensure_access_policy(client, name: str, description: str, policy: str):
    try:
        return client.create_access_policy(
            name=name,
            type="data",
            description=description,
            policy=policy,
        )
    except botocore.exceptions.ClientError as error:
        if error.response["Error"]["Code"] != "ConflictException":
            raise
        summaries = client.list_access_policies(type="data").get("accessPolicySummaries", [])
        for summary in summaries:
            if summary["name"] == name:
                return summary
        raise


def ensure_collection(client, name: str):
    try:
        return client.create_collection(name=name, type="VECTORSEARCH")
    except botocore.exceptions.ClientError as error:
        if error.response["Error"]["Code"] != "ConflictException":
            raise
        return client.batch_get_collection(names=[name])


def wait_for_collection(client, name: str) -> dict:
    while True:
        resp = client.batch_get_collection(names=[name])
        details = resp.get("collectionDetails", [])
        if details:
            detail = details[0]
            status = detail["status"]
            if status == "ACTIVE":
                return detail
            if status in {"FAILED", "DELETING"}:
                raise RuntimeError(f"Collection {name} entered status {status}")
        time.sleep(10)


def ensure_index(collection_endpoint: str, auth, index_name: str):
    client = OpenSearch(
        hosts=[{"host": collection_endpoint.replace("https://", ""), "port": 443}],
        http_auth=auth,
        use_ssl=True,
        verify_certs=True,
        connection_class=RequestsHttpConnection,
        timeout=120,
    )

    if client.indices.exists(index=index_name):
        return {"index": index_name, "status": "exists"}

    body = {
        "settings": {
            "index.knn": True,
        },
        "mappings": {
            "properties": {
                "embedding": {
                    "type": "knn_vector",
                    "dimension": VECTOR_DIMENSION,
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
    }
    response = client.indices.create(index=index_name, body=body)
    return {"index": index_name, "status": "created", "response": response}


def main() -> int:
    session = build_session()
    region = session.region_name or REGION
    sts = session.client("sts")
    caller = sts.get_caller_identity()
    principal_arn = caller["Arn"]

    aoss = session.client("opensearchserverless", region_name=region)
    credentials = session.get_credentials()
    frozen = credentials.get_frozen_credentials()
    auth = AWSV4SignerAuth(frozen, region, SERVICE)

    prefix_pattern = f"collection/{COLLECTION_NAME}"
    index_pattern = f"index/{COLLECTION_NAME}/*"

    encryption_policy = json.dumps(
        {
            "Rules": [
                {
                    "ResourceType": "collection",
                    "Resource": [prefix_pattern],
                }
            ],
            "AWSOwnedKey": True,
        }
    )
    network_policy = json.dumps(
        [
            {
                "Description": "Public access for knowledge RAG collection",
                "Rules": [
                    {"ResourceType": "dashboard", "Resource": [prefix_pattern]},
                    {"ResourceType": "collection", "Resource": [prefix_pattern]},
                ],
                "AllowFromPublic": True,
            }
        ]
    )
    access_policy = json.dumps(
        [
            {
                "Description": "Data access for knowledge RAG collection",
                "Rules": [
                    {
                        "ResourceType": "index",
                        "Resource": [index_pattern],
                        "Permission": [
                            "aoss:CreateIndex",
                            "aoss:DeleteIndex",
                            "aoss:UpdateIndex",
                            "aoss:DescribeIndex",
                            "aoss:ReadDocument",
                            "aoss:WriteDocument",
                        ],
                    },
                    {
                        "ResourceType": "collection",
                        "Resource": [prefix_pattern],
                        "Permission": [
                            "aoss:CreateCollectionItems",
                            "aoss:UpdateCollectionItems",
                            "aoss:DescribeCollectionItems",
                        ],
                    },
                ],
                "Principal": [principal_arn],
            }
        ]
    )

    ensure_security_policy(
        aoss,
        name=f"{COLLECTION_NAME}-encryption",
        policy_type="encryption",
        description="Encryption policy for knowledge rag collection",
        policy=encryption_policy,
    )
    ensure_security_policy(
        aoss,
        name=f"{COLLECTION_NAME}-network",
        policy_type="network",
        description="Network policy for knowledge rag collection",
        policy=network_policy,
    )
    ensure_access_policy(
        aoss,
        name=f"{COLLECTION_NAME}-access",
        description="Data access policy for knowledge rag collection",
        policy=access_policy,
    )
    ensure_collection(aoss, COLLECTION_NAME)
    detail = wait_for_collection(aoss, COLLECTION_NAME)

    # Allow data access policy propagation.
    time.sleep(45)
    index_result = ensure_index(detail["collectionEndpoint"], auth, INDEX_NAME)

    print(
        json.dumps(
            {
                "principal_arn": principal_arn,
                "collection_name": COLLECTION_NAME,
                "collection_id": detail.get("id"),
                "collection_endpoint": detail.get("collectionEndpoint"),
                "dashboard_endpoint": detail.get("dashboardEndpoint"),
                "index_name": INDEX_NAME,
                "vector_dimension": VECTOR_DIMENSION,
                "index_result": index_result,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
