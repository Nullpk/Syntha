import os
import sys
import json
import logging
import base64
import platform
from typing import Dict, Any, Optional

logger = logging.getLogger("nexus.security.credentials")

class CredentialStorageError(Exception):
    """Raised when secure OS credential storage fails and cannot be satisfied securely."""
    pass

class OSEncryptionProvider:
    """
    Operating-System-backed cryptographic vault.
    - Windows: Windows DPAPI (CryptProtectData / CryptUnprotectData in Crypt32.dll)
               Tied directly to the logged-in Windows user's master key.
    - Non-Windows / POSIX: AES-256-GCM / Fernet backed by OS-user restricted keyfile (chmod 0600)
    """
    def __init__(self, key_path: str):
        self.is_windows = platform.system() == "Windows"
        self.key_path = key_path

        if self.is_windows:
            import ctypes
            from ctypes import wintypes
            self._ctypes = ctypes
            self._wintypes = wintypes

            class DATA_BLOB(ctypes.Structure):
                _fields_ = [
                    ('cbData', wintypes.DWORD),
                    ('pbData', ctypes.POINTER(ctypes.c_char))
                ]
            self._DATA_BLOB = DATA_BLOB

            self._CryptProtectData = ctypes.windll.crypt32.CryptProtectData
            self._CryptProtectData.argtypes = [
                ctypes.POINTER(DATA_BLOB),
                wintypes.LPCWSTR,
                ctypes.POINTER(DATA_BLOB),
                ctypes.c_void_p,
                ctypes.c_void_p,
                wintypes.DWORD,
                ctypes.POINTER(DATA_BLOB)
            ]
            self._CryptProtectData.restype = wintypes.BOOL

            self._CryptUnprotectData = ctypes.windll.crypt32.CryptUnprotectData
            self._CryptUnprotectData.argtypes = [
                ctypes.POINTER(DATA_BLOB),
                ctypes.POINTER(wintypes.LPWSTR),
                ctypes.POINTER(DATA_BLOB),
                ctypes.c_void_p,
                ctypes.c_void_p,
                wintypes.DWORD,
                ctypes.POINTER(DATA_BLOB)
            ]
            self._CryptUnprotectData.restype = wintypes.BOOL
        else:
            from cryptography.fernet import Fernet
            self._Fernet = Fernet
            self._fernet_instance = self._init_posix_fernet()

    def _init_posix_fernet(self):
        os.makedirs(os.path.dirname(self.key_path), exist_ok=True)
        if not os.path.exists(self.key_path):
            key = self._Fernet.generate_key()
            # Write with owner-only read/write (0600)
            fd = os.open(self.key_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with open(fd, 'wb') as f:
                f.write(key)
        else:
            with open(self.key_path, 'rb') as f:
                key = f.read().strip()
        return self._Fernet(key)

    def encrypt(self, plaintext: bytes) -> bytes:
        if self.is_windows:
            in_blob = self._DATA_BLOB(
                len(plaintext),
                self._ctypes.cast(self._ctypes.create_string_buffer(plaintext), self._ctypes.POINTER(self._ctypes.c_char))
            )
            out_blob = self._DATA_BLOB()
            # 0x1 = CRYPTPROTECT_UI_FORBIDDEN
            if not self._CryptProtectData(self._ctypes.byref(in_blob), "NexusAICredentials", None, None, None, 0x1, self._ctypes.byref(out_blob)):
                raise CredentialStorageError("Windows DPAPI CryptProtectData failed to encrypt credentials.")
            try:
                encrypted = self._ctypes.string_at(out_blob.pbData, out_blob.cbData)
            finally:
                self._ctypes.windll.kernel32.LocalFree(out_blob.pbData)
            return encrypted
        else:
            try:
                return self._fernet_instance.encrypt(plaintext)
            except Exception as e:
                raise CredentialStorageError(f"POSIX secure encryption failed: {e}")

    def decrypt(self, ciphertext: bytes) -> bytes:
        if self.is_windows:
            in_blob = self._DATA_BLOB(
                len(ciphertext),
                self._ctypes.cast(self._ctypes.create_string_buffer(ciphertext), self._ctypes.POINTER(self._ctypes.c_char))
            )
            out_blob = self._DATA_BLOB()
            # 0x1 = CRYPTPROTECT_UI_FORBIDDEN
            if not self._CryptUnprotectData(self._ctypes.byref(in_blob), None, None, None, None, 0x1, self._ctypes.byref(out_blob)):
                raise CredentialStorageError("Windows DPAPI CryptUnprotectData failed to decrypt credentials.")
            try:
                decrypted = self._ctypes.string_at(out_blob.pbData, out_blob.cbData)
            finally:
                self._ctypes.windll.kernel32.LocalFree(out_blob.pbData)
            return decrypted
        else:
            try:
                return self._fernet_instance.decrypt(ciphertext)
            except Exception as e:
                raise CredentialStorageError(f"POSIX secure decryption failed: {e}")

class CredentialManager:
    """
    Secure OS-backed Credential Manager for Nexus AI.
    - Encrypts all persisted credentials using OS-level DPAPI (Windows) or secure user-restricted cryptography.
    - Never writes plaintext credentials to disk.
    - Never returns raw credentials in API responses or diagnostics.
    - Automatically migrates legacy plaintext vault.json and wipes the plaintext file.
    - Automatically checks environment variables on first setup if vault is uninitialized.
    """
    def __init__(self, storage_dir: Optional[str] = None):
        if storage_dir is None:
            app_data = os.environ.get("APPDATA") or os.path.expanduser("~")
            self.storage_dir = os.path.join(app_data, "NexusAI", "credentials")
        else:
            self.storage_dir = storage_dir

        os.makedirs(self.storage_dir, exist_ok=True)
        self.enc_file = os.path.join(self.storage_dir, "vault.enc")
        self.legacy_json_file = os.path.join(self.storage_dir, "vault.json")
        self.key_file = os.path.join(self.storage_dir, ".vault_key")

        self._crypto = OSEncryptionProvider(self.key_file)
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

    def _secure_wipe_file(self, path: str):
        """
        Overwrites file contents with zeros before unlinking to minimize plaintext residual risk.
        Note: On journaling and wear-leveling solid-state drives, physical block sanitization is best-effort.
        """
        try:
            if os.path.exists(path):
                size = os.path.getsize(path)
                with open(path, "r+b", buffering=0) as f:
                    f.seek(0)
                    f.write(b"\x00" * max(size, 1024))
                    f.flush()
                os.remove(path)
                logger.info(f"Safely sanitized and removed legacy plaintext credential file: {path}")
        except Exception as e:
            logger.warning(f"Could not securely wipe legacy file {path}: {e}")

    def _load_and_migrate(self):
        """Loads encrypted credentials and migrates legacy plaintext files / .env keys."""
        migrated_any = False

        # 1. Load existing encrypted vault if present
        if os.path.exists(self.enc_file):
            try:
                with open(self.enc_file, "rb") as f:
                    ciphertext = f.read()
                if ciphertext:
                    plaintext = self._crypto.decrypt(ciphertext)
                    self._credentials = json.loads(plaintext.decode("utf-8"))
            except Exception as e:
                logger.error(f"Failed to decrypt credential vault: {e}")
                raise CredentialStorageError(f"Secure vault decryption failed: {e}")

        # 2. Check for legacy plaintext vault.json
        if os.path.exists(self.legacy_json_file):
            try:
                with open(self.legacy_json_file, "r", encoding="utf-8") as f:
                    legacy_data = json.load(f)
                if isinstance(legacy_data, dict):
                    for k, v in legacy_data.items():
                        if k not in self._credentials and v:
                            self._credentials[k.lower().strip()] = str(v).strip()
                            migrated_any = True
                # Clean up legacy plaintext file after migration
                self._secure_wipe_file(self.legacy_json_file)
            except Exception as e:
                logger.warning(f"Error migrating legacy vault.json: {e}")

        # 3. Migrate from legacy environment variables if provider not yet in encrypted vault
        env_map = {
            "OPENAI_API_KEY": "openai",
            "ANTHROPIC_API_KEY": "claude",
            "GEMINI_API_KEY": "gemini",
            "ARTBLOOM_API_KEY": "artbloom"
        }
        for env_var, prov_id in env_map.items():
            val = os.environ.get(env_var)
            if val and prov_id not in self._credentials:
                self._credentials[prov_id] = val.strip()
                migrated_any = True

        if migrated_any or not os.path.exists(self.enc_file):
            self._save()

    def _save(self):
        """Persists credentials encrypted with OS-level DPAPI or Fernet. Never writes plaintext."""
        try:
            plaintext = json.dumps(self._credentials, indent=2).encode("utf-8")
            ciphertext = self._crypto.encrypt(plaintext)
            
            # Atomic write via temp file in same directory
            temp_path = self.enc_file + ".tmp"
            with open(temp_path, "wb") as f:
                f.write(ciphertext)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp_path, self.enc_file)
        except Exception as e:
            logger.error(f"Failed to persist encrypted credentials: {e}")
            raise CredentialStorageError(f"Secure credential persistence failed: {e}")

    def validate_key_format(self, provider_id: str, key: str) -> bool:
        """Validates format of provider API keys."""
        if not key or len(key.strip()) < 8:
            return False
        p = provider_id.lower().strip()
        k = key.strip()
        if p == "openai" and not (k.startswith("sk-") or k.startswith("sess-")):
            return False
        if p == "claude" and not k.startswith("sk-ant-"):
            return False
        return True

    def set_credential(self, provider_id: str, api_key: str):
        """Securely stores or updates an API key in the encrypted vault."""
        if not api_key:
            return
        p = provider_id.lower().strip()
        self._credentials[p] = api_key.strip()
        self._save()

    def rotate_credential(self, provider_id: str, new_api_key: str) -> bool:
        """Rotates an existing provider credential with a validated new key."""
        if not self.validate_key_format(provider_id, new_api_key):
            logger.warning(f"Key format validation failed during rotation for provider '{provider_id}'")
            return False
        self.set_credential(provider_id, new_api_key)
        return True

    def get_credential(self, provider_id: str) -> Optional[str]:
        """Securely retrieves a provider API key from the encrypted vault."""
        p = provider_id.lower().strip()
        if p in self._credentials and self._credentials[p]:
            return self._credentials[p]
        # Environment fallback for container / headless execution
        env_map = {
            "openai": "OPENAI_API_KEY",
            "claude": "ANTHROPIC_API_KEY",
            "gemini": "GEMINI_API_KEY",
            "artbloom": "ARTBLOOM_API_KEY",
            "brave_search": "BRAVE_SEARCH_API_KEY"
        }
        if p in env_map:
            return os.environ.get(env_map[p])
        return None

    def remove_credential(self, provider_id: str) -> bool:
        """Securely deletes a credential from the vault."""
        p = provider_id.lower().strip()
        if p in self._credentials:
            del self._credentials[p]
            self._save()
            return True
        return False

    def get_provider_status(self) -> Dict[str, Any]:
        """
        Returns safe provider status with masked hints. NEVER exposes raw keys!
        """
        providers = ["openai", "claude", "gemini", "artbloom", "brave_search", "ollama", "nullpk"]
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
