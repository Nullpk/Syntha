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
    assert tools["cad_inspect_stl"].permission_tier == "READ_ONLY"
    assert tools["cad_fusion360_bridge"].permission_tier == "SENSITIVE"
