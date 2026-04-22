#!/usr/bin/env python3
"""Upload the local normalized knowledge directory to S3 using values from .env."""

from __future__ import annotations

import json
import mimetypes
import os
from pathlib import Path


def load_env_file(env_path: Path) -> None:
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def guess_content_type(path: Path) -> str:
    content_type, _ = mimetypes.guess_type(str(path))
    return content_type or "application/octet-stream"


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    load_env_file(root / ".env")

    access_key = os.getenv("AWS_ACCESS_KEY_ID_S3")
    secret_key = os.getenv("AWS_SECRET_ACCESS_KEY_S3")
    region = os.getenv("AWS_REGION")
    bucket = os.getenv("S3_BUCKET_NAME")
    prefix = (os.getenv("S3_PREFIX") or "").strip("/")
    local_dir = root / "knowledge" / "local"

    missing = [
        name
        for name, value in {
            "AWS_ACCESS_KEY_ID_S3": access_key,
            "AWS_SECRET_ACCESS_KEY_S3": secret_key,
            "AWS_REGION": region,
            "S3_BUCKET_NAME": bucket,
        }.items()
        if not value
    ]
    if missing:
        raise ValueError(f"Missing required environment values: {', '.join(missing)}")
    if not local_dir.exists():
        raise FileNotFoundError(f"Local knowledge directory not found: {local_dir}")

    import boto3

    session = boto3.session.Session(
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name=region,
    )
    s3 = session.client("s3")

    uploaded: list[str] = []
    for path in sorted(local_dir.rglob("*")):
        if not path.is_file():
            continue
        relative_key = path.relative_to(local_dir).as_posix()
        s3_key = f"{prefix}/{relative_key}" if prefix else relative_key
        extra_args = {"ContentType": guess_content_type(path)}
        s3.upload_file(str(path), bucket, s3_key, ExtraArgs=extra_args)
        uploaded.append(s3_key)

    print(
        json.dumps(
            {
                "bucket": bucket,
                "prefix": prefix,
                "uploaded_count": len(uploaded),
                "sample_keys": uploaded[:10],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
