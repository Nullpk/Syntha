import os
import secrets
import hmac
from typing import Optional
from fastapi import Request, HTTPException, Security
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

class AuthManager:
    """
    Manages session-bound authentication between Tauri Desktop and FastAPI Python AI Core.
    Protects against local cross-origin attacks (CWE-346) and unauthorized port binding.
    """
    def __init__(self, secret_path: Optional[str] = None):
        if secret_path is None:
            self.secret_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".nexus_session_secret"))
        else:
            self.secret_path = secret_path

        self.token = self._load_or_generate_token()

    def _load_or_generate_token(self) -> str:
        # Check environment first
        env_token = os.environ.get("NEXUS_SESSION_TOKEN")
        if env_token:
            return env_token.strip()

        # Check existing file or generate fresh cryptographically strong 32-byte token
        if os.path.exists(self.secret_path):
            try:
                with open(self.secret_path, "r", encoding="utf-8") as f:
                    tok = f.read().strip()
                    if tok and len(tok) >= 32:
                        return tok
            except Exception:
                pass

        new_token = secrets.token_hex(32)
        try:
            with open(self.secret_path, "w", encoding="utf-8") as f:
                f.write(new_token)
        except Exception as e:
            print(f"[AuthManager] Warning: could not write session secret to {self.secret_path}: {e}")
        return new_token

    def verify_token(self, token: Optional[str]) -> bool:
        if not token:
            return False
        # Constant-time comparison to prevent timing attacks
        return hmac.compare_digest(token.strip(), self.token)

    def validate_request(self, request: Request):
        """
        Validates Host header and bearer/header token.
        Rejects requests from non-loopback hosts or invalid tokens.
        """
        # 1. Host Validation (mitigate DNS rebinding)
        host = request.headers.get("host", "").split(":")[0]
        if host not in {"127.0.0.1", "localhost", "::1", "testserver"}:
            raise HTTPException(status_code=403, detail=f"Forbidden: Invalid Host header '{host}'. Loopback only.")

        # 2. Token Extraction (Header: X-Nexus-Token or Authorization: Bearer <token>)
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
