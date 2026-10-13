# CAD Automation & 3D Engineering Architecture

## 1. Overview
Nexus empowers autonomous agents to interact with mechanical engineering software, validate 3D printable designs, and inspect CAD model geometries.

## 2. Capabilities
1. **STL Mesh Inspection (`cad_inspect_stl`):**
   - Binary and ASCII STL format verification.
   - Computes bounding box dimensions ($X, Y, Z$ in mm).
   - Counts triangular facets.
   - Evaluates 2-manifold topology: verifies that every edge is shared by exactly two facets (ensuring watertightness for 3D printing).
2. **Autodesk Fusion 360 Bridge (`cad_fusion360_bridge`):**
   - Connects to the local Nexus Fusion 360 add-in over loopback port 44000.
   - Executes parametric modeling scripts and reports real connection status.
3. **FreeCAD Headless Automation (`cad_freecad_script`):**
   - Detects system `freecadcmd` binaries on Windows and Unix paths.
   - Runs parametric batch scripts to generate STEP/STL artifacts without launching a GUI.
