import os
import struct
import tempfile
import pytest
from nexus_ai.vision.vlm import VLMContextEngine
from nexus_ai.tools.builtin.cad_tools import (
    execute_cad_inspect_stl,
    execute_cad_fusion360_bridge,
    execute_cad_freecad_script
)
from nexus_ai.tools.registry import tool_registry

class MockVisionProvider:
    async def chat_multimodal(self, prompt: str, image_base64: str, model: str = None) -> str:
        return f"Verified analysis for: {prompt} (image length: {len(image_base64)})"

@pytest.mark.asyncio
async def test_vlm_engine_frame_management():
    engine = VLMContextEngine(max_frames=3)
    
    # Adding frames
    changed1 = engine.add_frame("base64_frame_1_content_data_a")
    assert changed1 is True
    assert engine.get_status()["buffered_frames"] == 1
    
    # Duplicate frame
    changed2 = engine.add_frame("base64_frame_1_content_data_a")
    assert changed2 is False
    assert engine.get_status()["buffered_frames"] == 2
    
    # Fill buffer past limit
    engine.add_frame("frame_3")
    engine.add_frame("frame_4")
    assert engine.get_status()["buffered_frames"] == 3
    assert engine.get_latest_frame() == "frame_4"

@pytest.mark.asyncio
async def test_vlm_analysis_honest_reporting():
    engine = VLMContextEngine(max_frames=5)
    
    # When empty
    res_empty = await engine.analyze_current_screen("What is this?")
    assert "No recent visual context available" in res_empty
    
    # When frame present but no provider
    engine.add_frame("sample_pixel_data")
    res_no_prov = await engine.analyze_current_screen("What is this?", provider=None)
    assert "Vision Analysis Unavailable" in res_no_prov
    # Ensure no old fake mock text is present
    assert "Based on the screen, you are looking at a code editor" not in res_no_prov
    
    # When provider is supplied
    prov = MockVisionProvider()
    res_prov = await engine.analyze_current_screen("Inspect dialog", provider=prov)
    assert "Verified analysis for: Inspect dialog" in res_prov

def create_test_binary_stl(triangles):
    """Generates a valid binary STL byte sequence for testing."""
    header = b"Nexus Test STL Binary Export" + b"\x00" * (80 - len(b"Nexus Test STL Binary Export"))
    num_triangles = len(triangles)
    data = bytearray(header)
    data.extend(struct.pack("<I", num_triangles))
    for t in triangles:
        # normal (3 floats), v1 (3 floats), v2 (3 floats), v3 (3 floats), attr (unsigned short)
        normal = (0.0, 0.0, 1.0)
        v1, v2, v3 = t
        facet = struct.pack(
            "<12fH",
            normal[0], normal[1], normal[2],
            v1[0], v1[1], v1[2],
            v2[0], v2[1], v2[2],
            v3[0], v3[1], v3[2],
            0
        )
        data.extend(facet)
    return bytes(data)

@pytest.mark.asyncio
async def test_cad_stl_inspection():
    # Construct a simple triangular face (10mm x 20mm)
    triangles = [
        ((0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (0.0, 20.0, 0.0)),
        ((10.0, 0.0, 0.0), (10.0, 20.0, 0.0), (0.0, 20.0, 0.0)),
    ]
    stl_bytes = create_test_binary_stl(triangles)
    
    with tempfile.NamedTemporaryFile(suffix=".stl", delete=False) as f:
        f.write(stl_bytes)
        tmp_stl = f.name
        
    try:
        workspace_dir = os.path.dirname(tmp_stl)
        res = await execute_cad_inspect_stl({"file_path": tmp_stl}, workspace_root=workspace_dir)
        assert res["format"] == "Binary STL"
        assert res["triangle_count"] == 2
        assert res["dimensions_mm"]["width_x"] == 10.0
        assert res["dimensions_mm"]["depth_y"] == 20.0
        assert res["file_size_bytes"] == len(stl_bytes)
    finally:
        if os.path.exists(tmp_stl):
            os.remove(tmp_stl)

@pytest.mark.asyncio
async def test_cad_bridge_offline_reporting():
    # Calling Fusion 360 bridge when port 44000 is not running must report offline status
    res = await execute_cad_fusion360_bridge({"action": "ping"})
    assert res["status"] == "unavailable"
    assert "Fusion 360 Bridge Offline" in res["error"]

@pytest.mark.asyncio
async def test_cad_tools_registered_in_registry():
    tools = {t.name: t for t in tool_registry.list_tools()}
    assert "cad_inspect_stl" in tools
    assert "cad_fusion360_bridge" in tools
    assert "cad_freecad_script" in tools
    assert "cad_blender_script" in tools
    assert "cad_blender_render_preview" in tools
    assert tools["cad_inspect_stl"].permission_tier == "READ_ONLY"
    assert tools["cad_fusion360_bridge"].permission_tier == "SENSITIVE"
    assert tools["cad_blender_script"].permission_tier == "SENSITIVE"
    assert tools["cad_blender_render_preview"].permission_tier == "SENSITIVE"


@pytest.mark.asyncio
async def test_cad_ascii_stl_inspection(tmp_path):
    ascii_stl = (
        "solid box\n"
        "facet normal 0 0 1\n"
        " outer loop\n"
        "  vertex 0 0 0\n"
        "  vertex 15 0 0\n"
        "  vertex 0 25 0\n"
        " endloop\n"
        "endfacet\n"
        "endsolid box\n"
    )
    stl_file = tmp_path / "sample_ascii.stl"
    stl_file.write_text(ascii_stl, encoding="utf-8")
    res = await execute_cad_inspect_stl({"file_path": str(stl_file)}, workspace_root=str(tmp_path))
    assert res["format"] == "ASCII STL"
    assert res["triangle_count"] == 1
    assert res["dimensions_mm"] == {"width_x": 15.0, "depth_y": 25.0, "height_z": 0.0}
    assert res["is_watertight_manifold"] is False


@pytest.mark.asyncio
async def test_teacher_error_does_not_poison_forge_or_memory(tmp_path):
    from nexus_ai.agent.router import IntelligenceRouter
    from nexus_ai.agent.memory import MemoryManager
    from nexus_ai.rag.store import VectorStore
    from nexus_ai.mcp.manager import MCPManager
    from nexus_ai.providers.base import LLMProvider, ChatRequest, ChatResponse
    import nexus_ai.forge.trajectories as trmod

    class DummyStudent(LLMProvider):
        id = "nullpk"
        name = "Nullpk"
        async def chat(self, request: ChatRequest) -> ChatResponse:
            return ChatResponse(content="Local fallback answer.", model="nullpk-3b")
        async def stream_chat(self, request: ChatRequest):
            yield "Local fallback answer."
        async def list_models(self):
            return []
        def supports_tools(self) -> bool:
            return False

    class FailingTeacher(LLMProvider):
        id = "gemini"
        name = "Google Gemini"
        async def chat(self, request: ChatRequest) -> ChatResponse:
            return ChatResponse(content="Google Gemini API error: 402 credits depleted", model="error")
        async def stream_chat(self, request: ChatRequest):
            yield "error"
        async def list_models(self):
            return []
        def supports_tools(self) -> bool:
            return False

    orig_rec = trmod.trajectory_recorder
    trmod.trajectory_recorder = trmod.TrajectoryRecorder(str(tmp_path / "traj.db"))
    try:
        vec = VectorStore(db_path=str(tmp_path / "vec"))
        router = IntelligenceRouter(
            memory_manager=MemoryManager(db_path=str(tmp_path / "mem.db")),
            vector_store=vec,
            mcp_manager=MCPManager(config_file=str(tmp_path / "mcp.json")),
            default_provider=DummyStudent(),
            default_teacher_provider=FailingTeacher(),
        )
        resp = await router.process_message(
            "@teacher Explain PETG print settings",
            training_mode=True,
            teacher_id="gemini",
        )
        assert "Solved by Teacher" not in resp.content
        assert "Teacher notice" in resp.content
        assert "Local fallback answer." in resp.content
        assert len(trmod.trajectory_recorder.list_trajectories()) == 0
        assert vec.collection.count() == 0
    finally:
        trmod.trajectory_recorder = orig_rec


@pytest.mark.asyncio
async def test_teacher_success_recalls_in_paraphrased_followup(tmp_path):
    from nexus_ai.agent.router import IntelligenceRouter
    from nexus_ai.agent.memory import MemoryManager
    from nexus_ai.rag.store import VectorStore
    from nexus_ai.mcp.manager import MCPManager
    from nexus_ai.providers.base import LLMProvider, ChatRequest, ChatResponse
    import nexus_ai.forge.trajectories as trmod

    seen_prompts = []

    class CaptureStudent(LLMProvider):
        id = "nullpk"
        name = "Nullpk"
        async def chat(self, request: ChatRequest) -> ChatResponse:
            seen_prompts.append(request.messages[0].content)
            return ChatResponse(content="Student reply.", model="nullpk-3b")
        async def stream_chat(self, request: ChatRequest):
            yield "Student reply."
        async def list_models(self):
            return []
        def supports_tools(self) -> bool:
            return False

    class GoodTeacher(LLMProvider):
        id = "gemini"
        name = "Google Gemini"
        async def chat(self, request: ChatRequest) -> ChatResponse:
            return ChatResponse(content="Use 1.2mm to 1.6mm wall thickness (3-4 perimeters) for PETG with a 0.4mm nozzle.", model="gemini-2.5-flash")
        async def stream_chat(self, request: ChatRequest):
            yield "ok"
        async def list_models(self):
            return []
        def supports_tools(self) -> bool:
            return False

    orig_rec = trmod.trajectory_recorder
    trmod.trajectory_recorder = trmod.TrajectoryRecorder(str(tmp_path / "traj.db"))
    try:
        vec = VectorStore(db_path=str(tmp_path / "vec"))
        router = IntelligenceRouter(
            memory_manager=MemoryManager(db_path=str(tmp_path / "mem.db")),
            vector_store=vec,
            mcp_manager=MCPManager(config_file=str(tmp_path / "mcp.json")),
            default_provider=CaptureStudent(),
            default_teacher_provider=GoodTeacher(),
        )
        resp1 = await router.process_message(
            "@teacher What is the recommended wall thickness in mm for a PETG 3D printed lamp shade using a 0.4mm nozzle?",
            training_mode=True,
            teacher_id="gemini",
        )
        assert "Solved by Teacher" in resp1.content
        trajs = trmod.trajectory_recorder.list_trajectories()
        assert len(trajs) == 1
        assert not trajs[0].objective.lower().startswith("@teacher")

        await router.process_message(
            "What wall thickness should my PETG lamp shade have with a 0.4mm nozzle?",
            training_mode=False,
        )
        assert "1.2mm to 1.6mm" in seen_prompts[-1]
    finally:
        trmod.trajectory_recorder = orig_rec


@pytest.mark.asyncio
async def test_cad_blender_script_and_preview_pipeline(tmp_path):
    from nexus_ai.tools.builtin.cad_tools import (
        execute_cad_blender_script,
        execute_cad_blender_render_preview,
        find_blender_executable,
    )
    if not find_blender_executable():
        pytest.skip("Blender not installed on this machine")

    script_path = tmp_path / "make_cylinder.py"
    script_path.write_text(
        "import bpy, os\n"
        "bpy.ops.wm.read_factory_settings(use_empty=True)\n"
        "bpy.ops.mesh.primitive_cylinder_add(radius=10, depth=30, location=(0, 0, 15))\n"
        "out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'part.stl')\n"
        "if hasattr(bpy.ops.wm, 'stl_export'):\n"
        "    bpy.ops.wm.stl_export(filepath=out)\n"
        "else:\n"
        "    bpy.ops.export_mesh.stl(filepath=out)\n",
        encoding="utf-8",
    )
    res = await execute_cad_blender_script(
        {"script_path": str(script_path), "expected_output": "part.stl"},
        workspace_root=str(tmp_path),
    )
    assert res["status"] == "success"
    assert res["mesh_report"]["is_watertight_manifold"] is True
    assert res["mesh_report"]["dimensions_mm"]["height_z"] == 30.0

    prev = await execute_cad_blender_render_preview(
        {"mesh_path": "part.stl"},
        workspace_root=str(tmp_path),
    )
    assert prev["status"] == "success"
    assert os.path.exists(prev["preview_png"])
    assert prev["preview_size_bytes"] > 1000
