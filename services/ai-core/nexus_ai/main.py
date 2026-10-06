from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from nexus_ai.providers.base import ChatRequest, ChatResponse
from nexus_ai.providers.openai_provider import OpenAIProvider
from nexus_ai.providers.ollama_provider import OllamaProvider
from nexus_ai.rag.store import VectorStore

app = FastAPI(title="Nexus AI Core", version="0.1.0")

# In-memory registry for MVP
providers = {
    "openai": OpenAIProvider(),
    "ollama": OllamaProvider()
}

vector_store = VectorStore()

class IndexRequest(BaseModel):
    directory_path: str

class SearchRequest(BaseModel):
    query: str
    limit: int = 5

@app.get("/models")
async def list_models():
    all_models = []
    for provider in providers.values():
        try:
            models = await provider.list_models()
            all_models.extend(models)
        except Exception as e:
            print(f"Failed to list models for {provider.name}: {e}")
    return {"models": all_models}

@app.post("/chat")
async def chat(request: ChatRequest, provider_id: str = "openai"):
    provider = providers.get(provider_id)
    if not provider:
        raise HTTPException(status_code=404, detail="Provider not found")
        
    try:
        if request.stream:
            async def generator():
                async for chunk in provider.stream_chat(request):
                    yield chunk
            return StreamingResponse(generator(), media_type="text/event-stream")
        else:
            response = await provider.chat(request)
            return response
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/rag/index")
async def index_directory(request: IndexRequest):
    try:
        count = vector_store.ingest_directory(request.directory_path)
        return {"status": "success", "chunks_indexed": count}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/rag/search")
async def search_rag(request: SearchRequest):
    try:
        results = vector_store.search(request.query, request.limit)
        return {"results": results}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
