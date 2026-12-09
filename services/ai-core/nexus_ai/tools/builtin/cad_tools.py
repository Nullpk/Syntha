import os
import struct
import shutil
import subprocess
import json
from typing import Dict, Any, List, Optional, Tuple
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
            name="cad_blender_script",
            description=(
                "Runs a Blender Python (bpy) script headlessly (blender -b --factory-startup -P script.py) "
                "to generate or modify 3D geometry and export meshes such as .stl/.obj. "
                "Optionally verifies that the expected output file was produced."
            ),
            permission_tier="SENSITIVE",
            required_permissions=["cad.execute"],
            idempotent=False,
            parameters=[
                ToolParameter(
                    name="script_path",
                    type=ToolParameterType.STRING,
                    description="Path (inside the workspace) to the bpy Python script to execute.",
                    required=True
                ),
                ToolParameter(
                    name="expected_output",
                    type=ToolParameterType.STRING,
                    description="Optional path of the file the script must create (e.g. model.stl). Verified after the run.",
                    required=False
                ),
                ToolParameter(
                    name="timeout_seconds",
                    type=ToolParameterType.INTEGER,
                    description="Maximum run time in seconds (default 180).",
                    required=False,
                    default=180
                )
            ]
        ),
        ToolDefinition(
            name="cad_blender_render_preview",
            description=(
                "Imports an STL/OBJ mesh into headless Blender and renders a PNG preview image for visual "
                "verification before 3D printing. Also returns mesh dimensions and watertightness."
            ),
            permission_tier="SENSITIVE",
            required_permissions=["cad.execute"],
            idempotent=True,
            parameters=[
                ToolParameter(
                    name="mesh_path",
                    type=ToolParameterType.STRING,
                    description="Path (inside the workspace) to the .stl or .obj mesh to preview.",
                    required=True
                ),
                ToolParameter(
                    name="output_png",
                    type=ToolParameterType.STRING,
                    description="Optional output PNG path. Defaults to <mesh>_preview.png next to the mesh.",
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
    return analyze_stl_file(file_path)


MAX_STL_TRIANGLES = 100000


def _iter_stl_triangles(file_path: str):
    """Yields (format, total_triangle_count) first, then vertex triples for binary or ASCII STL."""
    file_size = os.path.getsize(file_path)
    with open(file_path, "rb") as f:
        f.read(80)
        num_triangles = struct.unpack("<I", f.read(4))[0]
    if file_size == 84 + num_triangles * 50:
        yield ("Binary STL", num_triangles)
        with open(file_path, "rb") as f:
            f.seek(84)
            for _ in range(min(num_triangles, MAX_STL_TRIANGLES)):
                data = f.read(50)
                if len(data) < 50:
                    break
                u = struct.unpack("<12fH", data)
                yield (u[3:6], u[6:9], u[9:12])
        return

    # ASCII STL: "facet ... outer loop / vertex x y z (x3) / endloop / endfacet"
    triangles = []
    current: List[Tuple[float, float, float]] = []
    with open(file_path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            parts = line.strip().split()
            if len(parts) == 4 and parts[0].lower() == "vertex":
                try:
                    current.append((float(parts[1]), float(parts[2]), float(parts[3])))
                except ValueError:
                    raise ValueError(f"Malformed ASCII STL vertex line: {line.strip()!r}")
                if len(current) == 3:
                    triangles.append(tuple(current))
                    current = []
                    if len(triangles) >= MAX_STL_TRIANGLES:
                        break
    if not triangles:
        raise ValueError("File is neither a valid binary STL nor an ASCII STL with vertex data.")
    yield ("ASCII STL", len(triangles))
    yield from triangles


def analyze_stl_file(file_path: str) -> Dict[str, Any]:
    """Measures dimensions, triangle count and watertightness of a binary or ASCII STL."""
    file_size = os.path.getsize(file_path)
    it = _iter_stl_triangles(file_path)
    fmt, num_triangles = next(it)

    min_x = min_y = min_z = float('inf')
    max_x = max_y = max_z = float('-inf')
    edges_count: Dict[Tuple[Tuple[float, float, float], Tuple[float, float, float]], int] = {}
    for tri in it:
        v1, v2, v3 = (tuple(round(c, 3) for c in v) for v in tri)
        for v in (v1, v2, v3):
            min_x, max_x = min(min_x, v[0]), max(max_x, v[0])
            min_y, max_y = min(min_y, v[1]), max(max_y, v[1])
            min_z, max_z = min(min_z, v[2]), max(max_z, v[2])
        for a, b in ((v1, v2), (v2, v3), (v3, v1)):
            e = tuple(sorted((a, b)))
            edges_count[e] = edges_count.get(e, 0) + 1

    if num_triangles == 0 or min_x == float('inf'):
        min_x = min_y = min_z = max_x = max_y = max_z = 0.0
    non_manifold_edges = sum(1 for c in edges_count.values() if c != 2)
    return {
        "format": fmt,
        "triangle_count": num_triangles,
        "dimensions_mm": {
            "width_x": round(max_x - min_x, 2),
            "depth_y": round(max_y - min_y, 2),
            "height_z": round(max_z - min_z, 2)
        },
        "bounding_box": {
            "min": [min_x, min_y, min_z],
            "max": [max_x, max_y, max_z]
        },
        "is_watertight_manifold": non_manifold_edges == 0 and num_triangles > 0,
        "open_or_non_manifold_edges": non_manifold_edges,
        "file_size_bytes": file_size,
        "analysis_truncated": num_triangles > MAX_STL_TRIANGLES,
    }


def find_blender_executable() -> Optional[str]:
    """Locates blender.exe via NEXUS_BLENDER_PATH, PATH, or standard install folders (newest first)."""
    env_path = os.environ.get("NEXUS_BLENDER_PATH")
    if env_path and os.path.isfile(env_path):
        return env_path
    found = shutil.which("blender")
    if found:
        return found
    import glob
    import re
    patterns = [
        r"C:\Program Files\Blender Foundation\*\blender.exe",
        r"C:\Program Files (x86)\Blender Foundation\*\blender.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Blender Foundation\*\blender.exe"),
        "/Applications/Blender.app/Contents/MacOS/Blender",
        "/usr/bin/blender",
        "/snap/bin/blender",
    ]

    def version_key(p: str):
        m = re.search(r"(\d+)\.(\d+)", p)
        return (int(m.group(1)), int(m.group(2))) if m else (0, 0)

    for pattern in patterns:
        matches = glob.glob(pattern)
        if matches:
            return sorted(matches, key=version_key, reverse=True)[0]
    return None


def _blender_unavailable() -> Dict[str, Any]:
    return {
        "status": "unavailable",
        "error": (
            "Blender not detected: 'blender' was not found in PATH, NEXUS_BLENDER_PATH, or standard "
            "installation folders. Install Blender 3.6+ to enable headless mesh generation."
        )
    }


async def _run_blender(blender_bin: str, args: List[str], cwd: str, timeout: int) -> subprocess.CompletedProcess:
    import asyncio
    cmd = [blender_bin, "-b", "--factory-startup", "-noaudio", *args]
    return await asyncio.to_thread(
        subprocess.run, cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace", timeout=timeout
    )


def _tail(text: str, limit: int = 4000) -> str:
    return text[-limit:] if text and len(text) > limit else (text or "")


async def execute_cad_blender_script(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    raw_script = args.get("script_path")
    if not raw_script:
        raise ValueError("Missing 'script_path' parameter")
    script_path = PermissionEngine.validate_path_within_workspace(raw_script, workspace_root)
    if not os.path.exists(script_path):
        raise FileNotFoundError(f"Script path not found: {raw_script}")
    expected = args.get("expected_output")
    expected_path = PermissionEngine.validate_path_within_workspace(expected, workspace_root) if expected else None
    timeout = int(args.get("timeout_seconds") or 180)

    blender_bin = find_blender_executable()
    if not blender_bin:
        return _blender_unavailable()

    before_mtime = os.path.getmtime(expected_path) if expected_path and os.path.exists(expected_path) else None
    cwd = os.path.dirname(script_path)
    try:
        proc = await _run_blender(blender_bin, ["--python-exit-code", "1", "-P", script_path], cwd, timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"Blender script timed out after {timeout}s: {script_path}")

    if proc.returncode != 0:
        raise RuntimeError(
            f"Blender script failed (code {proc.returncode}). stderr:\n{_tail(proc.stderr)}\nstdout:\n{_tail(proc.stdout, 2000)}"
        )

    result: Dict[str, Any] = {
        "status": "success",
        "script": script_path,
        "blender_executable": blender_bin,
        "stdout": _tail(proc.stdout),
    }
    if expected_path:
        if not os.path.exists(expected_path):
            raise RuntimeError(f"Blender finished but expected output was not created: {expected_path}")
        if before_mtime is not None and os.path.getmtime(expected_path) <= before_mtime:
            raise RuntimeError(f"Blender finished but did not update expected output: {expected_path}")
        result["output_file"] = expected_path
        result["output_size_bytes"] = os.path.getsize(expected_path)
        if expected_path.lower().endswith(".stl"):
            result["mesh_report"] = analyze_stl_file(expected_path)
    return result


_PREVIEW_SCRIPT = r'''
import bpy, sys, math
from mathutils import Vector
argv = sys.argv[sys.argv.index("--") + 1:]
mesh_path, out_png = argv[0], argv[1]
bpy.ops.wm.read_factory_settings(use_empty=True)
low = mesh_path.lower()
if low.endswith(".stl"):
    if hasattr(bpy.ops.wm, "stl_import"):
        bpy.ops.wm.stl_import(filepath=mesh_path)
    else:
        bpy.ops.import_mesh.stl(filepath=mesh_path)
elif low.endswith(".obj"):
    if hasattr(bpy.ops.wm, "obj_import"):
        bpy.ops.wm.obj_import(filepath=mesh_path)
    else:
        bpy.ops.import_scene.obj(filepath=mesh_path)
else:
    raise SystemExit("Unsupported mesh format: " + mesh_path)
objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
if not objs:
    raise SystemExit("No mesh objects imported")
pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
center = (mn + mx) / 2
size = max((mx - mn).length, 1e-3)
scene = bpy.context.scene
cam_data = bpy.data.cameras.new("PreviewCam")
cam = bpy.data.objects.new("PreviewCam", cam_data)
scene.collection.objects.link(cam)
cam.location = center + Vector((1.2, -1.6, 1.0)) * size
cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
cam_data.clip_end = size * 20
scene.camera = cam
sun_data = bpy.data.lights.new("PreviewSun", type="SUN")
sun_data.energy = 3.0
sun = bpy.data.objects.new("PreviewSun", sun_data)
sun.rotation_euler = (math.radians(50), 0, math.radians(30))
scene.collection.objects.link(sun)
world = bpy.data.worlds.new("PreviewWorld")
scene.world = world
world.color = (0.05, 0.05, 0.06)
engines = [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
scene.render.engine = "BLENDER_WORKBENCH" if "BLENDER_WORKBENCH" in engines else engines[0]
scene.render.resolution_x = 800
scene.render.resolution_y = 600
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = out_png
bpy.ops.render.render(write_still=True)
print("NEXUS_PREVIEW_OK", out_png)
'''


async def execute_cad_blender_render_preview(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    import tempfile
    raw_mesh = args.get("mesh_path")
    if not raw_mesh:
        raise ValueError("Missing 'mesh_path' parameter")
    mesh_path = PermissionEngine.validate_path_within_workspace(raw_mesh, workspace_root)
    if not os.path.exists(mesh_path):
        raise FileNotFoundError(f"Mesh file not found: {raw_mesh}")
    if not mesh_path.lower().endswith((".stl", ".obj")):
        raise ValueError("Only .stl and .obj meshes can be previewed.")
    raw_out = args.get("output_png") or (os.path.splitext(mesh_path)[0] + "_preview.png")
    out_png = PermissionEngine.validate_path_within_workspace(raw_out, workspace_root)

    blender_bin = find_blender_executable()
    if not blender_bin:
        return _blender_unavailable()

    with tempfile.NamedTemporaryFile("w", suffix="_nexus_preview.py", delete=False, encoding="utf-8") as tf:
        tf.write(_PREVIEW_SCRIPT)
        script = tf.name
    try:
        if os.path.exists(out_png):
            os.remove(out_png)
        proc = await _run_blender(
            blender_bin, ["--python-exit-code", "1", "-P", script, "--", mesh_path, out_png],
            os.path.dirname(mesh_path), 180)
    except subprocess.TimeoutExpired:
        raise RuntimeError("Blender preview render timed out after 180s")
    finally:
        try:
            os.remove(script)
        except OSError:
            pass

    if proc.returncode != 0 or not os.path.exists(out_png):
        raise RuntimeError(f"Blender preview render failed (code {proc.returncode}): {_tail(proc.stderr) or _tail(proc.stdout)}")

    result: Dict[str, Any] = {
        "status": "success",
        "preview_png": out_png,
        "preview_size_bytes": os.path.getsize(out_png),
        "blender_executable": blender_bin,
    }
    if mesh_path.lower().endswith(".stl"):
        result["mesh_report"] = analyze_stl_file(mesh_path)
    return result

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
        
    import asyncio
    proc = await asyncio.to_thread(
        subprocess.run,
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
