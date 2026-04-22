import uuid
import yaml
from pathlib import Path
from chroma_store import ChromaStore
from embedder import build_embedder 
from chunk import chunk_text


class ChromaCollectionManager:
    def __init__(self,  collection_name: str = None):
        self.config_path = Path(__file__).resolve().parent / "config.yml"
        with open(self.config_path, "r", encoding="utf-8") as f:
            self.cfg = yaml.safe_load(f)
        self.use_postgresql = bool(self.cfg.get("postgresql", {}).get("use_postgresql", False))

        # build local embedder
        embed_cfg = self.cfg["embeddings"]
        
        self.embedder = build_embedder(model_name=embed_cfg["model_name"])

        # init chroma store
        chroma_cfg = self.cfg["chroma"]
        col_name = collection_name or chroma_cfg["collection_name"]

        collection_name = self.cfg["chroma"]["collection_name"]
        self.collection_name = collection_name
        self.store = ChromaStore(
            client_settings=chroma_cfg["client_settings"],
            collection_name=col_name
        )

    def _save_metadata_rows(self, ids, documents, metadatas, collection_name):
        if not self.use_postgresql:
            return

        from metadata_postgres import SessionLocal, Document

        sess = SessionLocal()
        for _id, doc, meta in zip(ids, documents, metadatas):
            db_obj = Document(
                id=_id,
                collection=collection_name,
                content=doc,
                meta=meta
            )
            sess.merge(db_obj)
        sess.commit()
        sess.close()

    def _delete_metadata_rows(self):
        if not self.use_postgresql:
            return

        from metadata_postgres import SessionLocal, Document

        session = SessionLocal()
        try:
            deleted = session.query(Document).filter(Document.collection == self.collection_name).delete()
            session.commit()
            print(f"Reset {deleted} DB")
        except Exception as e:
            session.rollback()
            print("Postgres error:", e)
        finally:
            session.close()

    def add_documents(self, ids, documents, metadatas=None, collection_name=None):
        if not (len(ids) == len(documents) == len(metadatas)):
            raise ValueError("ids, documents, and metadatas must have the same length")

        vectors = self.embedder(documents)
     
        
        vectors1 = [e.tolist() for e in vectors]
        collection_name =  self.collection_name
    
        # add to Chroma
        self.store.add(
            ids=ids if self.cfg['chroma']['save_ids'] else None,
            documents=documents if self.cfg['chroma']['save_documents'] else None,
            embeddings=vectors1,
            metadatas=metadatas if self.cfg['chroma']['save_metadata'] else None
        )
        self._save_metadata_rows(ids, documents, metadatas, collection_name)

    def add_embeddings(self, ids, embeddings, documents, metadatas=None, collection_name=None):
        if not (len(ids) == len(embeddings) == len(documents) == len(metadatas)):
            raise ValueError("ids, embeddings, documents, and metadatas must have the same length")

        collection_name =  self.collection_name
      
        # add to Chroma
        self.store.add(
            ids=ids if self.cfg['chroma']['save_ids'] else None,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas if self.cfg['chroma']['save_metadata'] else None
        )
        self._save_metadata_rows(ids, documents, metadatas, collection_name)
            
    def add_file(self, ids, document, metadatas=None, collection_name=None):
        
        CHUNK_SIZE = self.cfg['text_splitter']['chunk_size']
        CHUNK_OVERLAP = self.cfg['text_splitter']['chunk_overlap']
        documents = chunk_text(document, CHUNK_SIZE=CHUNK_SIZE, CHUNK_OVERLAP=CHUNK_OVERLAP)
        vectors = self.embedder(documents)
        vectors1 = [e.tolist() for e in vectors]
        
        collection_name =  self.collection_name
        
        
        ids = [str(uuid.uuid4()) for _ in vectors1]
        if not metadatas:
            raise ValueError("metadatas must not be empty")
        if not isinstance(metadatas, list):
            raise ValueError("metadatas must be a list")

        base_meta = metadatas[0] if isinstance(metadatas[0], dict) else {"metadata": metadatas[0]}
        metadatas = [base_meta.copy() for _ in vectors1]
        
        
        self.store.add(
            ids=ids if self.cfg['chroma']['save_ids'] else None,
            documents=documents if self.cfg['chroma']['save_documents'] else None,
            embeddings=vectors1,
            metadatas=metadatas if self.cfg['chroma']['save_metadata'] else None
        )
        self._save_metadata_rows(ids, documents, metadatas, collection_name)


    def reset_collection(self, ids=None, embeddings=None, documents=None, metadatas=None, collection_name=None):
        
        all_data = self.store.collection.get()
        self.store.collection.delete(ids=all_data["ids"])

        self._delete_metadata_rows()

    def query(self, text, top_k=None):
        if top_k is None:
            top_k = self.cfg['retrieval']['top_k']
        q_emb = self.embedder.encode([text])[0]
        return self.store.similarity_search(query_embedding=q_emb, top_k=top_k)
