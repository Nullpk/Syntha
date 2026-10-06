import os
import hashlib
from typing import List, Dict, Any

class DocumentChunk:
    def __init__(self, content: str, metadata: Dict[str, Any]):
        self.content = content
        self.metadata = metadata
        self.id = hashlib.md5(content.encode()).hexdigest()

def chunk_text(text: str, source: str, chunk_size: int = 1000, overlap: int = 200) -> List[DocumentChunk]:
    chunks = []
    start = 0
    text_length = len(text)

    while start < text_length:
        end = start + chunk_size
        chunk_content = text[start:end]
        
        # Adjust to nearest space if possible to avoid word splitting
        if end < text_length:
            last_space = chunk_content.rfind(' ')
            if last_space != -1 and last_space > chunk_size // 2:
                end = start + last_space
                chunk_content = text[start:end]

        chunk = DocumentChunk(
            content=chunk_content,
            metadata={
                "source": source,
                "start": start,
                "end": end
            }
        )
        chunks.append(chunk)
        start = end - overlap

    return chunks

def ingest_file(filepath: str) -> List[DocumentChunk]:
    if not os.path.exists(filepath):
        return []
        
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
        return chunk_text(content, source=filepath)
    except Exception as e:
        print(f"Failed to read file {filepath}: {e}")
        return []
