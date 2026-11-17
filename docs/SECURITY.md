# Nexus Security Architecture & Threat Model

## 1. Overview
Nexus AI OS operates as a local-first system desktop environment. Privileged local operations (filesystem writes, command execution, computer automation, and screen captures) are mediated by strict application-level security boundaries rather than LLM prompts.

## 2. Local Transport Authentication
- **Session Secret Generation:** Upon startup, the Python AI core sidecar generates a cryptographically random 256-bit session secret (`.nexus_session_secret`) with restricted file permissions (`0o600` on POSIX / owner ACL on Windows).
- **Token Verification:** Every privileged IPC call from Tauri or desktop UI must supply the session token via the `X-Nexus-Token` header.
- **DNS Rebinding & Host Validation:** `security_middleware` verifies the incoming `Host` header against authorized loopback identifiers (`127.0.0.1`, `localhost`, `::1`). Requests targeting unauthorized hosts are rejected with HTTP 403.
- **Origin Isolation:** HTTP `Origin` headers are strictly validated against desktop application schemes (`tauri://localhost`, `http://localhost:5173`, `http://127.0.0.1:1420`). Untrusted browser cross-origin requests are blocked.

## 3. Four-Tier Permission Model
Actions are categorized into four explicit security tiers:
1. `READ_ONLY`: File inspection, model enumeration, status queries. (Auto-approved under Supervised and Autonomous modes).
2. `LOW_RISK_WRITE`: File modifications within designated project workspace.
3. `SENSITIVE`: Command executions, CAD parametric modeling, MCP tool execution. (Requires user confirmation unless explicitly whitelisted).
4. `HIGH_RISK`: File deletions, destructive shell commands, administrative operations. (Always requires explicit user approval).

## 4. Filesystem & Command Sandboxing
- All file operations are validated via `PermissionEngine.validate_path_within_workspace(path, workspace_root)` using `os.path.realpath()` to prevent symlink/junction escapes.
- `SecurityPolicy.classify_command()` detects shell-chaining/redirection operators (`&&`, `||`, `;`, `|`, `>`, `<`, `` ` ``, `$(`) outside quoted strings and elevates them to `HIGH_RISK`.
- `IsolatedCodeSandbox` blocks dangerous stdlib modules (`os`, `sys`, `pathlib`, `shutil`, `importlib`, `builtins`, `io`, `codecs`, `pickle`, `ctypes`, `subprocess`, `socket`, etc.), dangerous calls (`eval`, `exec`, `__import__`, `compile`, `open`), and dunder attribute escapes (`__subclasses__`, `__globals__`, `__builtins__`).
- `BrowserSecurityManager.validate_url()` blocks `localhost`, `127.0.0.0/8`, `::1`, RFC1918 private/link-local IPs, cloud metadata endpoints, and escapes `[UNTRUSTED_WEB_OBSERVATION_*]` delimiter markers.

## 5. End-to-End Encryption (E2EE)
Sync payloads use Fernet encryption (AES-128-CBC + HMAC-SHA256) with 100,000-iteration PBKDF2 key derivation. Non-encrypted Base64 fallbacks have been removed.

## 6. Secret Redaction
All trajectory logs in The Forge and `AuditLogger` recursively scrub detected API keys (`sk-`, `sk-ant-`, `ghp_`, `AIza`, `AKIA`, Bearer tokens, and key/secret/token query parameters) across nested dicts and lists before storage.
