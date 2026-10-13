# Tool Execution Framework

## 1. Structured Tool Protocol
All tool invocations are modeled as typed JSON objects adhering to standard schemas:
```json
{
  "tool_name": "cad_inspect_stl",
  "parameters": {
    "file_path": "models/bracket.stl"
  }
}
```
No commands or scripts are executed via raw text tags (e.g. `<RUN_COMMAND>`).

## 2. Builtin Tool Inventory
1. **Filesystem Tools (`file_tools.py`):**
   - `read_file` (`READ_ONLY`)
   - `write_file` (`LOW_RISK_WRITE`)
   - `list_directory` (`READ_ONLY`)
   - `file_exists` (`READ_ONLY`)
2. **System Execution (`system_tools.py`):**
   - `run_command` (`SENSITIVE`): Executes commands without `shell=True` by default, with strict working directory validation, timeout limits, and explicit parameter separation.
3. **Browser Automation (`browser_tools.py`):**
   - `browse_page` (`LOW_RISK_WRITE`): Safe URL fetching and HTML-to-markdown text extraction.
4. **CAD Tools (`cad_tools.py`):**
   - `cad_inspect_stl` (`READ_ONLY`): Validates binary/ASCII STL, measurements, and manifold watertightness.
   - `cad_fusion360_bridge` (`SENSITIVE`): Communicates with local Autodesk Fusion 360 bridge.
   - `cad_freecad_script` (`SENSITIVE`): Headless parametric batch generation with FreeCAD.

## 3. Tool Dispatcher
The `ToolDispatcher` validates parameter schemas, passes invocations through the `PermissionEngine`, records audit trails, and returns structured `ToolResult` envelopes with status, output data, or descriptive error diagnostics.
