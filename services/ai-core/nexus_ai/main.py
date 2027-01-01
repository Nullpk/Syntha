import os
import sys
import json
import asyncio
import logging
from contextlib import asynccontextmanager

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

logger = logging.getLogger("nexus_ai")

os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"

# Native zero-dependency .env loader
_env_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".env"))
if os.path.exists(_env_path):
    with open(_env_path, "r", encoding="utf-8") as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _v = _line.split("=", 1)
                os.environ[_k.strip()] = _v.strip().strip('"').strip("'")

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from nexus_ai.providers.base import ChatRequest, ChatResponse
from nexus_ai.providers.openai_provider import OpenAIProvider
from nexus_ai.providers.claude_provider import ClaudeProvider
from nexus_ai.providers.ollama_provider import OllamaProvider
from nexus_ai.providers.artbloom_provider import ArtbloomProvider
from nexus_ai.providers.gemini_provider import GeminiProvider
from nexus_ai.providers.nullpk_provider import NullpkProvider
from nexus_ai.rag.store import VectorStore
from nexus_ai.mcp.manager import mcp_manager
from nexus_ai.agent.memory import MemoryManager
from nexus_ai.agent.router import IntelligenceRouter
from nexus_ai.agent.planner import TaskPlanner
from nexus_ai.agent.models import TaskStatus
from nexus_ai.automation.browser import BrowserAutomation
from nexus_ai.automation.computer import ComputerControl
from nexus_ai.forge.distillation import forge
from nexus_ai.security import auth_manager, ExecutionMode
from nexus_ai.vision.vlm import vlm_engine
from nexus_ai.voice.realtime import omni_server
from nexus_ai.agent.memory import MemoryScope
import time
from nexus_ai.agent.conversation_store import conversation_store
from fastapi.responses import Response
from typing import List, Dict, Any, Optional

from fastapi.middleware.cors import CORSMiddleware

@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        from nexus_ai.agent.runtime import agent_runtime
        recovered = await agent_runtime.recover_interrupted_tasks()
        if recovered:
            print(f"[Startup] Reconciled {len(recovered)} interrupted agent task(s) into safe paused state.")
    except Exception as e:
        print(f"[Startup] Task reconciliation notice: {e}")
    try:
        asyncio.create_task(mcp_manager.auto_connect_saved())
    except Exception as e:
        print(f"[Startup] MCP auto-connect notice: {e}")
    yield
    from nexus_ai.agent.runtime import agent_runtime
    from nexus_ai.providers.inference_queue import local_inference_queue
    await agent_runtime.shutdown()
    await mcp_manager.stop_all()
    await asyncio.to_thread(local_inference_queue.shutdown)

app = FastAPI(title="Nexus AI Core", version="0.1.0", lifespan=lifespan)

# Security Middleware: Loopback validation, DNS rebinding protection, and Token auth
@app.middleware("http")
async def security_middleware(request: Request, call_next):
    # Allow preflight requests without auth
    if request.method == "OPTIONS":
        return await call_next(request)

    # 1. Host Validation (prevent DNS rebinding, handle IPv6 bracketed hosts)
    raw_host = request.headers.get("host", "").strip().lower()
    if raw_host.startswith("["):
        host = raw_host[1:].split("]", 1)[0]
    else:
        host = raw_host.split(":", 1)[0]
    if host not in {"127.0.0.1", "localhost", "::1", "testserver"}:
        return JSONResponse(status_code=403, content={"detail": f"Forbidden: Host '{host}' is not an authorized loopback address."})

    # 2. Origin Validation (prevent local browser cross-origin attacks)
    origin = request.headers.get("origin")
    if origin and not auth_manager.validate_origin(origin):
        return JSONResponse(status_code=403, content={"detail": f"Forbidden: Origin '{origin}' is not an authorized desktop origin."})

    # Public allowlist for health checks, hardware diagnostics, and bootstrap API documentation
    PUBLIC_ALLOWLIST = {"/", "/health", "/system/hardware", "/auth/session", "/docs", "/openapi.json", "/redoc", "/favicon.ico"}
    req_path = request.url.path.rstrip("/")
    if req_path == "" or req_path in PUBLIC_ALLOWLIST or request.url.path in PUBLIC_ALLOWLIST:
        return await call_next(request)

    # 3. Authentication-by-default: Protect all functional endpoints
    # (Chat, Voice, RAG, Memory, MCP, Missions, Forge, Training, Settings, Diagnostics, Tools, Credentials)
    auth_hdr = request.headers.get("authorization") or ""
    token = request.headers.get("x-nexus-token") or (auth_hdr[7:].strip() if auth_hdr.lower().startswith("bearer ") else None)
    if not auth_manager.verify_token(token):
        return JSONResponse(status_code=401, content={"detail": "Unauthorized: Missing or invalid Nexus security session token."})

    return await call_next(request)

# Restrict CORS to authorized desktop loopback origins
from nexus_ai.security.auth import AUTHORIZED_ORIGINS

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(AUTHORIZED_ORIGINS),
    allow_origin_regex=r"^(https?://(localhost|127\.0\.0\.1)(:[0-9]+)?|tauri://localhost|https?://tauri\.localhost)$",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# Provider registry initialized with secure credential manager
from nexus_ai.security.credentials import credential_manager
from nexus_ai.providers.opencode_provider import OpenCodeProvider
providers = {
    "openai": OpenAIProvider(api_key=credential_manager.get_credential("openai")),
    "claude": ClaudeProvider(api_key=credential_manager.get_credential("claude")),
    "ollama": OllamaProvider(),
    "artbloom": ArtbloomProvider(api_key=credential_manager.get_credential("artbloom")),
    "gemini": GeminiProvider(api_key=credential_manager.get_credential("gemini")),
    "nullpk": NullpkProvider(),
    "opencode": OpenCodeProvider()
}


vector_store = VectorStore()
memory_manager = MemoryManager()
from nexus_ai.agent.pending_search import PendingSearchStore
pending_search_store = PendingSearchStore(os.path.join(os.path.dirname(conversation_store.db_path), 'nexus_ai_pending_search.db'))
router = IntelligenceRouter(providers["nullpk"], vector_store, mcp_manager, memory_manager, teacher_provider=providers["claude"], pending_search_store=pending_search_store)
planner = TaskPlanner(providers["nullpk"])
browser = BrowserAutomation()

computer = ComputerControl()

class IndexRequest(BaseModel):
    directory_path: str

class SearchRequest(BaseModel):
    query: str
    limit: int = 5

class MCPConnectRequest(BaseModel):
    server_id: str
    command: Optional[str] = None
    args: List[str] = Field(default_factory=list)
    url: Optional[str] = None
    serverUrl: Optional[str] = None
    headers: Dict[str, str] = Field(default_factory=dict)

class MCPDisconnectRequest(BaseModel):
    server_id: str

class MCPExecuteRequest(BaseModel):
    server_id: str
    tool_name: str
    arguments: Dict[str, Any]

def get_git_commit() -> str:
    try:
        import subprocess
        repo_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=repo_dir, stderr=subprocess.DEVNULL).decode().strip()
    except Exception:
        return "070cb34"

from nexus_ai.hardware_detector import get_hardware_info

@app.get("/health")
@app.get("/system/version")
async def health_and_version():
    nullpk = providers.get("nullpk")
    diag = nullpk.get_diagnostics() if (nullpk and hasattr(nullpk, "get_diagnostics")) else {}
    hw = get_hardware_info()
    return {
        "status": "healthy",
        "app": "Nexus AI Core",
        "version": "0.1.0",
        "git_commit": get_git_commit(),
        "loaded_model": diag.get("loaded_model", "nullpk-3b.gguf"),
        "actual_n_ctx": diag.get("actual_n_ctx", 8192),
        "gpu_accelerated": diag.get("gpu_offloaded", hw.get("gpu_available", False)),
        "device": diag.get("device", hw.get("gpu_name", "CPU Only")),
        "gpu_name": hw.get("gpu_name", "CPU Only"),
        "gpu_short_name": hw.get("gpu_short_name", "CPU"),
        "vram_mb": diag.get("vram_mb", hw.get("vram_mb", 0)),
        "offload_strategy": "100% layers offloaded to VRAM (n_gpu_layers=-1)" if diag.get("gpu_offloaded") else ("GPU Acceleration Ready" if hw.get("gpu_available") else "None"),
        "min_frontend_version": "0.1.0"
    }

@app.get("/auth/session")
async def get_session_token(request: Request):
    """
    Session capability bootstrap endpoint for authorized loopback desktop origins.
    """
    origin = request.headers.get("origin")
    if origin and not auth_manager.validate_origin(origin):
        return JSONResponse(status_code=403, content={"detail": f"Forbidden: Origin '{origin}' is not an authorized desktop origin."})
    return {"token": auth_manager.token}

@app.get("/system/hardware")
async def system_hardware():
    hw = get_hardware_info(force_refresh=True)
    return {
        "gpu_available": hw.get("gpu_available", False),
        "gpu_name": hw.get("gpu_name", "CPU Only"),
        "gpu_short_name": hw.get("gpu_short_name", "CPU"),
        "vram_mb": hw.get("vram_mb", 0),
        "cuda_runtime": hw.get("cuda_version", "N/A"),
        "offload_layers": "All (-1)" if hw.get("gpu_available") else "0",
        "engine": hw.get("engine", "Embedded llama.cpp")
    }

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

class ConfigRequest(BaseModel):
    brave_search_api_key: Optional[str] = None
    openai_api_key: str = None
    claude_api_key: str = None
    artbloom_api_key: str = None
    gemini_api_key: str = None

from nexus_ai.security.credentials import credential_manager

@app.get("/config")
async def get_config():
    # Return provider status and masked display hints (••••1234). Never return raw plaintext secrets!
    status = credential_manager.get_provider_status()
    return {
        "providers": status,
        "openai_api_key": status.get("openai", {}).get("display_hint", ""),
        "claude_api_key": status.get("claude", {}).get("display_hint", ""),
        "gemini_api_key": status.get("gemini", {}).get("display_hint", ""),
        "artbloom_api_key": status.get("artbloom", {}).get("display_hint", ""),
    }

@app.post("/config")
async def update_config(request: ConfigRequest):
    if request.brave_search_api_key and not request.brave_search_api_key.startswith("••"):
        credential_manager.set_credential("brave_search", request.brave_search_api_key)

    # Only update if caller provided a real key, ignoring empty or masked display hints
    if request.openai_api_key and not request.openai_api_key.startswith("••"):
        credential_manager.set_credential("openai", request.openai_api_key)
        providers["openai"] = OpenAIProvider(api_key=request.openai_api_key)
        if getattr(router, "teacher_provider", None) and router.teacher_provider.id == "openai":
            router.teacher_provider = providers["openai"]
        if router.provider.id == "openai":
            router.provider = providers["openai"]

    if request.claude_api_key and not request.claude_api_key.startswith("••"):
        credential_manager.set_credential("claude", request.claude_api_key)
        providers["claude"] = ClaudeProvider(api_key=request.claude_api_key)
        if getattr(router, "teacher_provider", None) and router.teacher_provider.id == "claude":
            router.teacher_provider = providers["claude"]

    if request.gemini_api_key and not request.gemini_api_key.startswith("••"):
        credential_manager.set_credential("gemini", request.gemini_api_key)
        providers["gemini"] = GeminiProvider(api_key=request.gemini_api_key)
        if getattr(router, "teacher_provider", None) and router.teacher_provider.id == "gemini":
            router.teacher_provider = providers["gemini"]

    if request.artbloom_api_key and not request.artbloom_api_key.startswith("••"):
        credential_manager.set_credential("artbloom", request.artbloom_api_key)
        providers["artbloom"] = ArtbloomProvider(api_key=request.artbloom_api_key)

    return {
        "status": "success",
        "providers": credential_manager.get_provider_status()
    }


@app.post("/chat")
async def chat(request: ChatRequest, provider_id: str = "nullpk"):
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

from fastapi import UploadFile, File
import io

@app.post("/voice/transcribe")
async def transcribe_audio(file: UploadFile = File(...), provider_id: str = "local"):
    audio_bytes = await file.read()
    filename = file.filename or "audio.webm"

    # Prefer cloud Whisper only when explicitly requested and configured; otherwise use local Whisper offline.
    provider = providers.get(provider_id) if provider_id != "local" else None
    if provider and getattr(provider, "client", None):
        try:
            buffer = io.BytesIO(audio_bytes)
            buffer.name = filename
            transcription = await provider.client.audio.transcriptions.create(
                model="whisper-1",
                file=buffer
            )
            return {"text": transcription.text, "engine": f"{provider_id}:whisper-1"}
        except Exception as e:
            print(f"Cloud Voice Transcription Error ({provider_id}), falling back to local Whisper: {e}")

    try:
        text = await omni_server.transcribe_audio(audio_bytes, filename=filename)
        return {"text": text, "engine": "local-whisper"}
    except Exception as e:
        print(f"Voice Transcription Error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/rag/index")
async def index_directory(request: IndexRequest):
    try:
        count = await asyncio.to_thread(vector_store.ingest_directory, request.directory_path)
        return {"status": "success", "chunks_indexed": count}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/rag/search")
async def search_rag(request: SearchRequest):
    try:
        results = await asyncio.to_thread(vector_store.search, request.query, request.limit)
        return {"results": results}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/mcp/servers")
async def mcp_servers():
    return {"servers": mcp_manager.get_servers_status()}

@app.post("/mcp/connect")
async def mcp_connect(request: MCPConnectRequest):
    try:
        res = await mcp_manager.connect_server(
            request.server_id,
            command=request.command or "",
            args=request.args,
            url=request.url or request.serverUrl,
            headers=request.headers or None,
        )
        return res
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/mcp/disconnect")
async def mcp_disconnect(request: MCPDisconnectRequest):
    try:
        res = await mcp_manager.disconnect_server(request.server_id)
        return res
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/mcp/tools")
async def mcp_tools():
    try:
        tools = mcp_manager.get_all_tools()
        return {"tools": tools}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/mcp/execute")
async def mcp_execute(request: MCPExecuteRequest):
    try:
        res = await mcp_manager.execute_tool(request.server_id, request.tool_name, request.arguments)
        return res
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

class MemoryFactRequest(BaseModel):
    fact: str
    context: str = None

class AgentChatRequest(BaseModel):
    user_message: str
    session_history: List[Dict[str, str]] = None
    provider_id: str = "openai"
    teacher_id: str = "claude"
    training_mode: bool = False
    conversation_id: Optional[str] = None
    model: Optional[str] = None
    mode: Optional[str] = "AUTO"
    workspace_root: Optional[str] = None

class CreateConversationRequest(BaseModel):
    id: Optional[str] = None
    title: Optional[str] = "New Conversation"
    model: Optional[str] = "nullpk-3b.gguf"
    messages: Optional[List[Dict[str, Any]]] = None

class UpdateConversationRequest(BaseModel):
    title: str

@app.get("/conversations")
async def list_conversations():
    return {"conversations": conversation_store.list_conversations()}

@app.get("/conversations/{conv_id}")
async def get_conversation(conv_id: str):
    conv = conversation_store.get_conversation(conv_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conv

@app.post("/conversations")
async def create_conversation(req: CreateConversationRequest):
    conv_id = req.id or f"conv-{int(time.time()*1000)}"
    conv = conversation_store.create_conversation(
        conv_id=conv_id,
        title=req.title or "New Conversation",
        model=req.model or "nullpk-3b.gguf",
        initial_messages=req.messages
    )
    return conv

@app.put("/conversations/{conv_id}")
async def update_conversation(conv_id: str, req: UpdateConversationRequest):
    success = conversation_store.update_title(conv_id, req.title)
    if not success:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"status": "success"}

@app.delete("/conversations/{conv_id}")
async def delete_conversation(conv_id: str):
    pending_search_store.clear(conv_id)
    success = conversation_store.delete_conversation(conv_id)
    return {"status": "success", "deleted": success}

@app.delete("/conversations/{conv_id}/messages")
async def clear_conversation_messages(conv_id: str):
    pending_search_store.clear(conv_id)
    conversation_store.clear_messages(conv_id)
    return {"status": "success"}

@app.post("/agent/memory")
async def add_memory(request: MemoryFactRequest):
    memory_manager.add_fact(request.fact, request.context)
    return {"status": "success"}

@app.get("/agent/memory")
async def get_memory(query: str = None):
    facts = memory_manager.get_relevant_facts(query)
    return {"facts": facts}

@app.post("/agent/route/preview")
async def preview_agent_route(request: AgentChatRequest):
    from nexus_ai.agent.router import RoutingContext
    provider = providers.get(request.provider_id)
    if provider is None:
        raise HTTPException(status_code=404, detail='Provider not found')
    context = RoutingContext(provider, mode=request.mode or 'AUTO', workspace_root=request.workspace_root)
    intent = await router.infer_intent(context, request.user_message, request.model, request.session_history)
    return {'intent': intent.value, 'mode': context.mode,
            'resolved_request': getattr(context, 'resolved_request', None),
            'executes_tools': False}

@app.post("/agent/chat")
async def agent_chat(request: AgentChatRequest):
    print(f"[agent_chat] Received request: provider={request.provider_id}, model={request.model}")
    provider = providers.get(request.provider_id)
    if not provider:
        return ChatResponse(content=f"Provider '{request.provider_id}' not found.", model="error")
        
    teacher_id = request.teacher_id or "gemini-3.8-flash"
    lower_teacher = teacher_id.lower()
    if "gemini" in lower_teacher:
        teacher_provider = providers.get("gemini")
    elif "claude" in lower_teacher:
        teacher_provider = providers.get("claude")
    elif "openai" in lower_teacher or "gpt" in lower_teacher:
        teacher_provider = providers.get("openai")
    elif "ollama" in lower_teacher:
        teacher_provider = providers.get("ollama")
    else:
        teacher_provider = providers.get(teacher_id, providers.get("gemini", providers.get("claude", providers.get("openai"))))

    try:
        if request.conversation_id:
            conversation_store.append_message(
                request.conversation_id, 
                {"role": "user", "content": request.user_message}
            )

        print(f"[agent_chat] Calling router.process_message with provider {provider.name}, teacher={teacher_id} (mode={request.mode})...")
        response = await router.process_message(
            request.user_message,
            session_history=request.session_history,
            training_mode=request.training_mode,
            teacher_id=teacher_id,
            provider=provider,
            teacher_provider=teacher_provider,
            session_id=request.conversation_id or "default",
            model=request.model,
            mode=request.mode or "AUTO",
            workspace_root=request.workspace_root
        )

        # Record assistant response in backend SQLite if conversation_id provided
        if request.conversation_id:
            tools_used = getattr(response, "tools_used", None)
            task_id = getattr(response, "task_id", None)
            task_status = getattr(response, "task_status", None)
            steps = getattr(response, "steps", None)
            pending_approvals = getattr(response, "pending_approvals", None)
            conversation_store.append_message(
                request.conversation_id,
                {
                    "role": "assistant",
                    "content": response.content,
                    "model": response.model,
                    "toolsUsed": tools_used,
                    "taskId": task_id,
                    "taskStatus": task_status,
                    "steps": steps,
                    "pendingApprovals": pending_approvals
                }
            )

        return response
    except Exception as e:
        print(f"[AI-Core Error in agent_chat]: {e}")
        return ChatResponse(
            content=f"⚠️ Engine Notice: {str(e)}",
            model="error"
        )


class PlanRequest(BaseModel):
    objective: str
    provider_id: str = "openai"

class BrowserRequest(BaseModel):
    action: str
    url: Optional[str] = None
    selector: Optional[str] = None

class ComputerRequest(BaseModel):
    action: str
    command: Optional[str] = None
    filepath: Optional[str] = None
    content: Optional[str] = None
    cwd: Optional[str] = None
    mode: str = "supervised"
    session_id: str = "default"

class ResolveApprovalRequest(BaseModel):
    approved: bool

@app.get("/security/approvals")
async def get_pending_approvals():
    return {"approvals": computer.permission_manager.pending_approvals}

@app.post("/security/approvals/{approval_id}/resolve")
async def resolve_approval(approval_id: str, request: ResolveApprovalRequest):
    resolved = computer.permission_manager.resolve_approval(approval_id, request.approved)
    return {"status": "resolved", "approved": resolved}

@app.post("/agent/plan")
async def generate_plan(request: PlanRequest):
    provider = providers.get(request.provider_id)
    if not provider:
        raise HTTPException(status_code=404, detail="Provider not found")
        
    planner.provider = provider
    plan = await planner.create_plan(request.objective)
    return {"plan": plan}

# ==========================================
# NEXUS BROWSER ENGINE API ENDPOINTS (V6.1)
# ==========================================
from nexus_ai.browser.browser_manager import browser_manager, BrowserControlMode
from nexus_ai.browser.browser_security import browser_security

class BrowserNavigateRequest(BaseModel):
    url: Optional[str] = "https://duckduckgo.com"

class BrowserTabActionRequest(BaseModel):
    tab_id: Optional[str] = None
    url: Optional[str] = None

class BrowserModeRequest(BaseModel):
    mode: str  # "AGENT_CONTROL", "USER_CONTROL"

class BrowserApprovalRequest(BaseModel):
    approval_id: str
    approved: bool

class BrowserInteractRequest(BaseModel):
    action: str
    selector: Optional[str] = None
    value: Optional[str] = None
    text: Optional[str] = None
    key: Optional[str] = None
    x: Optional[int] = None
    y: Optional[int] = None
    direction: Optional[str] = "down"
    amount: Optional[int] = 400
    press_enter: Optional[bool] = False

@app.get("/browser/status")
async def get_browser_status():
    return browser_manager.get_status()

@app.post("/browser/session/launch")
async def launch_browser_session(request: Optional[BrowserNavigateRequest] = None):
    try:
        session = await browser_manager.get_or_create_session()
        target_url = request.url if (request and request.url) else "https://duckduckgo.com"
        await session.navigate(target_url)
        return {"status": "success", "browser": browser_manager.get_status()}
    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        logger.error(f"Error launching browser session:\n{tb}")
        return JSONResponse(status_code=500, content={"error": str(e), "traceback": tb})

@app.post("/browser/session/close")
async def close_browser_session():
    try:
        await browser_manager.close_session()
        return {"status": "success", "message": "Browser session closed."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/browser/navigate")
async def browser_navigate(request: BrowserNavigateRequest):
    try:
        session = await browser_manager.get_or_create_session()
        result = await session.navigate(request.url)
        return result
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/browser/screenshot")
async def get_browser_screenshot(quality: int = 75, full_page: bool = False):
    if not browser_manager.session or not browser_manager.engine or not browser_manager.engine.context:
        return {"image_base64": None, "metadata": None}
    try:
        session = await browser_manager.get_or_create_session()
        b64_img, meta = await session.capture_screenshot(quality=quality, full_page=full_page)
        return {"image_base64": b64_img, "metadata": meta}
    except Exception as e:
        logger.warning(f"Error getting screenshot: {e}")
        return {"image_base64": None, "metadata": None}

@app.get("/browser/tabs")
async def get_browser_tabs():
    if not browser_manager.session or not browser_manager.engine or not browser_manager.engine.context:
        return {"tabs": [], "active_tab_id": None}
    try:
        session = await browser_manager.get_or_create_session()
        tabs = await session.get_all_tabs()
        return {"tabs": tabs, "active_tab_id": session.active_tab_id}
    except Exception as e:
        return {"tabs": [], "active_tab_id": None}

@app.post("/browser/tabs/new")
async def new_browser_tab(request: Optional[BrowserTabActionRequest] = None):
    try:
        session = await browser_manager.get_or_create_session()
        url = request.url if request else None
        tab = await session.new_tab(url)
        return tab
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/browser/tabs/switch")
async def switch_browser_tab(request: BrowserTabActionRequest):
    if not request.tab_id:
        raise HTTPException(status_code=400, detail="Missing tab_id")
    try:
        session = await browser_manager.get_or_create_session()
        return await session.switch_tab(request.tab_id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/browser/tabs/close")
async def close_browser_tab(request: BrowserTabActionRequest):
    if not request.tab_id:
        raise HTTPException(status_code=400, detail="Missing tab_id")
    try:
        session = await browser_manager.get_or_create_session()
        return await session.close_tab(request.tab_id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/browser/control/mode")
async def set_browser_control_mode(request: BrowserModeRequest):
    try:
        mode_enum = BrowserControlMode(request.mode)
        browser_manager.set_mode(mode_enum)
        return {"status": "success", "mode": mode_enum.value}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/browser/approval/resolve")
async def resolve_browser_approval(request: BrowserApprovalRequest):
    resolved = browser_manager.resolve_approval(request.approval_id, request.approved)
    return {"status": "resolved", "approved": resolved}

@app.post("/browser/action")
async def execute_browser_interaction(request: BrowserInteractRequest):
    try:
        session = await browser_manager.get_or_create_session()
        act = request.action.lower()
        if act == "click":
            return await session.click(selector=request.selector, x=request.x, y=request.y)
        elif act == "double_click":
            return await session.double_click(selector=request.selector or "")
        elif act == "hover":
            return await session.hover(selector=request.selector or "")
        elif act == "fill":
            return await session.fill(selector=request.selector or "", value=request.value or "")
        elif act == "type":
            return await session.type_text(selector=request.selector, text=request.text or "", press_enter=bool(request.press_enter))
        elif act == "press_key":
            return await session.press_key(key=request.key or "Enter")
        elif act == "scroll":
            return await session.scroll(direction=request.direction or "down", amount=request.amount or 400)
        elif act == "back":
            return await session.go_back()
        elif act == "forward":
            return await session.go_forward()
        elif act == "reload":
            return await session.reload()
        else:
            raise HTTPException(status_code=400, detail=f"Unsupported browser action: {request.action}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/browser/dom")
async def get_browser_dom(selector: str = "body"):
    if not browser_manager.session or not browser_manager.engine or not browser_manager.engine.context:
        return {"selector": selector, "content": ""}
    try:
        session = await browser_manager.get_or_create_session()
        text = await session.extract_text(selector)
        return {"selector": selector, "content": text}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/browser/observation")
async def get_browser_observation():
    if not browser_manager.session or not browser_manager.engine or not browser_manager.engine.context:
        return {"title": "", "text_content": "", "interactive_elements": [], "text_summary": ""}
    try:
        session = await browser_manager.get_or_create_session()
        obs = await session.get_observation()
        return obs
    except Exception as e:
        return {"title": "", "text_content": "", "interactive_elements": [], "text_summary": ""}

@app.get("/browser/activity")
async def get_browser_activity():
    if not browser_manager.session or not browser_manager.engine:
        return {"history": [], "console_errors": [], "network_failures": [], "downloads": []}
    try:
        session = await browser_manager.get_or_create_session()
        return {
            "history": session.get_action_history(),
            "console_errors": session.engine.get_console_errors(),
            "network_failures": session.engine.get_network_failures(),
            "downloads": session.downloads
        }
    except Exception as e:
        return {"history": [], "console_errors": [], "network_failures": [], "downloads": []}

# Backward compatibility route for legacy callers
@app.post("/automation/browser")
async def legacy_browser_action(request: BrowserRequest):
    session = await browser_manager.get_or_create_session()
    if request.action == "navigate":
        return await session.navigate(request.url or "https://google.com")
    elif request.action == "click":
        return await session.click(selector=request.selector)
    elif request.action == "extract":
        content = await session.extract_text(request.selector or "body")
        return {"content": content}
    raise HTTPException(status_code=400, detail="Unknown browser action")

@app.post("/automation/computer")
async def computer_action(request: ComputerRequest):
    if request.action == "shell":
        mode_enum = ExecutionMode(request.mode) if request.mode in ExecutionMode._value2member_map_ else ExecutionMode.SUPERVISED
        result = await computer.execute_shell(
            command=request.command or "",
            cwd=request.cwd,
            session_id=request.session_id,
            mode=mode_enum
        )
        return {"result": result}
    elif request.action == "read_file":
        result = await computer.read_file(request.filepath or "", session_id=request.session_id)
        return result
    elif request.action == "write_file":
        mode_enum = ExecutionMode(request.mode) if request.mode in ExecutionMode._value2member_map_ else ExecutionMode.SUPERVISED
        result = await computer.write_file(
            filepath=request.filepath or "",
            content=request.content or "",
            session_id=request.session_id,
            mode=mode_enum
        )
        return result
    raise HTTPException(status_code=400, detail="Unknown computer action")

from nexus_ai.forge.trajectories import trajectory_recorder
from nexus_ai.forge.dataset import dataset_curator
from nexus_ai.forge.skill_compiler import skill_compiler, skill_registry
from nexus_ai.forge.trainer import finetuning_trainer
from nexus_ai.forge.training_config import TrainingConfig

class CompileSkillRequest(BaseModel):
    trajectory_id: str
    skill_id: Optional[str] = None
    domain: str = "general"

@app.post("/forge/skills/compile")
async def compile_forge_skill(req: CompileSkillRequest):
    traj = trajectory_recorder.get_trajectory(req.trajectory_id)
    if not traj:
        raise HTTPException(status_code=404, detail="Trajectory not found")
    try:
        skill = skill_compiler.compile_trajectory_to_skill(traj, req.skill_id, req.domain)
        return skill.dict()
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

# ==========================================
# True Autonomous Agent Runtime Endpoints
# ==========================================
from nexus_ai.agent.runtime import agent_runtime
from nexus_ai.tools.registry import tool_registry
agent_runtime.register_providers(providers)

from nexus_ai.agent.file_contracts import FileOutcomeRequest

class CreateTaskRequest(BaseModel):
    file_outcome_contract: Optional[FileOutcomeRequest] = None
    objective: Optional[str] = None
    title: Optional[str] = None
    prompt: Optional[str] = None
    workspace_root: Optional[str] = None
    model: str = "nullpk-3b"
    mode: str = "SUPERVISED"
    policy: Optional[str] = None
    training_mode: bool = False
    teacher_provider_id: str = "gemini"
    teacher_model: Optional[str] = None
    agent_engine: Optional[str] = None

class TaskApprovalResponse(BaseModel):
    approved: bool

@app.post("/agent/tasks/create")
async def create_agent_task(req: CreateTaskRequest):
    # Nullpk is the primary model for all Nexus tasks unless another provider is explicitly mapped
    if req.model in providers:
        provider = providers[req.model]
    elif req.model.startswith("nullpk"):
        provider = providers.get("nullpk")
    elif req.model.startswith("opencode"):
        provider = providers.get("opencode", providers.get("nullpk"))
    elif req.model.startswith("gpt-") or "openai" in req.model:
        provider = providers.get("openai", providers.get("nullpk"))
    elif req.model.startswith("claude"):
        provider = providers.get("claude", providers.get("nullpk"))
    elif req.model.startswith("gemini"):
        provider = providers.get("gemini", providers.get("nullpk"))
    else:
        provider = providers.get("nullpk")
    target_obj = (req.objective or req.prompt or req.title or "").strip()
    if not target_obj:
        raise HTTPException(status_code=400, detail="Task objective, prompt, or title is required.")
    target_mode = req.mode or req.policy or "SUPERVISED"
    try:
        task = await agent_runtime.create_task(
            objective=target_obj,
            workspace_root=req.workspace_root,
            model=req.model,
            mode=target_mode,
            provider=provider,
            teacher_provider=providers.get(req.teacher_provider_id),
            teacher_id=req.teacher_model,
            training_mode=req.training_mode,
            file_outcome_contract=req.file_outcome_contract,
            agent_engine=req.agent_engine
        )
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    # Automatically generate initial plan so steps are populated immediately
    try:
        task = await agent_runtime.plan_task(task.id)
    except Exception as plan_err:
        logger.warning(f"Auto-planning notice: {plan_err}")
    return task

@app.post("/agent/tasks/{task_id}/plan")
async def plan_agent_task(task_id: str):
    try:
        task = await agent_runtime.plan_task(task_id)
        return task
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/agent/tasks/{task_id}/run")
async def run_agent_task(task_id: str):
    task = agent_runtime.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
    try:
        # Run asynchronously in background so HTTP request does not timeout
        agent_runtime.start_task(task_id)
        if task.status not in (TaskStatus.COMPLETED, TaskStatus.CANCELLED, TaskStatus.PAUSED, TaskStatus.WAITING_FOR_APPROVAL):
            task.status = TaskStatus.RUNNING
        return task
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/agent/tasks/{task_id}/pause")
async def pause_agent_task(task_id: str):
    try:
        return await agent_runtime.pause_task(task_id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/agent/tasks/{task_id}/resume")
async def resume_agent_task(task_id: str):
    try:
        return await agent_runtime.resume_task(task_id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/agent/tasks/{task_id}/cancel")
async def cancel_agent_task(task_id: str):
    try:
        return await agent_runtime.cancel_task(task_id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/agent/tasks/{task_id}/events")
async def stream_task_events(task_id: str, since_seq: int = 0):
    """
    Streams task lifecycle events via Server-Sent Events (SSE).
    Includes past events since `since_seq` for reconnection replay.
    """
    from nexus_ai.agent.events import event_bus

    async def event_generator():
        from nexus_ai.agent.runtime import agent_runtime
        # Subscribe before replaying history so no events are missed across the boundary
        q = event_bus.subscribe_task_queue(task_id)
        seen_seqs = set()
        terminal_types = {"task_completed", "task_failed", "task_cancelled"}
        try:
            # 1. Replay historical events
            history = event_bus.get_events(task_id, since_seq=since_seq)
            for evt in history:
                seen_seqs.add(getattr(evt, "seq", None))
                data = evt.model_dump() if hasattr(evt, 'model_dump') else evt.dict()
                yield f"data: {json.dumps(data)}\n\n"
                if evt.event_type in terminal_types:
                    return

            task_obj = agent_runtime.get_task(task_id)
            if task_obj and getattr(task_obj.status, "value", str(task_obj.status)) in ("COMPLETED", "FAILED", "CANCELLED"):
                return

            # 2. Stream real-time events
            while True:
                try:
                    evt = await asyncio.wait_for(q.get(), timeout=20.0)
                    seq = getattr(evt, "seq", None)
                    if seq is not None and seq in seen_seqs:
                        continue
                    seen_seqs.add(seq)
                    data = evt.model_dump() if hasattr(evt, 'model_dump') else evt.dict()
                    yield f"data: {json.dumps(data)}\n\n"
                    if evt.event_type in terminal_types:
                        break
                except asyncio.TimeoutError:
                    # Heartbeat
                    yield ": keep-alive\n\n"
        finally:
            event_bus.unsubscribe_task_queue(task_id, q)

    return StreamingResponse(event_generator(), media_type="text/event-stream")

@app.get("/agent/engine/opencode/status")
async def get_opencode_engine_status(workspace: Optional[str] = None):
    from nexus_ai.agent.opencode_engine import OpenCodeEngineClient
    client = OpenCodeEngineClient()
    return await client.detect_capability(workspace_root=workspace)

@app.get("/agent/models/dynamic")
async def get_dynamic_models():
    """
    Returns dynamically detected local Ollama models along with installed/registered providers.
    """
    models_list = []
    # Check Ollama if reachable
    try:
        import httpx
        async with httpx.AsyncClient(timeout=2.0) as client:
            res = await client.get("http://127.0.0.1:11434/api/tags")
            if res.status_code == 200:
                data = res.json()
                for m in data.get("models", []):
                    name = m.get("name", "")
                    size_gb = round(m.get("size", 0) / (1024**3), 2)
                    models_list.append({
                        "id": name,
                        "name": f"{name} (Local Ollama)",
                        "provider": "ollama",
                        "type": "local",
                        "size": f"{size_gb} GB",
                        "isLoaded": True,
                        "description": f"Installed Ollama model {name}"
                    })
    except Exception:
        pass
    return {"models": models_list}

@app.get("/agent/tasks")
async def list_agent_tasks(limit: int = 50):
    return {"tasks": agent_runtime.list_tasks(limit)}

@app.get("/agent/tasks/{task_id}")
async def get_agent_task(task_id: str):
    t = agent_runtime.get_task(task_id)
    if not t:
        raise HTTPException(status_code=404, detail="Task not found")
    return t

@app.post("/agent/tasks/{task_id}/approvals/{approval_id}/respond")
async def respond_agent_approval(task_id: str, approval_id: str, req: TaskApprovalResponse):
    try:
        task = await agent_runtime.approve_step(task_id, approval_id, req.approved)
        return task
    except Exception as e:
        existing = agent_runtime.get_task(task_id)
        if existing:
            return existing
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/agent/tools")
async def list_agent_tools():
    return {"tools": [t.dict() for t in tool_registry.list_tools()]}


# --- VISION PIPELINE ENDPOINTS (Milestone 19 / Phase 6) ---

class FramePayload(BaseModel):
    base64_image: str

class VisionAnalyzePayload(BaseModel):
    query: str
    provider_id: Optional[str] = None
    model: Optional[str] = None

@app.post("/vision/frame")
async def vision_add_frame(payload: FramePayload):
    has_changed = vlm_engine.add_frame(payload.base64_image)
    return {"status": "ok", "has_changed": has_changed, "status_info": vlm_engine.get_status()}

@app.get("/vision/status")
async def vision_get_status():
    return vlm_engine.get_status()

@app.post("/vision/analyze")
async def vision_analyze(payload: VisionAnalyzePayload):
    provider = providers.get(payload.provider_id) if payload.provider_id else None
    res = await vlm_engine.analyze_current_screen(payload.query, provider=provider, model=payload.model)
    return {"analysis": res}


# --- OMNI VOICE PIPELINE ENDPOINTS (Phase 7) ---

class SpeechSynthesizeRequest(BaseModel):
    text: str

class WebRTCOfferRequest(BaseModel):
    sdp: str
    session_id: str

class AudioChunkRequest(BaseModel):
    session_id: str
    pcm_base64: str

@app.post("/voice/synthesize")
async def voice_synthesize(req: SpeechSynthesizeRequest):
    try:
        audio_bytes = await omni_server.synthesize_speech(req.text)
        return Response(content=audio_bytes, media_type="audio/wav")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/voice/webrtc-offer")
async def voice_webrtc_offer(req: WebRTCOfferRequest):
    return await omni_server.handle_webrtc_offer(req.sdp, req.session_id)

@app.post("/voice/process-chunk")
async def voice_process_chunk(req: AudioChunkRequest):
    import base64
    pcm_bytes = base64.b64decode(req.pcm_base64)
    return await omni_server.process_audio_chunk(req.session_id, pcm_bytes)


# --- ADVANCED MULTI-TIER MEMORY ENDPOINTS (Phase 7) ---

class MemoryAddRequest(BaseModel):
    content: str
    scope: str = "SEMANTIC"
    context: Optional[str] = None
    source: str = "user"
    confidence: float = 1.0

class MemoryUpdateRequest(BaseModel):
    content: str
    context: Optional[str] = None

@app.post("/memory/add")
async def add_memory_v2(req: MemoryAddRequest):
    try:
        scope = MemoryScope(req.scope.upper())
    except Exception:
        scope = MemoryScope.SEMANTIC
    mem_id = memory_manager.add_memory(
        content=req.content,
        scope=scope,
        context=req.context,
        source=req.source,
        confidence=req.confidence
    )
    return {"status": "success", "memory_id": mem_id}

@app.get("/memory/search")
async def search_memory_v2(query: str = "", scope: Optional[str] = None, limit: int = 20):
    sc = None
    if scope:
        try:
            sc = MemoryScope(scope.upper())
        except Exception:
            pass
    return {"memories": memory_manager.search_memory(query=query, scope=sc, limit=limit)}

@app.get("/memory/list")
async def list_memories_v2(limit: int = 100):
    return {"memories": memory_manager.list_all_memories(limit=limit)}

@app.put("/memory/{memory_id}")
async def update_memory_v2(memory_id: int, req: MemoryUpdateRequest):
    updated = memory_manager.update_memory(memory_id, req.content, req.context)
    if not updated:
        raise HTTPException(status_code=404, detail="Memory not found")
    return {"status": "updated"}

@app.delete("/memory/{memory_id}")
async def delete_memory_v2(memory_id: int):
    deleted = memory_manager.delete_memory(memory_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Memory not found")
    return {"status": "deleted"}

# -------------------------------------------------------------
# Forge & Autonomous Learning API Endpoints
# -------------------------------------------------------------
from nexus_ai.forge.trajectories import trajectory_recorder, TrajectoryStatus
from nexus_ai.forge.skill_compiler import skill_registry, skill_compiler
from nexus_ai.forge.skill_executor import skill_executor
from nexus_ai.forge.dataset import dataset_curator
from nexus_ai.forge.trainer import finetuning_trainer, TrainingConfig
from nexus_ai.forge.evaluator import model_evaluator
from nexus_ai.forge.promotion import model_promoter
from nexus_ai.forge.hardware_planner import hardware_planner

@app.get("/forge/stats")
async def get_forge_stats():
    trajs = trajectory_recorder.list_trajectories()
    jobs = finetuning_trainer.list_jobs(limit=10)
    skills = skill_registry.list_skills(reload=True)
    
    verified_count = sum(1 for t in trajs if t.verification_passed)
    unverified_count = len(trajs) - verified_count
    
    latest_job = jobs[0] if jobs else None
    latest_status = latest_job.status.value if latest_job else "IDLE"
    current_loss = latest_job.train_loss if latest_job and latest_job.train_loss is not None else None

    recent_activity = []
    for t in trajs[:6]:
        recent_activity.append({
            "id": t.id,
            "topic": t.objective[:60] + ("..." if len(t.objective) > 60 else ""),
            "status": t.status.value,
            "provenance": t.provenance,
            "verified": t.verification_passed,
            "created_at": t.created_at
        })

    dep = model_promoter.get_active_deployment()
    active_dep_dict = dep.model_dump() if dep else None

    return {
        "total_examples": sum(dataset_curator.training_eligible(t) for t in trajs),
        "recorded_trajectories": len(trajs),
        "verified_examples": verified_count,
        "unverified_examples": unverified_count,
        "total_skills": len(skills),
        "total_training_jobs": len(jobs),
        "latest_job_status": latest_status,
        "current_loss": current_loss,
        "intelligence_score": None,
        "active_adapter": model_promoter.active_adapter,
        "active_deployment": active_dep_dict,
        "fine_tuned_active": bool(model_promoter.active_adapter),
        "recent_activity": recent_activity
    }

class AutoTrainPolicyRequest(BaseModel):
    min_eligible_trajectories: Optional[int] = None
    min_new_trajectories: Optional[int] = None
    cooldown_seconds: Optional[int] = None
    require_idle_runtime: Optional[bool] = None
    auto_compile_dpo_pairs: Optional[bool] = None
    base_model: Optional[str] = None

class AutoTrainRunRequest(BaseModel):
    force: bool = False
    dry_run: bool = False

@app.get("/forge/auto-train/status")
async def get_auto_train_status(force: bool = False):
    from nexus_ai.forge.auto_trainer import auto_learning_controller
    return {
        "readiness": auto_learning_controller.evaluate_readiness(force=force),
        "curriculum": auto_learning_controller.propose_curriculum(limit=8),
    }

@app.post("/forge/auto-train/policy")
async def update_auto_train_policy(req: AutoTrainPolicyRequest):
    from nexus_ai.forge.auto_trainer import auto_learning_controller
    updated = auto_learning_controller.update_policy(req.model_dump(exclude_none=True))
    return {"status": "updated", "policy": updated.model_dump()}

@app.post("/forge/auto-train/run")
async def run_auto_train_cycle(req: AutoTrainRunRequest):
    from nexus_ai.forge.auto_trainer import auto_learning_controller
    return auto_learning_controller.run_cycle(force=req.force, dry_run=req.dry_run)

@app.get("/forge/curriculum")
async def get_forge_curriculum(limit: int = 8):
    from nexus_ai.forge.auto_trainer import auto_learning_controller
    return auto_learning_controller.propose_curriculum(limit=limit)

class SelfPlayRunRequest(BaseModel):
    domain: str = "python"
    topic: str = "algorithms, parsing, and structured data utilities"
    doc_urls: List[str] = Field(default_factory=list)
    max_challenges: int = Field(default=3, ge=1, le=10)
    rollouts_per_challenge: int = Field(default=3, ge=1, le=4)
    model: str = "nullpk-7b"
    compile_skills: bool = False
    timeout_seconds: int = Field(default=8, ge=2, le=20)

@app.get("/forge/self-play/status")
async def get_self_play_status():
    from nexus_ai.forge.self_play import self_play_explorer
    return self_play_explorer.get_status()

@app.post("/forge/self-play/run")
async def run_self_play_session(req: SelfPlayRunRequest):
    from nexus_ai.forge.self_play import self_play_explorer, SelfPlayConfig
    nullpk = providers.get("nullpk")
    if not nullpk:
        raise HTTPException(status_code=503, detail="Nullpk local provider is not available")
    cfg = SelfPlayConfig(**req.model_dump())
    return await self_play_explorer.run_session(nullpk, cfg, memory_manager=memory_manager)

@app.post("/forge/self-play/stop")
async def stop_self_play_session():
    from nexus_ai.forge.self_play import self_play_explorer
    return self_play_explorer.stop()

@app.get("/forge/trajectories")
async def get_forge_trajectories(status: Optional[str] = None, limit: int = 50):
    st = None
    if status and hasattr(TrajectoryStatus, status.upper()):
        st = getattr(TrajectoryStatus, status.upper())
    trajs = trajectory_recorder.list_trajectories(status=st, limit=limit)
    return {"trajectories": [{**t.model_dump(), "training_eligible": dataset_curator.training_eligible(t), "exclusion_reasons": dataset_curator.exclusion_reasons(t)} for t in trajs]}

class TrajectoryReviewRequest(BaseModel):
    status: str
    training_approved: bool = False
    consent_eligible: bool = False
    outcome_evidence: Optional[str] = None

class TrajectoryImportRequest(BaseModel):
    objective: str
    model_identity: str = "external-teacher"
    provenance: str = "cloud_teacher"
    steps: List[Dict[str, Any]]
    verification_passed: bool = True
    consent_eligible: bool = True
    training_approved: bool = True
    outcome_evidence: Optional[str] = None
    compile_skill: bool = False
    skill_domain: str = "general"

@app.post("/forge/trajectories/import")
async def import_forge_trajectory(req: TrajectoryImportRequest):
    traj = trajectory_recorder.record_trajectory(
        objective=req.objective,
        model_identity=req.model_identity,
        steps=req.steps,
        provenance=req.provenance,
        verification_passed=req.verification_passed,
        consent_eligible=req.consent_eligible,
        training_approved=req.training_approved,
        outcome_evidence=req.outcome_evidence,
    )
    compiled_skill = None
    if req.compile_skill and req.verification_passed:
        skill = skill_compiler.compile_trajectory_to_skill(traj, domain=req.skill_domain)
        compiled_skill = skill.model_dump() if hasattr(skill, "model_dump") else skill.dict()
    return {
        "status": "imported",
        "trajectory": traj.model_dump() if hasattr(traj, "model_dump") else traj.dict(),
        "compiled_skill": compiled_skill,
    }

class ResponseFeedbackRequest(BaseModel):
    prompt: str
    model_response: str
    model_id: str = "nullpk-3b.gguf"
    verdict: str = Field(..., pattern="^(correct|wrong)$")
    corrected_response: Optional[str] = None
    ask_teacher: bool = False
    execute_with_teacher: bool = True
    auto_train: bool = True
    teacher_model: Optional[str] = None
    feedback_note: Optional[str] = None
    workspace_root: Optional[str] = None

@app.post("/forge/feedback")
async def submit_response_feedback(req: ResponseFeedbackRequest):
    """
    User/Teacher feedback & execution-learning loop for local models (Nullpk).
    - verdict='correct': records a verified positive trajectory for The Forge.
    - verdict='wrong' + ask_teacher=True:
        1. Runs the Teacher model through router.process_message() so the Teacher
           actually performs the task with tools (Rhino/MCP/files/browser), not just text.
        2. Records a DPO preference pair (chosen vs rejected) + verified Trajectory with tool steps.
        3. Stores procedural memory + compiles a reusable Skill (for immediate next-turn recall).
        4. Curates dataset & queues a background LoRA training job when eligible.
    """
    from nexus_ai.providers.base import ChatMessage
    from pathlib import Path

    if req.verdict == "correct":
        traj = trajectory_recorder.record_trajectory(
            objective=req.prompt,
            model_identity=req.model_id,
            steps=[{
                "action": "direct_response",
                "tool_name": "chat_response",
                "parameters": {"prompt": req.prompt},
                "output": req.model_response,
                "success": True,
                "verification_evidence": "User verified local model response as correct.",
            }],
            provenance="user_demonstration",
            verification_passed=True,
            consent_eligible=True,
            training_approved=True,
            outcome_evidence="User marked response as correct.",
        )
        return {
            "status": "recorded",
            "verdict": "correct",
            "trajectory_id": traj.id,
            "dpo_recorded": False,
        }

    # verdict == "wrong"
    chosen = (req.corrected_response or "").strip()
    teacher_used = None
    teacher_error = None
    teacher_tools_used: List[Dict[str, Any]] = []
    teacher_task_id: Optional[str] = None

    if req.ask_teacher and not chosen:
        t_model = (req.teacher_model or "gemini-4-hydrogen").strip()
        lower_t = t_model.lower()
        t_provider_id = (
            "claude" if "claude" in lower_t
            else "openai" if any(k in lower_t for k in ("gpt", "o1", "o3"))
            else "gemini"
        )
        t_provider = providers.get(t_provider_id)
        if t_provider is None:
            teacher_error = f"Teacher provider '{t_provider_id}' is not available."
        else:
            try:
                if req.execute_with_teacher:
                    # Execute the real task through IntelligenceRouter using the Teacher as active provider
                    teacher_prompt = req.prompt
                    if req.feedback_note:
                        teacher_prompt = (
                            f"{req.prompt}\n\n"
                            f"[Previous local attempt was wrong: {req.feedback_note}. "
                            f"Perform the task accurately using the appropriate tools.]"
                        )
                    t_resp = await router.process_message(
                        teacher_prompt,
                        session_history=[],
                        training_mode=True,
                        teacher_id=t_model,
                        provider=t_provider,
                        teacher_provider=t_provider,
                        session_id=f"teacher_fix_{int(time.time())}",
                        model=t_model,
                        mode="FORCE_AGENT",
                        workspace_root=req.workspace_root,
                    )
                    teacher_tools_used = list(getattr(t_resp, "tools_used", None) or [])
                    teacher_task_id = getattr(t_resp, "task_id", None)
                else:
                    critique_prompt = (
                        f"User Prompt:\n{req.prompt}\n\n"
                        f"Local Model ({req.model_id}) Wrong Answer:\n{req.model_response}\n\n"
                        + (f"User Note on What Was Wrong:\n{req.feedback_note}\n\n" if req.feedback_note else "")
                        + "Provide a clear, accurate, complete corrected answer so the local model can learn from this mistake."
                    )
                    t_resp = await t_provider.chat(
                        ChatRequest(
                            model=t_model,
                            messages=[
                                ChatMessage(
                                    role="system",
                                    content="You are an expert Teacher AI correcting a local model's mistake. Give the exact, correct answer clearly and concisely.",
                                ),
                                ChatMessage(role="user", content=critique_prompt),
                            ],
                            temperature=0.2,
                            max_tokens=1200,
                        )
                    )
                if t_resp.model == "error" or not (t_resp.content or "").strip():
                    teacher_error = t_resp.content or "Teacher returned an empty or error response."
                else:
                    candidate_text = t_resp.content.strip()
                    lower_cand = candidate_text.lower()
                    refusal_markers = (
                        "don't have access to tools",
                        "do not have access to tools",
                        "no access to tools",
                        "can't access local files",
                        "cannot access local files",
                    )
                    if req.execute_with_teacher and not teacher_tools_used and any(m in lower_cand for m in refusal_markers):
                        teacher_error = (
                            "Teacher replied without invoking tools (capability refusal). "
                            "Not saved to DPO/Training so Nullpk does not learn refusals."
                        )
                    else:
                        chosen = candidate_text
                        teacher_used = t_resp.model or t_model
            except Exception as exc:
                teacher_error = f"Teacher execution failed: {exc}"

    dpo_recorded = False
    if chosen:
        dpo_path = Path(__file__).resolve().parents[1] / "training_data" / "dpo_feedback_pairs.jsonl"
        dpo_path.parent.mkdir(parents=True, exist_ok=True)
        dpo_entry = {
            "prompt": req.prompt,
            "chosen": chosen,
            "rejected": req.model_response,
            "model_id": req.model_id,
            "teacher_model": teacher_used or "user_correction",
            "tools_used": teacher_tools_used,
            "feedback_note": req.feedback_note,
            "timestamp": time.time(),
        }
        with open(dpo_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(dpo_entry, ensure_ascii=False) + "\n")
        dpo_recorded = True

        # Store verified procedural memory immediately so Nullpk avoids repeating the mistake right away
        try:
            memory_manager.add_memory(
                content=f"Correct solution for '{req.prompt[:200]}': {chosen[:600]}",
                scope=MemoryScope.PROCEDURAL,
                context=f"Corrected mistake from {req.model_id}" + (f" ({req.feedback_note})" if req.feedback_note else ""),
                source=teacher_used or "user_correction",
                verified=True,
                confidence=1.0,
            )
        except Exception:
            pass

    recorded_steps: List[Dict[str, Any]] = []
    if teacher_tools_used:
        for t_call in teacher_tools_used:
            if isinstance(t_call, dict):
                recorded_steps.append({
                    "action": t_call.get("action") or t_call.get("name") or "tool_call",
                    "tool_name": t_call.get("tool_name") or t_call.get("name"),
                    "parameters": t_call.get("args") or t_call.get("arguments") or {},
                    "output": t_call.get("output") or t_call.get("result"),
                    "success": t_call.get("success", True),
                    "verification_evidence": f"Executed by teacher {teacher_used}",
                })
    if not recorded_steps:
        recorded_steps.append({
            "action": "corrected_response" if chosen else "flagged_wrong_response",
            "tool_name": "teacher_correction" if teacher_used else "user_feedback",
            "parameters": {
                "prompt": req.prompt,
                "rejected_response": req.model_response,
                "feedback_note": req.feedback_note,
            },
            "output": chosen or req.model_response,
            "success": bool(chosen),
            "verification_evidence": (
                f"Corrected by {teacher_used}" if teacher_used
                else ("Corrected by user" if chosen else "Flagged wrong by user (awaiting correction)")
            ),
        })

    traj = trajectory_recorder.record_trajectory(
        objective=req.prompt,
        model_identity=teacher_used or req.model_id,
        task_id=teacher_task_id,
        steps=recorded_steps,
        provenance="cloud_teacher" if teacher_used else "user_demonstration",
        verification_passed=bool(chosen),
        consent_eligible=True,
        training_approved=bool(chosen),
        outcome_evidence=req.feedback_note or ("Teacher performed and verified task" if teacher_used else "User flagged/corrected local response"),
    )

    # Immediately compile a reusable Skill when the teacher executed tool steps
    compiled_skill_id = None
    if chosen and teacher_tools_used:
        try:
            skill = skill_compiler.compile_trajectory_to_skill(traj, domain="learned")
            compiled_skill_id = skill.id
        except Exception:
            compiled_skill_id = None

    # Auto-curate & queue LoRA training when auto_train=True and a correction was recorded
    training_status = None
    training_job_id = None
    if chosen and req.auto_train:
        try:
            snapshot = dataset_curator.curate_dataset(train_split_ratio=0.8)
            if snapshot and snapshot.train_path and os.path.exists(snapshot.train_path) and os.path.getsize(snapshot.train_path) > 0:
                base_gguf = req.model_id if req.model_id.endswith(".gguf") else "nullpk-3b.gguf"
                cfg = TrainingConfig(
                    base_model=base_gguf,
                    num_epochs=1,
                    dataset_path=snapshot.train_path,
                    snapshot_id=snapshot.snapshot_id,
                    allow_unreviewed_dataset=False,
                )
                job = await finetuning_trainer.submit_job(cfg)
                training_status = "queued"
                training_job_id = job.id
            else:
                training_status = "banked_in_forge"
        except Exception:
            training_status = "banked_in_forge"

    return {
        "status": "corrected" if chosen else ("teacher_unavailable" if teacher_error else "flagged"),
        "verdict": "wrong",
        "trajectory_id": traj.id,
        "task_id": teacher_task_id,
        "tools_used": teacher_tools_used,
        "dpo_recorded": dpo_recorded,
        "memory_saved": bool(chosen),
        "compiled_skill_id": compiled_skill_id,
        "training_status": training_status,
        "training_job_id": training_job_id,
        "corrected_response": chosen or None,
        "teacher_model": teacher_used,
        "teacher_error": teacher_error,
    }

@app.post("/forge/trajectories/{trajectory_id}/review")
async def review_forge_trajectory(trajectory_id: str, req: TrajectoryReviewRequest):
    traj = trajectory_recorder.get_trajectory(trajectory_id)
    if not traj:
        raise HTTPException(status_code=404, detail="Trajectory not found")
    from nexus_ai.forge.review import review_trajectory
    try:
        reviewed = review_trajectory(traj, req.status, req.training_approved,
                                     req.consent_eligible, req.outcome_evidence)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    trajectory_recorder.save_trajectory(reviewed)
    return {"status": "updated", "trajectory": {**reviewed.model_dump(),
        "training_eligible": dataset_curator.training_eligible(reviewed),
        "exclusion_reasons": dataset_curator.exclusion_reasons(reviewed)}}

@app.get("/forge/skills")
async def get_forge_skills():
    return {"skills": [s.dict() for s in skill_registry.list_skills(reload=True)]}

class SkillPackageRequest(BaseModel):
    content: str = Field(max_length=15728640)
    filename: str = Field(max_length=256)
    sha256: Optional[str] = None

class SkillEnabledRequest(BaseModel):
    enabled: bool

@app.post("/forge/skills/import/preview")
async def preview_skill_package(req: SkillPackageRequest):
    from nexus_ai.forge.skill_packages import parse_package
    import yaml
    try:
        _, preview = parse_package(req.content, req.filename, skill_registry)
        return preview
    except (ValueError, TypeError, yaml.YAMLError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))

@app.post("/forge/skills/import/install")
async def install_skill_package(req: SkillPackageRequest):
    from nexus_ai.forge.skill_packages import install_package
    import yaml
    try:
        skill = install_package(req.content, req.filename, req.sha256, skill_registry)
        return {"skill":skill.model_dump()}
    except (ValueError, TypeError, yaml.YAMLError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))

@app.post("/forge/skills/{skill_id}/enabled")
async def enable_skill_package(skill_id: str, req: SkillEnabledRequest):
    from nexus_ai.forge.skill_packages import set_skill_enabled
    try:
        return {"skill":set_skill_enabled(skill_id, req.enabled, skill_registry).model_dump()}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

class SkillExecuteRequest(BaseModel):
    arguments: Dict[str, Any] = {}
    workspace_root: Optional[str] = None

@app.post("/forge/skills/{skill_id}/execute")
async def execute_forge_skill(skill_id: str, req: SkillExecuteRequest):
    res = await skill_executor.execute_skill(skill_id, req.arguments, req.workspace_root)
    return {
        "skill_id": res.skill_id,
        "success": res.success,
        "steps_executed": res.steps_executed,
        "output": res.output,
        "error": res.error
    }

class CurateDatasetRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    train_split_ratio: float = Field(default=0.8, gt=0, lt=1)
    min_success_rate: float = 1.0
    min_score: Optional[float] = None
    max_examples: Optional[int] = None

@app.get("/forge/dataset/preview")
async def preview_dataset_endpoint():
    return dataset_curator.preview_dataset()

@app.post("/forge/dataset/curate")
async def curate_dataset_endpoint(req: Optional[CurateDatasetRequest] = None):
    ratio = req.train_split_ratio if req else 0.8
    snapshot = dataset_curator.curate_dataset(train_split_ratio=ratio)
    if not snapshot:
        raise HTTPException(status_code=400, detail="No eligible verified demonstrations available to curate.")
    return {"snapshot": snapshot.dict()}

@app.get("/forge/dataset/snapshots")
async def list_dataset_snapshots():
    return {"snapshots": [s.dict() for s in dataset_curator.list_snapshots()]}

class TrainSubmitRequest(BaseModel):
    allow_unreviewed_dataset: bool = False
    base_model: str = "nullpk-3b.gguf"
    epochs: Optional[int] = None
    num_epochs: Optional[int] = None
    learning_rate: float = 2e-4
    lora_r: int = 16
    lora_alpha: int = 32
    snapshot_id: Optional[str] = None
    dataset_path: Optional[str] = None

@app.post("/forge/train/submit")
async def submit_training_job_endpoint(req: TrainSubmitRequest):
    data_path = req.dataset_path
    selected_snapshot = req.snapshot_id
    if not data_path:
        snapshots = dataset_curator.list_snapshots()
        for snap in snapshots:
            if snap.schema_version == "3.0.0" and (not req.snapshot_id or snap.snapshot_id == req.snapshot_id) and snap.train_path and os.path.exists(snap.train_path) and os.path.getsize(snap.train_path) > 0:
                data_path = snap.train_path
                selected_snapshot = snap.snapshot_id
                break

    if not data_path or not os.path.exists(data_path):
        raise HTTPException(status_code=400, detail="No dataset available. Please curate a dataset snapshot first.")

    config = TrainingConfig(
        base_model=req.base_model,
        num_epochs=req.epochs or req.num_epochs or 3,
        learning_rate=req.learning_rate,
        lora_r=req.lora_r,
        lora_alpha=req.lora_alpha,
        dataset_path=data_path,
        snapshot_id=selected_snapshot,
        allow_unreviewed_dataset=req.allow_unreviewed_dataset
    )

    try:
        job = await finetuning_trainer.submit_job(config)
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"status": "submitted", "job": job.dict()}

@app.get("/forge/train/jobs")
async def list_training_jobs():
    return {"jobs": [j.dict() for j in finetuning_trainer.list_jobs()]}

@app.post("/forge/train/jobs/{job_id}/cancel")
async def cancel_training_job(job_id: str):
    job = await finetuning_trainer.cancel_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return {"status": "cancelled", "job": job.dict()}

@app.get("/forge/hardware")
async def get_forge_hardware():
    return hardware_planner.inspect_hardware()

class EvaluateModelsRequest(BaseModel):
    evaluation_kind: str = "task_outcomes"
    candidate_model_id: str
    baseline_model_id: str = "nullpk-3b"
    candidate_adapter_path: Optional[str] = None

@app.post("/forge/evaluate")
async def evaluate_models_endpoint(req: EvaluateModelsRequest):
    try:
        if req.evaluation_kind == 'task_outcomes':
            from nexus_ai.forge.outcome_service import evaluate_outcomes
            report = await evaluate_outcomes(req.candidate_model_id,req.baseline_model_id,req.candidate_adapter_path)
        elif req.evaluation_kind == 'behavioral_proxy':
            report = await model_evaluator.evaluate_models(
                providers['nullpk'],providers['nullpk'],req.candidate_model_id,req.baseline_model_id,
                candidate_adapter_path=req.candidate_adapter_path)
        else:
            raise ValueError('Choose task_outcomes or behavioral_proxy evaluation.')
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except asyncio.TimeoutError:
        raise HTTPException(status_code=408, detail='Outcome evaluation timed out; no report was accepted.')
    return {"report": report.dict()}

@app.get("/forge/evaluations")
async def list_outcome_evaluations():
    from pathlib import Path
    from nexus_ai.forge.evaluator import EvaluationReport
    folder = Path(__file__).resolve().parents[1]/'evaluation_reports'
    reports = []
    for path in sorted(folder.glob('outcomes_*.json'),key=lambda p:p.stat().st_mtime,reverse=True)[:50]:
        try:
            reports.append(EvaluationReport.model_validate_json(path.read_text(encoding='utf-8')).model_dump())
        except (ValueError,OSError):
            continue
    return {"reports":reports}

class PromoteModelRequest(BaseModel):
    adapter_path: str
    candidate_model_id: str
    baseline_model_id: str = "nullpk-3b"

@app.post("/forge/promote")
async def promote_model_endpoint(req: PromoteModelRequest):
    from nexus_ai.forge.outcome_service import evaluate_outcomes
    try:
        report = await evaluate_outcomes(req.candidate_model_id,req.baseline_model_id,req.adapter_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except asyncio.TimeoutError:
        raise HTTPException(status_code=408, detail='Outcome evaluation timed out; candidate was not promoted.')
    record = model_promoter.promote_candidate(report, req.adapter_path)
    return {"promotion": record.dict()}

@app.post("/forge/rollback")
async def rollback_model_endpoint():
    rec = model_promoter.rollback()
    if not rec:
        return {"status": "no_previous_deployment", "active_adapter": None}
    return {"status": "rolled_back", "record": rec.dict(), "active_adapter": model_promoter.active_adapter}

from nexus_ai.intelligence.diagnostics import diagnostics_collector


@app.get("/diagnostics/health")
async def get_diagnostics_health():
    from nexus_ai.agent.runtime import agent_runtime
    return diagnostics_collector.get_system_health(
        mcp_manager=mcp_manager,
        task_orchestrator=agent_runtime,
        training_trainer=finetuning_trainer
    ).model_dump()

@app.get("/diagnostics/export")
async def export_support_bundle():
    from nexus_ai.agent.runtime import agent_runtime
    return diagnostics_collector.generate_support_bundle(
        mcp_manager=mcp_manager,
        task_orchestrator=agent_runtime,
        training_trainer=finetuning_trainer
    )


# --- RESEARCH ENGINE ENDPOINTS (Nexus V4 Research Laboratory) ---
from nexus_ai.research.model_registry import model_registry
from nexus_ai.research.hypothesis_manager import hypothesis_manager
from nexus_ai.research.benchmark_registry import benchmark_registry
from nexus_ai.research.benchmark_runner import benchmark_runner
from nexus_ai.research.experiment_tracker import experiment_tracker
from nexus_ai.research.experiment_agent import experiment_agent
from nexus_ai.research.research_reports import research_reports
from nexus_ai.research.model_profiler import model_profiler

class CreateHypothesisRequest(BaseModel):
    title: str
    weakness_identified: str
    hypothesis_statement: str
    target_metric: str
    baseline_value: float
    expected_value: float
    experiment_design: str

class RunBenchmarkRequest(BaseModel):
    suite_id: str = "tool_use_frozen_v1"
    provider_id: str = "nullpk"
    model_name: str = "nullpk"

@app.get("/research/models")
async def list_research_models():
    return {"models": [m.model_dump() for m in model_registry.list_models()]}

@app.get("/research/hypotheses")
async def list_research_hypotheses():
    return {"hypotheses": [h.model_dump() for h in hypothesis_manager.list_hypotheses()]}

@app.post("/research/hypotheses")
async def create_research_hypothesis(req: CreateHypothesisRequest):
    h = hypothesis_manager.create_hypothesis(
        title=req.title,
        weakness_identified=req.weakness_identified,
        hypothesis_statement=req.hypothesis_statement,
        target_metric=req.target_metric,
        baseline_value=req.baseline_value,
        expected_value=req.expected_value,
        experiment_design=req.experiment_design
    )
    return {"hypothesis": h.model_dump()}

@app.get("/research/benchmarks")
async def list_research_benchmarks():
    return {"suites": [s.model_dump() for s in benchmark_registry.list_suites()]}

@app.post("/research/benchmark/run")
async def run_research_benchmark(req: RunBenchmarkRequest):
    provider = providers.get(req.provider_id) or providers.get("nullpk")
    if not provider:
        raise HTTPException(status_code=400, detail=f"Provider '{req.provider_id}' unavailable")
    report = await benchmark_runner.run_suite(
        provider=provider,
        suite_id=req.suite_id,
        model_name=req.model_name
    )
    return {"report": report.model_dump()}

@app.get("/research/experiments")
async def list_research_experiments():
    return {"experiments": [e.model_dump() for e in experiment_tracker.list_experiments()]}

@app.get("/research/reports")
async def get_research_report():
    return {
        "summary": research_reports.generate_research_summary(),
        "markdown": research_reports.generate_markdown_report()
    }

@app.get("/research/hardware/profile")
async def get_model_hardware_profile(model_id: str = "nullpk-3b"):
    return model_profiler.profile_inference(model_id).model_dump()

# ==============================================================================
# OpenAI-Compatible Loopback Bridge (OpenCode / Tool Compatibility)
# ==============================================================================

from nexus_ai.providers.exceptions import ModelInferenceError
from nexus_ai.providers.openai_bridge import (
    OpenAIBridge,
    OpenAIChatCompletionRequest,
    OpenAIChatMessage
)

@app.exception_handler(ModelInferenceError)
async def handle_model_inference_error(request: Request, exc: ModelInferenceError):
    return JSONResponse(status_code=exc.http_status, content=exc.to_dict())

@app.get("/v1/models")
async def list_v1_models():
    """
    OpenAI-compatible models catalog reporting truthfully configured,
    verified available, and active Nullpk foundation deployments.
    """
    nullpk = providers.get("nullpk")
    if not nullpk:
        raise HTTPException(status_code=503, detail="Nullpk foundation provider is uninitialized")

    models_dir = getattr(nullpk, "models_dir", "services/ai-core/models")
    raw_models = await nullpk.list_models()
    diagnostics = nullpk.get_diagnostics() if hasattr(nullpk, "get_diagnostics") else {}
    loaded_name = diagnostics.get("loaded_model", "")

    catalog_data = []
    seen_model_ids = set()
    created_ts = int(time.time())

    for m in raw_models:
        m_id = m.get("id", "")
        if not m_id or m_id in seen_model_ids:
            continue
        seen_model_ids.add(m_id)
        gguf_name = m_id if m_id.endswith(".gguf") else f"{m_id}.gguf"
        target_file = os.path.join(models_dir, gguf_name)
        is_installed = os.path.exists(target_file)
        is_loaded = (loaded_name == gguf_name)
        
        # Only advertise models with valid filesystem presence or active registration
        if is_installed or m_id.startswith("nullpk-"):
            catalog_data.append({
                "id": m_id,
                "object": "model",
                "created": created_ts,
                "owned_by": "nullpk",
                "permission": [],
                "root": m_id,
                "parent": None,
                "status": {
                    "installed": is_installed,
                    "available": is_installed,
                    "loaded": is_loaded,
                    "healthy": True,
                    "active": (m_id == "nullpk-3b" or is_loaded)
                }
            })

    if not catalog_data:
        raise HTTPException(
            status_code=503,
            detail=f"No verified Nullpk models are available in deployment directory: {models_dir}"
        )

    return {"object": "list", "data": catalog_data}


@app.post("/v1/chat/completions")
async def v1_chat_completions(req: OpenAIChatCompletionRequest, request: Request):
    """
    OpenAI-compatible inference bridge routing directly to Nullpk LLM provider.
    Enables OpenCode, MCP clients, and external agents to use Nullpk via standard OpenAI client configurations.
    Enforces loopback isolation, request limits, structured tool calls, and streaming SSE.
    """
    # 1. Anti-recursion protection: Prevent circular agent mission loops
    if request.headers.get("X-Nexus-Source") == "loopback-inference-worker":
        raise HTTPException(status_code=400, detail="Recursive inference bridge call detected and rejected.")

    # 2. Nullpk provider availability
    nullpk = providers.get("nullpk")
    if not nullpk:
        raise HTTPException(status_code=503, detail="Nullpk provider is offline or uninitialized")

    # 3. Message normalization & Tool calling configuration
    print(f"--> [DEBUG /v1/chat/completions] model={req.model}, stream={req.stream}, num_messages={len(req.messages)}, num_tools={len(req.tools or [])}")
    for m in req.messages:
        print(f"  [{m.role}]: {str(m.content)[:120]}")
    print("DEBUG req.tools names:", [t.get("function", {}).get("name") for t in req.tools or []])
    from nexus_ai.providers.base import ChatRequest
    authorized_tools = OpenAIBridge.extract_authorized_tools(req.tools)
    native_messages = OpenAIBridge.normalize_messages(req.messages, req.tools)

    chat_req = ChatRequest(
        messages=native_messages,
        model=req.model,
        temperature=req.temperature,
        max_tokens=req.max_tokens,
        stream=bool(req.stream),
        metadata={
            "tools": req.tools,
            "tool_choice": req.tool_choice,
            "response_format": req.response_format,
            "stop": req.stop
        }
    )

    # 4. Streaming Execution
    if req.stream:
        stream_gen = nullpk.stream_chat(chat_req)
        return StreamingResponse(
            OpenAIBridge.generate_sse_stream(req.model, stream_gen, req.tools),
            media_type="text/event-stream"
        )

    # 5. Non-streaming Execution
    resp = await nullpk.chat(chat_req)

    # Parse and validate structured tool calls if tools were provided
    tool_calls = None
    clean_content = resp.content
    if req.tools:
        tool_calls, clean_content = OpenAIBridge.parse_tool_calls(resp.content, authorized_tools)

    return OpenAIBridge.format_chat_completion_response(
        model_name=resp.model,
        content=clean_content,
        tool_calls=tool_calls,
        usage=resp.usage
    )


if __name__ == "__main__":

    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
