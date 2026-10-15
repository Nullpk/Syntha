import os
import secrets
import hmac
from typing import Optional, Set
from fastapi import Request, HTTPException

AUTHORIZED_HOSTS: Set[str] = {
    "127.0.0.1",
    "localhost",
    "::1",
    "testserver"
}

AUTHORIZED_ORIGINS: Set[str] = {
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5174",
    "http://localhost:5175",
    "http://127.0.0.1:5175",
    "http://localhost:1420",
    "http://127.0.0.1:1420",
    "http://localhost:8000",
    "http://127.0.0.1:8000"
}


class AuthManager:
    """
    Manages session-bound authentication between Tauri Desktop and FastAPI Python AI Core.
    Protects against local cross-origin attacks (CWE-346), DNS rebinding, and unauthorized port binding.
    """
    def __init__(self, secret_path: Optional[str] = None):
        if secret_path is None:
            self.secret_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".nexus_session_secret"))
        else:
            self.secret_path = secret_path

        self.token = self._load_or_generate_token()

    def _candidate_secret_paths(self):
        paths = [self.secret_path]
        workspace_secret = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".nexus_session_secret"))
        paths.append(workspace_secret)
        app_data = os.environ.get("APPDATA") or os.path.expanduser("~")
        app_data_secret = os.path.join(app_data, "NexusAI", ".nexus_session_secret")
        paths.append(app_data_secret)
        return paths

    def _persist_token(self, token: str):
        for path in self._candidate_secret_paths():
            try:
                os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(token)
            except Exception:
                pass

    def _load_or_generate_token(self) -> str:
        env_token = os.environ.get("NEXUS_SESSION_TOKEN")
        if env_token and len(env_token.strip()) >= 32:
            return env_token.strip()

        for path in self._candidate_secret_paths():
            if os.path.exists(path):
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        tok = f.read().strip()
                        if tok and len(tok) >= 32:
                            self._persist_token(tok)
                            return tok
                except Exception:
                    pass

        new_token = secrets.token_hex(32)
        self._persist_token(new_token)
        return new_token

    def verify_token(self, token: Optional[str]) -> bool:
        if not token or not self.token:
            return False
        # Constant-time comparison to prevent timing attacks
        return hmac.compare_digest(token.strip(), self.token)

    def rotate_token(self) -> str:
        """Rotates session token and persists the new token across paths."""
        new_token = secrets.token_hex(32)
        self.token = new_token
        self._persist_token(new_token)
        return new_token

    def revoke_token(self):
        """Revokes the current session token immediately."""
        self.token = ""
        for path in self._candidate_secret_paths():
            try:
                if os.path.exists(path):
                    os.remove(path)
            except Exception:
                pass

    def validate_origin(self, origin: Optional[str]) -> bool:
        """
        Validates origin against exact allowlist to prevent lookalike origin attacks
        (e.g. http://localhost.evil.com).
        """
        if not origin:
            return True
        clean_origin = origin.strip().lower().rstrip("/")
        # Allow exact matching against authorized origins
        return clean_origin in AUTHORIZED_ORIGINS or any(clean_origin == o.rstrip("/") for o in AUTHORIZED_ORIGINS)

    def validate_request(self, request: Request):
        """
        Validates Host header, Origin header, and session token.
        """
        # 1. Host Validation (prevent DNS rebinding)
        host = request.headers.get("host", "").split(":")[0].lower()
        if host not in AUTHORIZED_HOSTS:
            raise HTTPException(status_code=403, detail=f"Forbidden: Host '{host}' is not an authorized loopback address.")

        # 2. Origin Validation
        origin = request.headers.get("origin")
        if origin and not self.validate_origin(origin):
            raise HTTPException(status_code=403, detail=f"Forbidden: Origin '{origin}' is not authorized.")

        # 3. Token Extraction (Header: X-Nexus-Token or Authorization: Bearer <token>)
        auth_header = request.headers.get("authorization")
        nexus_header = request.headers.get("x-nexus-token")

        token = None
        if nexus_header:
            token = nexus_header
        elif auth_header and auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()

        if not self.verify_token(token):
            raise HTTPException(status_code=401, detail="Unauthorized: Missing or invalid Nexus session token.")

auth_manager = AuthManager()
