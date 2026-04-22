from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from chroma_schema import DocumentIn, MetadataIn, QueryIn, EmbeddingIn
from chroma_store import ChromaStore
from manage_collection import ChromaCollectionManager
import uuid
from extract_text_from_file import extract_text_from_file
import json
from typing import List

router = APIRouter(prefix="/chroma")

manager = ChromaCollectionManager()
manager.store = ChromaStore(
    client_settings=manager.cfg['chroma']['client_settings']
)

@router.post("/add_text_to_collection")
def add_text_to_collection(
    docs: List[DocumentIn],
    metadatas: List[MetadataIn]
):

    if not docs:
        raise HTTPException(status_code=400, detail="docs must not be empty")
    if len(docs) != len(metadatas):
        raise HTTPException(
            status_code=400,
            detail="docs and metadatas must have the same length"
        )

    ids = [str(uuid.uuid4()) for _ in docs]
    contents = [d.query_text for d in docs]
    metas = [m.dict() for m in metadatas]
    
    print (ids, contents, metas)
    manager.add_documents(ids, contents, metadatas=metas)

    return {
        "status": "success",
        "num": len(docs),
        "metadatas": metas
    }
    
@router.post("/add_embedding_to_collection")
def add_embedding_to_collection(
    embeddings: List[EmbeddingIn],
    metadatas: List[MetadataIn]
):

    if not embeddings:
        raise HTTPException(status_code=400, detail="embeddings must not be empty")
    if len(embeddings) != len(metadatas):
        raise HTTPException(
            status_code=400,
            detail="embeddings and metadatas must have the same length"
        )
    for idx, emb in enumerate(embeddings):
        if len(emb.array) != 1:
            raise HTTPException(
                status_code=400,
                detail=f"embedding at index {idx} must contain exactly one vector"
            )

    ids = [str(uuid.uuid4()) for _ in embeddings]
    docs = ["## add by embedding ##" for d in embeddings]
    embeddings = [e.array[0] for e in embeddings]
    metas = [m.dict() for m in metadatas]
    
    manager.add_embeddings(ids, embeddings, docs, metadatas=metas)
    return {
        "status": "success",
        "metadatas": metas
    }

@router.post("/add_file_to_collection")
def add_file_to_collection(
    metadatas: str = Form(...), ## error 400: FastAPI không hỗ trợ UploadFile trong body JSON (basemodel)
    file: UploadFile = File(...)
):



    contents = extract_text_from_file(file)
    if not contents.strip():
        raise HTTPException(status_code=400, detail="uploaded file has no extractable text")
    ids = [str(uuid.uuid4())]
    try:
        parsed_metadata = json.loads(metadatas)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="metadatas must be valid JSON") from exc

    if not isinstance(parsed_metadata, list) or not parsed_metadata:
        raise HTTPException(status_code=400, detail="metadatas must be a non-empty JSON array")
    if not all(isinstance(item, dict) for item in parsed_metadata):
        raise HTTPException(status_code=400, detail="each metadata item must be a JSON object")

    metas = parsed_metadata
    # print (ids, contents, metas)
    # add vào DB
    manager.add_file(ids, contents, metadatas=metas)
    return {
        "status": "success",
        "file": file.filename,
        "metadatas": metas
    }

@router.post("/search")
def search(query: QueryIn):
    """
    Semantic search trong Chroma collection.
    """
    result = manager.query(query.query, top_k=query.top_k)
    return {"matches": result}

@router.post("/reset_collection")
def reset_collection():
    """
    Delete data in "knowledge" collection
    """
    manager.reset_collection()
    return {"status": "success"}