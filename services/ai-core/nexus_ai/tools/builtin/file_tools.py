import os
from typing import Dict, Any, List
from nexus_ai.tools.schemas import ToolDefinition, ToolParameter, ToolParameterType
from nexus_ai.security.permissions import PermissionEngine, PermissionTier

def get_file_tools_definitions() -> List[ToolDefinition]:
    return [
        ToolDefinition(
            name="read_file",
            description="Safely read text contents of a file within an authorized workspace.",
            permission_tier="READ_ONLY",
            required_permissions=["file.read"],
            idempotent=True,
            parameters=[
                ToolParameter(
                    name="path",
                    type=ToolParameterType.STRING,
                    description="Absolute or workspace-relative path to the file to read.",
                    required=True
                ),
                ToolParameter(
                    name="max_lines",
                    type=ToolParameterType.INTEGER,
                    description="Maximum number of lines to read.",
                    required=False,
                    default=1000
                )
            ]
        ),
        ToolDefinition(
            name="write_file",
            description="Safely write text content to a file within an authorized workspace.",
            permission_tier="LOW_RISK_WRITE",
            required_permissions=["file.write"],
            idempotent=True,
            parameters=[
                ToolParameter(
                    name="path",
                    type=ToolParameterType.STRING,
                    description="Absolute or workspace-relative path to the file to write.",
                    required=True
                ),
                ToolParameter(
                    name="content",
                    type=ToolParameterType.STRING,
                    description="Text content to write into the file.",
                    required=True
                ),
                ToolParameter(
                    name="overwrite",
                    type=ToolParameterType.BOOLEAN,
                    description="Whether to overwrite if file already exists.",
                    required=False,
                    default=True
                )
            ]
        ),
        ToolDefinition(
            name="list_directory",
            description="List contents of a directory within an authorized workspace.",
            permission_tier="READ_ONLY",
            required_permissions=["file.read"],
            idempotent=True,
            parameters=[
                ToolParameter(
                    name="path",
                    type=ToolParameterType.STRING,
                    description="Path to the directory to list.",
                    required=False,
                    default="."
                )
            ]
        ),
        ToolDefinition(
            name="file_exists",
            description="Check whether a file or directory exists.",
            permission_tier="READ_ONLY",
            required_permissions=["file.read"],
            idempotent=True,
            parameters=[
                ToolParameter(
                    name="path",
                    type=ToolParameterType.STRING,
                    description="Path to check.",
                    required=True
                )
            ]
        ),
        ToolDefinition(
            name="patch_file",
            description="Safely replace a target substring within an existing file in the workspace.",
            permission_tier="LOW_RISK_WRITE",
            required_permissions=["file.write"],
            idempotent=False,
            parameters=[
                ToolParameter(
                    name="path",
                    type=ToolParameterType.STRING,
                    description="Path to the file to modify.",
                    required=True
                ),
                ToolParameter(
                    name="target",
                    type=ToolParameterType.STRING,
                    description="The exact text substring to be replaced.",
                    required=True
                ),
                ToolParameter(
                    name="replacement",
                    type=ToolParameterType.STRING,
                    description="The new text content to replace the target substring with.",
                    required=True
                )
            ]
        ),
        ToolDefinition(
            name="execute_code",
            description="Safely execute Python code in an isolated workspace sandbox with memory and execution boundaries.",
            permission_tier="LOW_RISK_WRITE",
            required_permissions=["code.execute"],
            idempotent=False,
            parameters=[
                ToolParameter(
                    name="code",
                    type=ToolParameterType.STRING,
                    description="Python code string to execute in the workspace.",
                    required=True
                ),
                ToolParameter(
                    name="timeout",
                    type=ToolParameterType.INTEGER,
                    description="Execution timeout in seconds (default 30).",
                    required=False,
                    default=30
                )
            ]
        )
    ]

async def execute_read_file(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    raw_path = args.get("path") or args.get("file_path") or args.get("filepath") or args.get("target_file") or args.get("filename")
    if not raw_path:
        raise ValueError("Missing 'path' or 'file_path' parameter")
    
    target_path = PermissionEngine.validate_path_within_workspace(raw_path, workspace_root)
    if not os.path.isfile(target_path):
        raise FileNotFoundError(f"File not found: {raw_path}")
    
    from itertools import islice
    max_lines = int(args.get("max_lines", 1000))
    with open(target_path, "r", encoding="utf-8", errors="replace") as f:
        lines = list(islice(f, max_lines))
        content = "".join(lines)
    
    return {
        "path": target_path,
        "content": content,
        "line_count": len(lines),
        "size_bytes": os.path.getsize(target_path)
    }

async def execute_write_file(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    raw_path = args.get("path") or args.get("file_path") or args.get("filepath") or args.get("target_file") or args.get("filename")
    content = args.get("content")
    if content is None:
        content = args.get("code") or args.get("text") or args.get("data") or ""
    overwrite = bool(args.get("overwrite", True))
    
    if not raw_path:
        raise ValueError("Missing 'path' or 'file_path' parameter")
    
    target_path = PermissionEngine.validate_path_within_workspace(raw_path, workspace_root)
    existed_before = os.path.exists(target_path)
    if existed_before and not overwrite:
        raise FileExistsError(f"File already exists and overwrite is False: {raw_path}")
    
    os.makedirs(os.path.dirname(os.path.abspath(target_path)), exist_ok=True)
    with open(target_path, "w", encoding="utf-8", newline="") as f:
        f.write(content)
        
    return {
        "path": target_path,
        "bytes_written": len(content.encode("utf-8")),
        "created": not existed_before
    }

async def execute_list_directory(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    raw_path = args.get("path") or args.get("dir_path") or args.get("directory") or args.get("directory_path", ".")
    target_path = PermissionEngine.validate_path_within_workspace(raw_path, workspace_root)
    if not os.path.isdir(target_path):
        raise NotADirectoryError(f"Directory not found: {raw_path}")
    
    entries = []
    for item in os.listdir(target_path):
        full = os.path.join(target_path, item)
        entries.append({
            "name": item,
            "is_dir": os.path.isdir(full),
            "size_bytes": os.path.getsize(full) if os.path.isfile(full) else 0
        })
    return {
        "path": target_path,
        "entries": entries,
        "count": len(entries)
    }

async def execute_file_exists(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    raw_path = args.get("path") or args.get("file_path") or args.get("filepath") or args.get("target_file") or args.get("filename")
    if not raw_path:
        raise ValueError("Missing 'path' or 'file_path' parameter")
    try:
        target_path = PermissionEngine.validate_path_within_workspace(raw_path, workspace_root)
        exists = os.path.exists(target_path)
        is_file = os.path.isfile(target_path) if exists else False
        is_dir = os.path.isdir(target_path) if exists else False
        return {
            "path": target_path,
            "exists": exists,
            "is_file": is_file,
            "is_dir": is_dir
        }
    except Exception as e:
        return {"path": raw_path, "exists": False, "error": str(e)}

async def execute_patch_file(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    raw_path = args.get("path") or args.get("file_path") or args.get("filepath") or args.get("target_file") or args.get("filename")
    target = args.get("target") or args.get("old_str") or args.get("find") or ""
    replacement = args.get("replacement") or args.get("new_str") or args.get("replace") or ""
    
    if not raw_path:
        raise ValueError("Missing 'path' or 'file_path' parameter")
    if not target:
        raise ValueError("Missing 'target' parameter for patch_file")
        
    target_path = PermissionEngine.validate_path_within_workspace(raw_path, workspace_root)
    if not os.path.isfile(target_path):
        raise FileNotFoundError(f"File not found: {raw_path}")
        
    with open(target_path, "r", encoding="utf-8", errors="replace") as f:
        content = f.read()
        
    count = content.count(target)
    if count == 0:
        raise ValueError(f"Target substring not found in file: {raw_path}")
    if count > 1 and not args.get("allow_multiple", False):
        raise ValueError(f"Target substring found {count} times in file: {raw_path}. Specify more context or set allow_multiple=True")
        
    new_content = content.replace(target, replacement, 1 if not args.get("allow_multiple", False) else -1)
    with open(target_path, "w", encoding="utf-8", newline="") as f:
        f.write(new_content)
        
    return {
        "path": target_path,
        "replaced_occurrences": 1 if not args.get("allow_multiple", False) else count,
        "size_bytes": os.path.getsize(target_path)
    }

async def execute_execute_code(args: Dict[str, Any], workspace_root: str = None) -> Dict[str, Any]:
    code = args.get("code") or args.get("script") or ""
    timeout = float(args.get("timeout", 30.0))
    if not code:
        raise ValueError("Missing 'code' parameter")
        
    from nexus_ai.security.sandbox import PythonSandbox
    sandbox = PythonSandbox(timeout_seconds=timeout)
    res = await sandbox.execute(code, workspace_root=workspace_root)
    if not res.get("success"):
        raise RuntimeError(res.get("error") or res.get("stderr") or "Sandbox execution failed")
    return res

