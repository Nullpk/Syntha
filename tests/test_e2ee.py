import os
import sys
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "services", "ai-core")))

from nexus_ai.sync.e2ee import SyncManager, SecurityError

def test_e2ee_encryption_roundtrip():
    password = "SuperSecretMasterKey2026!"
    sync = SyncManager(master_password=password)

    payload = {
        "user_id": "test_user_42",
        "chat_history": [{"role": "user", "content": "My private API data"}],
        "knowledge_graph": {"nodes": ["EntityA", "EntityB"]}
    }

    # Encrypt
    encrypted_pkg = sync.encrypt_payload(payload)
    assert isinstance(encrypted_pkg, str)
    # Ensure plaintext is not present in ciphertext
    assert "My private API data" not in encrypted_pkg
    assert "SuperSecretMasterKey2026!" not in encrypted_pkg

    # Decrypt
    decrypted = sync.decrypt_payload(encrypted_pkg)
    assert decrypted["user_id"] == "test_user_42"
    assert decrypted["chat_history"][0]["content"] == "My private API data"

def test_e2ee_tamper_detection():
    password = "SuperSecretMasterKey2026!"
    sync = SyncManager(master_password=password)

    payload = {"data": "confidential"}
    encrypted_pkg = sync.encrypt_payload(payload)

    # Tamper with the package string
    tampered_pkg = encrypted_pkg.replace("a", "b", 1)

    # Must raise SecurityError, never return corrupted or fake data
    with pytest.raises(SecurityError):
        sync.decrypt_payload(tampered_pkg)

def test_e2ee_wrong_password_rejection():
    sync1 = SyncManager(master_password="CorrectPassword123!")
    sync2 = SyncManager(master_password="WrongPassword999!")

    payload = {"secret": "nexus_secure_state"}
    encrypted = sync1.encrypt_payload(payload)

    # Decrypt with wrong password must fail
    with pytest.raises(SecurityError):
        sync2.decrypt_payload(encrypted)
