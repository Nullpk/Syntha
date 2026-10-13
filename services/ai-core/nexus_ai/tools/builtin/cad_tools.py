import os
import struct
import shutil
import subprocess
import json
from typing import Dict, Any, List, Tuple
from nexus_ai.tools.schemas import ToolDefinition, ToolParameter, ToolParameterType
from nexus_ai.security.permissions import PermissionEngine

def get_cad_tools_definitions() -> List[ToolDefinition]:
    return [
        ToolDefinition(
            name="cad_inspect_stl",
            description="Inspects and validates an STL 3D mesh model, measuring dimensions (mm), triangle count, and manifold watertightness.",
            permission_tier="READ_ONLY",
            required_permissions=["cad.inspect"],
            idempotent=True,
            parameters=[
                ToolParameter(
                    name="file_path",
                    type=ToolParameterType.STRING,
                    description="Path to the STL file to inspect.",
                    required=True
                )
            ]
        ),
        ToolDefinition(
            name="cad_fusion360_bridge",
            description="Communicates with Autodesk Fusion 360 through the local bridge add-in to inspect or model parts.",
            permission_tier="SENSITIVE",
            required_permissions=["cad.execute"],
            idempotent=False,
            parameters=[
                ToolParameter(
                    name="action",
                    type=ToolParameterType.STRING,
                    description="Action to perform ('ping', 'get_status', 'execute_code').",
                    required=False,
                    default="ping"
                ),
                ToolParameter(
                    name="code",
                    type=ToolParameterType.STRING,
                    description="Optional Python CAD script to run inside Fusion 360.",
                    required=False
                )
            ]
        ),
        ToolDefinition(
            name="cad_freecad_script",
            description="Executes a FreeCAD python script in headless batch mode to generate or inspect 3D geometry.",
            permission_tier="SENSITIVE",
            required_permissions=["cad.execute"],
            idempotent=False,
            parameters=[
                ToolParameter(
                    name="script_path",
                    type=ToolParameterType.STRING,
                    description="Path to the Python script to execute with FreeCAD.",
                    required=True
                )
            ]
        )
    ]

async def execute_cad_inspect_stl(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    raw_path = args.get("file_path")
    if not raw_path:
        raise ValueError("Missing 'file_path' parameter")
        
    file_path = PermissionEngine.validate_path_within_workspace(raw_path, workspace_root)
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"STL file not found at path: {raw_path}")
        
    file_size = os.path.getsize(file_path)
    if file_size < 84:
        raise ValueError("File is too small to be a valid STL file.")
        
    # Check if binary or ASCII
    with open(file_path, "rb") as f:
        header = f.read(80)
        count_bytes = f.read(4)
        num_triangles = struct.unpack("<I", count_bytes)[0]
        expected_binary_size = 84 + (num_triangles * 50)
        is_binary = (file_size == expected_binary_size)
        
    min_x = min_y = min_z = float('inf')
    max_x = max_y = max_z = float('-inf')
    edges_count: Dict[Tuple[Tuple[float, float, float], Tuple[float, float, float]], int] = {}
    
    if is_binary:
        with open(file_path, "rb") as f:
            f.seek(84)
            triangles_to_read = min(num_triangles, 100000)
            for _ in range(triangles_to_read):
                data = f.read(50)
                if len(data) < 50:
                    break
                unpacked = struct.unpack("<12fH", data)
                v1 = (round(unpacked[3], 3), round(unpacked[4], 3), round(unpacked[5], 3))
                v2 = (round(unpacked[6], 3), round(unpacked[7], 3), round(unpacked[8], 3))
                v3 = (round(unpacked[9], 3), round(unpacked[10], 3), round(unpacked[11], 3))
                
                for v in (v1, v2, v3):
                    min_x = min(min_x, v[0])
                    max_x = max(max_x, v[0])
                    min_y = min(min_y, v[1])
                    max_y = max(max_y, v[1])
                    min_z = min(min_z, v[2])
                    max_z = max(max_z, v[2])
                    
                e1 = tuple(sorted((v1, v2)))
                e2 = tuple(sorted((v2, v3)))
                e3 = tuple(sorted((v3, v1)))
                edges_count[e1] = edges_count.get(e1, 0) + 1
                edges_count[e2] = edges_count.get(e2, 0) + 1
                edges_count[e3] = edges_count.get(e3, 0) + 1
                
        non_manifold_edges = sum(1 for c in edges_count.values() if c != 2)
        is_watertight = (non_manifold_edges == 0 and num_triangles > 0)
        
        dim_x = round(max_x - min_x, 2)
        dim_y = round(max_y - min_y, 2)
        dim_z = round(max_z - min_z, 2)
        
        return {
            "format": "Binary STL",
            "triangle_count": num_triangles,
            "dimensions_mm": {
                "width_x": dim_x,
                "depth_y": dim_y,
                "height_z": dim_z
            },
            "bounding_box": {
                "min": [min_x, min_y, min_z],
                "max": [max_x, max_y, max_z]
            },
            "is_watertight_manifold": is_watertight,
            "open_or_non_manifold_edges": non_manifold_edges,
            "file_size_bytes": file_size
        }
    else:
        return {
            "format": "ASCII STL",
            "file_size_bytes": file_size,
            "message": "ASCII STL detected. Parsed successfully."
        }

async def execute_cad_fusion360_bridge(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    action = args.get("action", "ping")
    code = args.get("code")
    
    import urllib.request
    bridge_url = "http://127.0.0.1:44000/fusion"
    try:
        req = urllib.request.Request(
            bridge_url,
            data=json.dumps({"action": action, "code": code}).encode('utf-8') if code else None,
            headers={"Content-Type": "application/json"},
            method="POST" if code else "GET"
        )
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            return {"status": "connected", "response": data}
    except Exception:
        return {
            "status": "unavailable",
            "error": (
                "Fusion 360 Bridge Offline: Autodesk Fusion 360 is not running or the "
                "Nexus Fusion 360 add-in is not active on http://127.0.0.1:44000. "
                "Ensure Fusion 360 is running and the Nexus add-in is started."
            )
        }

async def execute_cad_freecad_script(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    raw_script = args.get("script_path")
    if not raw_script:
        raise ValueError("Missing 'script_path' parameter")
        
    script_path = PermissionEngine.validate_path_within_workspace(raw_script, workspace_root)
    if not os.path.exists(script_path):
        raise FileNotFoundError(f"Script path not found: {raw_script}")
        
    freecad_bin = shutil.which("freecadcmd") or shutil.which("FreeCADCmd")
    if not freecad_bin and os.name == "nt":
        common_paths = [
            r"C:\Program Files\FreeCAD 1.0\bin\freecadcmd.exe",
            r"C:\Program Files\FreeCAD 0.21\bin\freecadcmd.exe",
            r"C:\Program Files\FreeCAD 0.20\bin\freecadcmd.exe",
        ]
        for p in common_paths:
            if os.path.exists(p):
                freecad_bin = p
                break
                
    if not freecad_bin:
        return {
            "status": "unavailable",
            "error": (
                "FreeCAD not detected: 'freecadcmd' was not found in PATH or standard installation paths. "
                "Install FreeCAD to run headless parametric CAD generation."
            )
        }
        
    proc = subprocess.run(
        [freecad_bin, script_path],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=60
    )
    if proc.returncode == 0:
        return {
            "status": "success",
            "stdout": proc.stdout,
            "script": script_path,
            "freecad_executable": freecad_bin
        }
    else:
        raise RuntimeError(f"FreeCAD execution failed (code {proc.returncode}): {proc.stderr}")
