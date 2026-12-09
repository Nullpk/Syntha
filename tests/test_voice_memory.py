import os
import tempfile
import pytest
from nexus_ai.voice.realtime import OmniModeServer
from nexus_ai.agent.memory import MemoryManager, MemoryScope

@pytest.mark.asyncio
async def test_voice_webrtc_transparent_status():
    server = OmniModeServer()
    # Handle offer when aiortc is not present in venv
    res = await server.handle_webrtc_offer("dummy_sdp_offer", "session_123")
    # Must never return the fake static string ("v=0\r\no=- 46117329241857...")
    assert "v=0" not in str(res)
    assert res["session_id"] == "session_123"
    assert res["status"] in {"ready", "unsupported_transport"}

@pytest.mark.asyncio
async def test_voice_vad_and_pcm_stream():
    server = OmniModeServer()
    # Test silence (all zeros PCM)
    silence = b"\x00" * 1024
    res_silence = await server.process_audio_chunk("session_abc", silence)
    assert res_silence["rx_bytes"] == 1024
    assert res_silence["is_speaking"] is False
    
    # Test loud signal
    loud_pcm = b"\x7f\x7f" * 512
    res_loud = await server.process_audio_chunk("session_abc", loud_pcm)
    assert res_loud["rx_bytes"] == 2048


@pytest.mark.asyncio
async def test_voice_local_whisper_offline_transcription():
    import io
    import wave
    server = OmniModeServer()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x00" * 8000)
    text = await server.transcribe_audio(buf.getvalue(), filename="silence.wav")
    assert isinstance(text, str)

@pytest.mark.asyncio
async def test_memory_multi_scope_crud():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        tmp_db = f.name
        
    try:
        mem_mgr = MemoryManager(db_path=tmp_db)
        
        # 1. Add working, episodic, semantic, procedural memories
        id_sem = mem_mgr.add_memory("User prefers dark theme", scope=MemoryScope.SEMANTIC)
        id_epi = mem_mgr.add_memory("Ran test suite on build 42", scope=MemoryScope.EPISODIC)
        id_proc = mem_mgr.add_memory("To export STL: open model -> click export -> select binary STL", scope=MemoryScope.PROCEDURAL)
        
        assert id_sem > 0
        assert id_epi > 0
        assert id_proc > 0
        
        # 2. Search by scope
        sem_mems = mem_mgr.search_memory("dark", scope=MemoryScope.SEMANTIC)
        assert len(sem_mems) == 1
        assert sem_mems[0]["content"] == "User prefers dark theme"
        
        # 3. Global search
        all_results = mem_mgr.search_memory("export")
        assert len(all_results) == 1
        assert all_results[0]["scope"] == "PROCEDURAL"
        
        # 4. Update memory
        updated = mem_mgr.update_memory(id_sem, "User prefers OLED black theme")
        assert updated is True
        fetched = mem_mgr.search_memory("OLED")
        assert len(fetched) == 1
        assert fetched[0]["content"] == "User prefers OLED black theme"
        
        # 5. Delete memory
        deleted = mem_mgr.delete_memory(id_sem)
        assert deleted is True
        after_delete = mem_mgr.search_memory("OLED")
        assert len(after_delete) == 0
        
        # 6. Legacy backward-compatibility check
        legacy_facts = mem_mgr.get_relevant_facts()
        assert any("build 42" in f for f in legacy_facts)
        
    finally:
        if os.path.exists(tmp_db):
            os.remove(tmp_db)

@pytest.mark.asyncio
async def test_memory_knowledge_graph_storage():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        tmp_db = f.name
        
    try:
        mem_mgr = MemoryManager(db_path=tmp_db)
        
        class MockLLM:
            async def generate(self, prompt: str) -> str:
                return """
                {
                  "entities": [
                    {"name": "Nexus", "type": "Project"},
                    {"name": "User", "type": "Person"}
                  ],
                  "relationships": [
                    {"source": "User", "target": "Nexus", "relation": "CREATES"}
                  ]
                }
                """
                
        await mem_mgr.extract_and_store_graph("Conversation: User is creating Nexus AI OS", MockLLM())
        
        graph = mem_mgr.get_graph()
        assert len(graph["entities"]) == 2
        entity_names = [e["name"] for e in graph["entities"]]
        assert "Nexus" in entity_names
        assert "User" in entity_names
        assert len(graph["relationships"]) == 1
        assert graph["relationships"][0]["relation"] == "CREATES"
    finally:
        if os.path.exists(tmp_db):
            os.remove(tmp_db)
