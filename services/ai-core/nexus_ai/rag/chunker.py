import os
import hashlib
from typing import List, Dict, Any

class DocumentChunk:
    def __init__(self, content: str, metadata: Dict[str, Any]):
        self.content = content
        self.metadata = metadata
        src = str(metadata.get("source", ""))
        start = str(metadata.get("start", 0))
        self.id = hashlib.md5(f"{src}:{start}:{content}".encode("utf-8")).hexdigest()

def chunk_text(text: str, source: str, chunk_size: int = 1000, overlap: int = 200) -> List[DocumentChunk]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    overlap = max(0, min(overlap, chunk_size - 1))
    chunks = []
    start = 0
    text_length = len(text)

    while start < text_length:
        end = min(start + chunk_size, text_length)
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
        if end >= text_length:
            break
        next_start = end - overlap
        start = next_start if next_start > start else end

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
