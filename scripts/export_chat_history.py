import sys
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")
import json
import re
import os
import sys
import shutil
import argparse

CURRENT_SESSION_ID = "cba6def8-7092-4145-8e67-3c44efbd2300"

def export_chat_history(session_id=CURRENT_SESSION_ID):
    brain_base = r"C:\Users\naqas\.gemini\antigravity-ide\brain"
    src_dir = os.path.join(brain_base, session_id, ".system_generated", "logs")
    workspace_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    dest_dir = os.path.join(workspace_root, "chat_history")
    
    os.makedirs(dest_dir, exist_ok=True)
    
    if not os.path.exists(src_dir):
        print(f"❌ Source directory does not exist: {src_dir}")
        return False

    # 1. Copy JSONL transcripts for this session
    src_transcript = os.path.join(src_dir, "transcript.jsonl")
    src_transcript_full = os.path.join(src_dir, "transcript_full.jsonl")

    if os.path.exists(src_transcript):
        shutil.copy2(src_transcript, os.path.join(dest_dir, "transcript.jsonl"))
        shutil.copy2(src_transcript, os.path.join(dest_dir, f"transcript_{session_id[:8]}.jsonl"))
    if os.path.exists(src_transcript_full):
        shutil.copy2(src_transcript_full, os.path.join(dest_dir, "transcript_full.jsonl"))
        shutil.copy2(src_transcript_full, os.path.join(dest_dir, f"transcript_full_{session_id[:8]}.jsonl"))
    print(f"✅ Copied transcript.jsonl and transcript_full.jsonl for session {session_id[:8]} to chat_history")

    # 2. Parse transcript_full.jsonl (or transcript.jsonl as fallback) into dialog turns
    src_file = src_transcript_full if os.path.exists(src_transcript_full) else src_transcript
    entries = []

    with open(src_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except Exception:
                continue

            step_type = item.get("type")
            source = item.get("source")
            ts = item.get("created_at", "")
            content = item.get("content", "")

            if step_type == "USER_INPUT" and source == "USER_EXPLICIT":
                # Extract content from <USER_REQUEST> if present
                m = re.search(r"<USER_REQUEST>(.*?)</USER_REQUEST>", content, re.DOTALL)
                user_text = m.group(1).strip() if m else content.strip()
                if user_text:
                    entries.append({
                        "role": "User",
                        "timestamp": ts,
                        "content": user_text
                    })
            elif step_type == "PLANNER_RESPONSE" and source == "MODEL":
                if content and content.strip():
                    entries.append({
                        "role": "Assistant",
                        "timestamp": ts,
                        "content": content.strip()
                    })

    print(f"✅ Parsed {len(entries)} dialog turns from session {session_id[:8]}.")

    # 3. Format Markdown log
    def write_dialog_log(filepath, title_suffix=""):
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(f"# Nexus AI OS — Engineering Session Chat Log{title_suffix}\n\n")
            f.write(f"Session ID: `{session_id}`\n\n")
            f.write("---\n\n")
            for entry in entries:
                role = entry["role"]
                ts = entry["timestamp"]
                icon = "👤" if role == "User" else "🤖"
                f.write(f"## {icon} {role} ({ts})\n\n")
                f.write(f"{entry['content']}\n\n---\n\n")

    latest_md = os.path.join(dest_dir, "LATEST_SESSION_CHAT_LOG.md")
    write_dialog_log(latest_md)
    session_md = os.path.join(dest_dir, f"SESSION_{session_id[:8]}_CHAT_LOG.md")
    write_dialog_log(session_md, f" ({session_id[:8]})")
    print(f"✅ Generated {latest_md} and {session_md}")

    # 4. Update NEXUS_FULL_CHAT_LOG.md cleanly
    full_log_path = os.path.join(dest_dir, "NEXUS_FULL_CHAT_LOG.md")
    marker = f"# --- SESSION CONTINUATION (Session: {session_id}) ---"
    
    existing_full = ""
    if os.path.exists(full_log_path):
        with open(full_log_path, "r", encoding="utf-8") as f:
            existing_full = f.read()

    if marker in existing_full:
        base_history = existing_full.split(marker)[0].rstrip()
    else:
        base_history = existing_full.rstrip()

    with open(full_log_path, "w", encoding="utf-8") as f:
        f.write(base_history)
        f.write(f"\n\n\n{marker}\n\n")
        for entry in entries:
            role = entry["role"]
            ts = entry["timestamp"]
            icon = "👤" if role == "User" else "🤖"
            f.write(f"## {icon} {role} ({ts})\n\n")
            f.write(f"{entry['content']}\n\n---\n\n")
    print(f"✅ Updated {full_log_path}")
    return True

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Export chat history to markdown and JSONL")
    parser.add_argument("--session-id", default=CURRENT_SESSION_ID, help="Conversation session ID")
    args = parser.parse_args()
    export_chat_history(args.session_id)
