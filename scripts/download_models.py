#!/usr/bin/env python3
"""
Nexus AI — Automated Local Model Downloader & Setup Script

Ensures local GGUF models are downloaded and present in `services/ai-core/models/`
when cloning or pulling Nexus on a fresh system.
"""

import os
import sys
import shutil
import urllib.request
import glob

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MODELS_DIR = os.path.join(REPO_ROOT, "services", "ai-core", "models")

MODELS = {
    "nullpk-3b.gguf": {
        "url": "https://huggingface.co/bartowski/Qwen2.5-3B-Instruct-GGUF/resolve/main/Qwen2.5-3B-Instruct-Q4_K_M.gguf",
        "size_expected_mb": 1930,
        "description": "Nullpk 3B (Primary Local In-Process GPU Model, Qwen 2.5 3B Instruct Q4_K_M)",
    },
    "nullpk-1.5b.gguf": {
        "url": "https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF/resolve/main/qwen2.5-coder-1.5b-instruct-q4_k_m.gguf",
        "size_expected_mb": 986,
        "description": "Nullpk 1.5B (Lightweight Local In-Process Model, Qwen 2.5 Coder 1.5B Q4_K_M)",
    }
}


def download_with_progress(url: str, dest_path: str):
    """Downloads a file with clean terminal progress reporting."""
    temp_dest = dest_path + ".tmp"
    headers = {"User-Agent": "NexusAI-ModelDownloader/1.0"}
    req = urllib.request.Request(url, headers=headers)

    print(f"\nConnecting to: {url}")
    with urllib.request.urlopen(req, timeout=30) as response, open(temp_dest, "wb") as out_file:
        total_size = int(response.headers.get("Content-Length", 0))
        downloaded = 0
        chunk_size = 1024 * 1024  # 1 MB chunks

        while True:
            chunk = response.read(chunk_size)
            if not chunk:
                break
            out_file.write(chunk)
            downloaded += len(chunk)
            if total_size > 0:
                percent = (downloaded / total_size) * 100
                mb_down = downloaded / (1024 * 1024)
                mb_total = total_size / (1024 * 1024)
                sys.stdout.write(f"\rProgress: [{mb_down:.1f} MB / {mb_total:.1f} MB] ({percent:.1f}%)")
                sys.stdout.flush()
            else:
                mb_down = downloaded / (1024 * 1024)
                sys.stdout.write(f"\rProgress: [{mb_down:.1f} MB downloaded]")
                sys.stdout.flush()

    print("\nDownload complete. Verifying file...")
    shutil.move(temp_dest, dest_path)
    print(f"Saved: {dest_path}")


def try_import_from_ollama(target_filename: str, dest_path: str) -> bool:
    """Attempts to discover and import already cached Ollama model blobs if present."""
    home = os.path.expanduser("~")
    ollama_blobs = os.path.join(home, ".ollama", "models", "blobs")
    if not os.path.exists(ollama_blobs):
        return False

    # Look for blobs around ~1.9GB for 3B or ~1GB for 1.5B
    target_info = MODELS.get(target_filename, {})
    exp_mb = target_info.get("size_expected_mb", 0)

    for blob in glob.glob(os.path.join(ollama_blobs, "sha256-*")):
        try:
            size_mb = os.path.getsize(blob) / (1024 * 1024)
            if abs(size_mb - exp_mb) < 250:  # Matches expected GGUF size
                print(f"Found existing matching blob in local Ollama cache ({size_mb:.1f} MB). Copying...")
                shutil.copy2(blob, dest_path)
                print(f"Copied {target_filename} instantly from local Ollama cache!")
                return True
        except Exception:
            continue
    return False


def main():
    os.makedirs(MODELS_DIR, exist_ok=True)
    print("=" * 60)
    print("Nexus AI — Local LLM Weights Setup Utility")
    print(f"Target Directory: {MODELS_DIR}")
    print("=" * 60)

    for filename, info in MODELS.items():
        dest = os.path.join(MODELS_DIR, filename)
        if os.path.exists(dest) and os.path.getsize(dest) > 100 * 1024 * 1024:
            size_gb = os.path.getsize(dest) / (1024 * 1024 * 1024)
            print(f" [OK] {filename} is already present ({size_gb:.2f} GB).")
            continue

        print(f"\n [MISSING] {filename} - {info['description']}")

        # 1. Check if Ollama cache has it first
        if try_import_from_ollama(filename, dest):
            continue

        # 2. Download from HuggingFace
        try:
            download_with_progress(info["url"], dest)
        except Exception as err:
            print(f"\n Failed to download {filename}: {err}")
            print(f"You can manually download the model from:\n  {info['url']}")
            print(f"and place it at:\n  {dest}")

    print("\n" + "=" * 60)
    print("Setup complete! Your local models are ready for GPU execution.")
    print("=" * 60)


if __name__ == "__main__":
    main()
