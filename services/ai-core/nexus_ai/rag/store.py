import os
import chromadb
from chromadb.config import Settings
from typing import List, Dict, Any
from .chunker import DocumentChunk, ingest_file

class VectorStore:
    def __init__(self, db_path: str = "./nexus_ai_vector_db"):
        os.makedirs(db_path, exist_ok=True)
        self.client = chromadb.PersistentClient(path=db_path, settings=Settings(allow_reset=True))
        # We use a default collection for projects
        self.collection = self.client.get_or_create_collection(name="nexus_projects")

    def add_chunks(self, chunks: List[DocumentChunk]):
        if not chunks:
            return
            
        ids = [chunk.id for chunk in chunks]
        documents = [chunk.content for chunk in chunks]
        metadatas = [chunk.metadata for chunk in chunks]
        
        self.collection.upsert(
            ids=ids,
            documents=documents,
            metadatas=metadatas
        )

    def search(self, query: str, limit: int = 5, where_filter: Dict[str, Any] = None) -> List[Dict[str, Any]]:
        try:
            if self.collection.count() == 0:
                return []
            results = self.collection.query(
                query_texts=[query],
                n_results=limit,
                where=where_filter
            )
            
            # Format results
            formatted_results = []
            if results and "documents" in results and results["documents"]:
                for i, doc in enumerate(results["documents"][0]):
                    meta = results["metadatas"][0][i] if "metadatas" in results and results["metadatas"] else {}
                    formatted_results.append({
                        "content": doc,
                        "metadata": meta,
                        "distance": results["distances"][0][i] if "distances" in results else None
                    })
            return formatted_results
        except Exception as e:
            print(f"[VectorStore] search notice: {e}")
            return []

    def ingest_directory(self, directory_path: str, extensions: List[str] = [".md", ".txt", ".py", ".ts", ".js", ".rs"]):
        chunks = []
        for root, _, files in os.walk(directory_path):
            for file in files:
                if any(file.endswith(ext) for ext in extensions):
                    filepath = os.path.join(root, file)
                    file_chunks = ingest_file(filepath)
                    chunks.extend(file_chunks)
        
        self.add_chunks(chunks)
        return len(chunks)

    def ingest_text(self, text: str, source: str = "distillation"):
        if not text:
            return
        chunk = DocumentChunk(content=text, metadata={"source": source})
        self.add_chunks([chunk])

