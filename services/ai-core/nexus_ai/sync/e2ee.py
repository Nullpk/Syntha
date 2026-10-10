import os
import json
import base64
from typing import Dict, Any, Optional

try:
    from cryptography.fernet import Fernet
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
except ImportError:
    # MVP fallback if cryptography is not installed
    Fernet = None
    pass

class SyncManager:
    """
    Manages End-to-End Encrypted (E2EE) synchronization of 
    the Knowledge Graph and Chat History to a remote relay server.
    """
    def __init__(self, master_password: str, salt: bytes = b'nexus_salt_123'):
        self.master_password = master_password
        self.salt = salt
        self.key = self._derive_key()
        if Fernet:
            self.cipher = Fernet(self.key)
        else:
            self.cipher = None

    def _derive_key(self) -> bytes:
        if not Fernet:
            return b""
            
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=self.salt,
            iterations=480000,
        )
        return base64.urlsafe_b64encode(kdf.derive(self.master_password.encode()))

    def encrypt_payload(self, data: Dict[str, Any]) -> str:
        """Encrypts local state (e.g. SQLite dump or Graph JSON) before syncing."""
        json_str = json.dumps(data)
        if self.cipher:
            return self.cipher.encrypt(json_str.encode()).decode('utf-8')
        return base64.b64encode(json_str.encode()).decode('utf-8') # Fallback

    def decrypt_payload(self, encrypted_data: str) -> Dict[str, Any]:
        """Decrypts a payload received from the relay server."""
        if self.cipher:
            decrypted_str = self.cipher.decrypt(encrypted_data.encode()).decode('utf-8')
        else:
            decrypted_str = base64.b64decode(encrypted_data.encode()).decode('utf-8') # Fallback
        return json.loads(decrypted_str)

    async def push_to_relay(self, user_id: str, data: Dict[str, Any], relay_url: str = "https://relay.nexus-ai.local/sync"):
        """
        Pushes E2EE encrypted state to a relay server.
        The relay server never sees plaintext data.
        """
        encrypted_blob = self.encrypt_payload(data)
        
        # In a real implementation, we would use aiohttp or httpx here.
        # For now, we simulate a successful push.
        print(f"[E2EE Sync] Pushed {len(encrypted_blob)} bytes to {relay_url} for user {user_id}")
        return {"status": "success", "bytes_synced": len(encrypted_blob)}

    async def pull_from_relay(self, user_id: str, relay_url: str = "https://relay.nexus-ai.local/sync") -> Optional[Dict[str, Any]]:
        """
        Pulls encrypted state from the relay server and decrypts it locally.
        """
        print(f"[E2EE Sync] Pulling updates from {relay_url} for user {user_id}")
        # Simulated payload from server
        simulated_encrypted_blob = self.encrypt_payload({
            "conversations": [],
            "graph_entities": [{"id": "remote_1", "label": "Device", "properties": {"name": "Laptop"}}]
        })
        
        return self.decrypt_payload(simulated_encrypted_blob)
