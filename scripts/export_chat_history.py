import json
import re
import os
import shutil

src_dir = r"C:\Users\naqas\.gemini\antigravity-ide\brain\a6de7aa0-57d9-4645-a92a-906f9d6d484d\.system_generated\logs"
dest_dir = r"c:\Users\naqas\Desktop\Programming\Nexus\chat_history"

os.makedirs(dest_dir, exist_ok=True)

# 1. Copy JSONL transcripts
src_transcript = os.path.join(src_dir, "transcript.jsonl")
src_transcript_full = os.path.join(src_dir, "transcript_full.jsonl")

if os.path.exists(src_transcript):
    shutil.copy2(src_transcript, os.path.join(dest_dir, "transcript.jsonl"))
if os.path.exists(src_transcript_full):
    shutil.copy2(src_transcript_full, os.path.join(dest_dir, "transcript_full.jsonl"))
print("Copied transcript.jsonl and transcript_full.jsonl to chat_history")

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
            # Skip empty or internal system messages
            if user_text:
                entries.append({
                    "role": "User",
                    "timestamp": ts,
                    "content": user_text
                })
        elif step_type == "PLANNER_RESPONSE" and source == "MODEL":
            if content and content.strip():
                # Avoid logging internal thinking or empty tool call wrappers
                entries.append({
                    "role": "Assistant",
                    "timestamp": ts,
                    "content": content.strip()
                })

print(f"Parsed {len(entries)} chat dialog turns from current session.")

# 3. Format LATEST_SESSION_CHAT_LOG.md
output_md = os.path.join(dest_dir, "LATEST_SESSION_CHAT_LOG.md")
with open(output_md, "w", encoding="utf-8") as f:
    f.write("# Nexus AI OS — Engineering Session Chat Log\n\n")
    f.write("Session ID: `a6de7aa0-57d9-4645-a92a-906f9d6d484d`\n\n")
    f.write("---\n\n")
    for entry in entries:
        role = entry["role"]
        ts = entry["timestamp"]
        icon = "👤" if role == "User" else "🤖"
        f.write(f"## {icon} {role} ({ts})\n\n")
        f.write(f"{entry['content']}\n\n---\n\n")

print(f"Generated {output_md}")

# 4. Update NEXUS_FULL_CHAT_LOG.md cleanly
full_log_path = os.path.join(dest_dir, "NEXUS_FULL_CHAT_LOG.md")
if os.path.exists(full_log_path):
    with open(full_log_path, "r", encoding="utf-8") as f:
        existing_full = f.read()

    # Split before the session continuation marker if already present
    marker = "# --- SESSION CONTINUATION (Session: a6de7aa0-57d9-4645-a92a-906f9d6d484d) ---"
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
    print("Updated NEXUS_FULL_CHAT_LOG.md")
