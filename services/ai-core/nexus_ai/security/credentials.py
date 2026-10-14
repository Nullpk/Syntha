import os
import json
import logging
from typing import Dict, Any, Optional

logger = logging.getLogger("nexus.security.credentials")

class CredentialManager:
    """
    Secure Credential Manager for Nexus AI.
    Never exposes raw provider credentials over API responses.
    Uses user-isolated storage and provides masked display hints (e.g. ••••1234).
    """
    def __init__(self, storage_dir: Optional[str] = None):
        if storage_dir is None:
            # Use user profile AppData / config directory
            app_data = os.environ.get("APPDATA") or os.path.expanduser("~")
            self.storage_dir = os.path.join(app_data, "NexusAI", "credentials")
        else:
            self.storage_dir = storage_dir

        os.makedirs(self.storage_dir, exist_ok=True)
        self.creds_file = os.path.join(self.storage_dir, "vault.json")
        self._credentials: Dict[str, str] = {}
        self._load_and_migrate()

    def _mask_secret(self, secret: str) -> str:
        """Returns safe display hint without exposing raw keys."""
        if not secret:
            return ""
        s = secret.strip()
        if len(s) <= 8:
            return "••••" + s[-2:] if len(s) >= 2 else "••••"
        return f"••••{s[-4:]}"

    def _load_and_migrate(self):
        """Loads stored credentials and migrates legacy .env keys if present."""
        if os.path.exists(self.creds_file):
            try:
                with open(self.creds_file, "r", encoding="utf-8") as f:
                    self._credentials = json.load(f)
            except Exception as e:
                logger.warning(f"Error loading credential vault: {e}")

        # Migrate from legacy environment variables if not already in vault
        env_map = {
            "OPENAI_API_KEY": "openai",
            "ANTHROPIC_API_KEY": "claude",
            "GEMINI_API_KEY": "gemini",
            "ARTBLOOM_API_KEY": "artbloom"
        }
        migrated = False
        for env_var, prov_id in env_map.items():
            val = os.environ.get(env_var)
            if val and prov_id not in self._credentials:
                self._credentials[prov_id] = val.strip()
                migrated = True

        if migrated:
            self._save()

    def _save(self):
        try:
            with open(self.creds_file, "w", encoding="utf-8") as f:
                json.dump(self._credentials, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to persist credentials: {e}")

    def set_credential(self, provider_id: str, api_key: str):
        if not api_key:
            return
        self._credentials[provider_id.lower().strip()] = api_key.strip()
        self._save()

    def get_credential(self, provider_id: str) -> Optional[str]:
        p = provider_id.lower().strip()
        # Check vault first, then fallback to environment
        if p in self._credentials and self._credentials[p]:
            return self._credentials[p]
        env_map = {
            "openai": "OPENAI_API_KEY",
            "claude": "ANTHROPIC_API_KEY",
            "gemini": "GEMINI_API_KEY",
            "artbloom": "ARTBLOOM_API_KEY"
        }
        if p in env_map:
            return os.environ.get(env_map[p])
        return None

    def remove_credential(self, provider_id: str):
        p = provider_id.lower().strip()
        if p in self._credentials:
            del self._credentials[p]
            self._save()

    def get_provider_status(self) -> Dict[str, Any]:
        """
        Returns safe provider status with masked hints. Never returns raw keys!
        """
        providers = ["openai", "claude", "gemini", "artbloom", "ollama", "nullpk"]
        status = {}
        for prov in providers:
            if prov in ("ollama", "nullpk"):
                status[prov] = {
                    "configured": True,
                    "status": "LOCAL_AVAILABLE",
                    "display_hint": "Local Engine"
                }
            else:
                key = self.get_credential(prov)
                is_configured = bool(key and len(key) > 5)
                status[prov] = {
                    "configured": is_configured,
                    "status": "CONNECTED" if is_configured else "NOT_CONFIGURED",
                    "display_hint": self._mask_secret(key) if is_configured else ""
                }
        return status

# Global singleton credential manager
credential_manager = CredentialManager()
