# CAD Automation & 3D Engineering Architecture

## 1. Overview
Nexus empowers autonomous agents to interact with mechanical engineering software, validate 3D printable designs, and inspect CAD model geometries.

## 2. Capabilities
1. **STL Mesh Inspection (`cad_inspect_stl`):**
   - Full binary and ASCII STL geometry parsing and verification.
   - Computes bounding box dimensions ($X, Y, Z$ in mm).
   - Counts triangular facets (with truncation reporting above 100,000 triangles).
   - Evaluates 2-manifold topology: verifies that every edge is shared by exactly two facets (ensuring watertightness for 3D printing).
2. **Blender Headless CAD Automation (`cad_blender_script`):**
   - Auto-discovers installed Blender executables via `NEXUS_BLENDER_PATH`, system `PATH`, or standard Windows/macOS/Linux installation directories (newest version first).
   - Executes `bpy` Python scripts headlessly (`blender -b --factory-startup -noaudio --python-exit-code 1 -P <script>`) inside the workspace without launching a GUI.
   - Verifies that declared `expected_output` files (e.g., `.stl`, `.obj`) are created/updated and automatically attaches an STL geometry & watertightness report.
3. **Blender Visual Preview Rendering (`cad_blender_render_preview`):**
   - Imports `.stl` or `.obj` meshes into headless Blender, auto-frames a camera and sun light around the mesh bounding box, and renders an 800×600 PNG preview image using Workbench for visual verification before 3D printing.
4. **Autodesk Fusion 360 Bridge (`cad_fusion360_bridge`):**
   - Connects to the local Nexus Fusion 360 add-in over loopback port 44000.
   - Executes parametric modeling scripts and reports real connection status.
5. **FreeCAD Headless Automation (`cad_freecad_script`):**
   - Detects system `freecadcmd` binaries on Windows and Unix paths.
   - Runs parametric batch scripts asynchronously (`asyncio.to_thread`) to generate STEP/STL artifacts without launching a GUI.

## 3. Verification
Covered in `tests/test_vision_cad.py`:
- Tool registration and permission tiers (`READ_ONLY` for inspection, `SENSITIVE` for CAD execution).
- Binary and ASCII STL dimension and manifold checks.
- End-to-end headless Blender cylinder `.stl` export, watertightness verification, and 800×600 PNG preview rendering (live-verified on Blender 5.2).
