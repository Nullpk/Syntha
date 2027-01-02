"""
Syntha Safe Autonomous Self-Play / RLVR Explorer

Enables Nullpk to improve WITHOUT a cloud teacher through Verifiable Rewards:
1. Optional grounded doc reading from allowlisted official documentation domains -> Semantic Memory.
2. Self-generated practice challenges with objective, executable verification assertions.
3. Best-of-N local rollouts graded by sandboxed execution (AST-checked, temp-dir isolated, 8s timeout).
4. Zero model collapse: ONLY physically passing solutions enter VERIFIED_SUCCESS trajectories;
   failed vs passing rollouts on the same challenge automatically produce DPO preference pairs.

Preserves all existing Teacher Mode (Gemini/Claude/OpenAI) and Forge pipelines untouched.
"""

from __future__ import annotations

import ast
import asyncio
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from pydantic import BaseModel, Field

from nexus_ai.forge.skill_compiler import skill_compiler
from nexus_ai.forge.trajectories import trajectory_recorder
from nexus_ai.providers.base import ChatMessage, ChatRequest

logger = logging.getLogger("nexus.forge.self_play")

ALLOWED_DOC_DOMAINS = {
    "docs.python.org",
    "docs.blender.org",
    "developer.rhino3d.com",
    "fastapi.tiangolo.com",
    "react.dev",
    "tauri.app",
    "developer.mozilla.org",
    "pypi.org",
    "docs.rs",
    "pydantic.dev",
}

BLOCKED_IMPORTS = {
    "subprocess",
    "ctypes",
    "multiprocessing",
    "socket",
    "winreg",
    "shutil",
    "urllib",
    "requests",
    "httpx",
    "http",
    "ftplib",
    "smtplib",
    "telnetlib",
    "webbrowser",
    "pathlib",
    "os",
    "sys",
}

BLOCKED_CALLS = {"eval", "exec", "__import__", "compile", "open", "input"}


class SelfPlayConfig(BaseModel):
    domain: str = "python"  # "python" | "json_tools" | "cad_math"
    topic: str = "algorithms, parsing, and structured data utilities"
    doc_urls: List[str] = Field(default_factory=list)
    max_challenges: int = Field(default=3, ge=1, le=10)
    rollouts_per_challenge: int = Field(default=3, ge=1, le=4)
    model: str = "nullpk-7b"
    compile_skills: bool = False
    timeout_seconds: int = Field(default=8, ge=2, le=20)


def validate_doc_url(url: str) -> Tuple[bool, str]:
    """Allow only HTTPS URLs on explicitly allowlisted official documentation domains."""
    try:
        parsed = urlparse(url.strip())
    except Exception:
        return False, "Malformed URL"
    if parsed.scheme != "https":
        return False, "Only https:// documentation URLs are allowed for self-play"
    if parsed.username or parsed.password:
        return False, "Credentialed URLs are blocked"
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_DOC_DOMAINS:
        return False, f"Domain '{host}' is not in ALLOWED_DOC_DOMAINS"
    return True, "ok"


def audit_python_ast(code: str) -> Tuple[bool, str]:
    """Fail-closed AST security check before executing any self-generated Python code."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return False, f"SyntaxError: {exc}"

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_mod = alias.name.split(".")[0]
                if root_mod in BLOCKED_IMPORTS:
                    return False, f"Blocked import: '{root_mod}'"
        elif isinstance(node, ast.ImportFrom):
            root_mod = (node.module or "").split(".")[0]
            if root_mod in BLOCKED_IMPORTS:
                return False, f"Blocked import-from: '{root_mod}'"
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in BLOCKED_CALLS:
                return False, f"Blocked builtin call: '{node.func.id}'"
            if isinstance(node.func, ast.Attribute) and node.func.attr in ("system", "popen", "remove", "unlink", "rmdir"):
                return False, f"Blocked attribute call: '{node.func.attr}'"
    return True, "ok"


def execute_verified_python(solution_code: str, test_code: str, timeout_seconds: int = 8) -> Tuple[bool, str]:
    """
    Execute solution_code + test_code in an isolated temp directory with AST security checks
    and a strict timeout. Returns (passed, evidence_or_error).
    """
    combined = f"{solution_code.strip()}\n\n# --- VERIFICATION TESTS ---\n{test_code.strip()}\nprint('__SYNTHA_SELF_PLAY_PASS__')\n"
    ok_ast, reason = audit_python_ast(combined)
    if not ok_ast:
        return False, f"AST safety check failed: {reason}"

    with tempfile.TemporaryDirectory(prefix="syntha_rlvr_") as tmpdir:
        script_path = os.path.join(tmpdir, "verify_challenge.py")
        with open(script_path, "w", encoding="utf-8") as f:
            f.write(combined)
        env = {
            "PATH": os.environ.get("PATH", ""),
            "SYSTEMROOT": os.environ.get("SYSTEMROOT", r"C:\Windows"),
            "TEMP": tmpdir,
            "TMP": tmpdir,
            "PYTHONIOENCODING": "utf-8",
        }
        try:
            proc = subprocess.run(
                [sys.executable, "-I", script_path],
                cwd=tmpdir,
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
            )
            if proc.returncode == 0 and "__SYNTHA_SELF_PLAY_PASS__" in (proc.stdout or ""):
                return True, f"Passed isolated execution (exit 0, {len(test_code.splitlines())} test lines)"
            err = (proc.stderr or proc.stdout or f"exit_code={proc.returncode}").strip()
            return False, err[:500]
        except subprocess.TimeoutExpired:
            return False, f"Execution timed out after {timeout_seconds}s"
        except Exception as exc:
            return False, f"Sandbox execution error: {exc}"


def _extract_code_block(text: str) -> str:
    m = re.search(r"```(?:python)?\s*(.*?)```", text or "", flags=re.S)
    return (m.group(1) if m else (text or "")).strip()


def _extract_json_payload(text: str) -> Any:
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    return json.loads(cleaned)


class SelfPlayExplorer:
    def __init__(self, state_dir: Optional[str] = None):
        if state_dir:
            self.state_dir = state_dir
        else:
            base_dir = os.path.dirname(os.path.abspath(__file__))
            self.state_dir = os.path.abspath(os.path.join(base_dir, "..", "..", "training_data"))
        os.makedirs(self.state_dir, exist_ok=True)
        self.dpo_path = os.path.join(self.state_dir, "dpo_self_play_pairs.jsonl")
        self.state_path = os.path.join(self.state_dir, "self_play_state.json")
        self._stop_requested = False
        self._running = False
        self._stats: Dict[str, Any] = self._load_state()

    def _load_state(self) -> Dict[str, Any]:
        if os.path.exists(self.state_path):
            try:
                with open(self.state_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return {
            "total_sessions": 0,
            "total_challenges_attempted": 0,
            "total_verified_wins": 0,
            "total_dpo_pairs_generated": 0,
            "last_session": None,
        }

    def _save_state(self) -> None:
        tmp = self.state_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self._stats, f, indent=2)
        os.replace(tmp, self.state_path)

    def stop(self) -> Dict[str, Any]:
        self._stop_requested = True
        return {"status": "stopping" if self._running else "idle"}

    def get_status(self) -> Dict[str, Any]:
        return {
            "running": self._running,
            "stop_requested": self._stop_requested,
            "allowed_doc_domains": sorted(ALLOWED_DOC_DOMAINS),
            "dpo_pairs_file": self.dpo_path,
            **self._stats,
        }

    async def _ingest_doc_urls(self, doc_urls: List[str], memory_manager: Any = None) -> List[str]:
        """Safely fetch allowlisted official doc URLs and extract grounded snippets."""
        snippets: List[str] = []
        for url in doc_urls[:3]:
            ok, reason = validate_doc_url(url)
            if not ok:
                logger.warning("[SelfPlay] Skipping blocked doc URL %s: %s", url, reason)
                continue
            try:
                import urllib.request
                def _fetch(u: str) -> str:
                    req = urllib.request.Request(u, headers={"User-Agent": "Syntha-SelfPlay-Docs/1.0"})
                    with urllib.request.urlopen(req, timeout=10) as resp:
                        raw = resp.read(65536).decode("utf-8", errors="replace")
                    # Strip HTML tags to clean plain text
                    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw, flags=re.S | re.I)
                    text = re.sub(r"<[^>]+>", " ", text)
                    text = re.sub(r"\s+", " ", text).strip()
                    return text[:1800]

                doc_text = await asyncio.to_thread(_fetch, url)
                if doc_text:
                    snippets.append(f"[Doc: {url}]\n{doc_text}")
                    if memory_manager is not None:
                        try:
                            memory_manager.add_memory(
                                content=f"Grounded documentation from {url}: {doc_text[:600]}",
                                scope="semantic",
                                context="self_play_docs",
                                source="self_play_browser",
                            )
                        except Exception:
                            pass
            except Exception as exc:
                logger.warning("[SelfPlay] Failed to fetch %s: %s", url, exc)
        return snippets

    async def _propose_challenges(
        self,
        provider: Any,
        config: SelfPlayConfig,
        doc_context: str = "",
    ) -> List[Dict[str, str]]:
        """Ask Nullpk to propose concrete, self-verifiable challenges with pure-Python unit assertions."""
        domain_hints = {
            "python": "Focus on pure Python algorithms, parsing, data structures, and edge-case correctness.",
            "cad_math": "Focus on 3D CAD / geometry math in pure Python (bounding boxes, cylinder/sphere/box volumes, mesh vertex transforms, mm-to-meter unit conversions, 2-manifold edge checks).",
            "json_tools": "Focus on strict JSON tool-call payload builders, schema validators, and argument normalizers in pure Python using the json module.",
        }
        hint = domain_hints.get(config.domain, domain_hints["python"])
        prompt = (
            f"Generate {config.max_challenges} self-contained Python coding practice challenges on the topic: '{config.topic}' (domain: {config.domain}).\n"
            f"Domain guidance: {hint}\n"
            "Rules:\n"
            "- Each challenge must require writing ONE pure Python function (no os, sys, subprocess, network, or file I/O).\n"
            "- Provide `objective` (clear specification with exact function signature) and `test_code` (3-5 strict `assert` statements testing normal + edge cases).\n"
            "- Return ONLY a valid JSON array of objects: [{\"objective\": \"...\", \"test_code\": \"assert ...\"}]."
        )
        if doc_context:
            prompt += f"\n\nGrounded documentation context:\n{doc_context[:1500]}"

        req = ChatRequest(
            model=config.model,
            messages=[
                ChatMessage(role="system", content="You are an automated curriculum designer. Output strictly valid JSON array only."),
                ChatMessage(role="user", content=prompt),
            ],
            temperature=0.5,
            max_tokens=1400,
        )
        resp = await provider.chat(req)
        raw = _extract_json_payload(resp.content)
        if not isinstance(raw, list):
            return []
        valid: List[Dict[str, str]] = []
        for item in raw[: config.max_challenges]:
            if isinstance(item, dict) and item.get("objective") and item.get("test_code"):
                test_code = str(item["test_code"]).strip()
                ok_ast, _ = audit_python_ast(test_code)
                if ok_ast and "assert" in test_code:
                    valid.append({"objective": str(item["objective"]).strip(), "test_code": test_code})
        return valid

    def _append_dpo_pair(self, pair: Dict[str, Any]) -> None:
        with open(self.dpo_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(pair, ensure_ascii=False) + "\n")

    async def run_session(
        self,
        provider: Any,
        config: SelfPlayConfig,
        memory_manager: Any = None,
    ) -> Dict[str, Any]:
        """Run a bounded teacher-free Self-Play RLVR session."""
        if self._running:
            return {"status": "already_running"}

        self._running = True
        self._stop_requested = False
        started_at = time.time()
        session_results: List[Dict[str, Any]] = []
        verified_wins = 0
        dpo_created = 0
        compiled_skills: List[str] = []

        try:
            doc_snippets = await self._ingest_doc_urls(config.doc_urls, memory_manager=memory_manager)
            doc_context = "\n\n".join(doc_snippets)

            challenges = await self._propose_challenges(provider, config, doc_context=doc_context)
            if not challenges:
                return {"status": "no_valid_challenges", "docs_ingested": len(doc_snippets)}

            for ch in challenges:
                if self._stop_requested:
                    break
                objective = ch["objective"]
                test_code = ch["test_code"]

                best_pass: Optional[Tuple[str, str]] = None
                first_fail: Optional[Tuple[str, str]] = None

                for rollout_idx in range(config.rollouts_per_challenge):
                    if self._stop_requested:
                        break
                    temp = 0.2 if rollout_idx == 0 else min(0.85, 0.35 + 0.2 * rollout_idx)
                    solve_req = ChatRequest(
                        model=config.model,
                        messages=[
                            ChatMessage(
                                role="system",
                                content="Write clean, bug-free pure Python code solving the specification. Output ONLY Python code, no explanation.",
                            ),
                            ChatMessage(role="user", content=objective),
                        ],
                        temperature=temp,
                        max_tokens=768,
                    )
                    solve_resp = await provider.chat(solve_req)
                    candidate_code = _extract_code_block(solve_resp.content)
                    passed, evidence = await asyncio.to_thread(
                        execute_verified_python, candidate_code, test_code, config.timeout_seconds
                    )
                    if passed:
                        best_pass = (candidate_code, evidence)
                        if first_fail is not None:
                            break  # Already have both a win and a failure for DPO!
                        if rollout_idx == 0:
                            break  # Solved cleanly on first try
                    else:
                        if first_fail is None:
                            first_fail = (candidate_code, evidence)

                entry: Dict[str, Any] = {
                    "objective": objective[:140],
                    "passed": best_pass is not None,
                    "dpo_pair_generated": False,
                }

                if best_pass is not None:
                    verified_wins += 1
                    win_code, win_evidence = best_pass
                    traj = trajectory_recorder.record_trajectory(
                        objective=objective,
                        model_identity=config.model,
                        provenance="self_play_rlvr",
                        verification_passed=True,
                        consent_eligible=True,
                        training_approved=True,
                        outcome_evidence=win_evidence,
                        steps=[
                            {
                                "action": "Solve self-play challenge and verify in isolated Python sandbox",
                                "tool_name": "execute_code",
                                "parameters": {"code": win_code},
                                "output": {"verified": True, "evidence": win_evidence},
                                "success": True,
                                "verification_evidence": win_evidence,
                            }
                        ],
                    )
                    entry["trajectory_id"] = traj.id

                    if config.compile_skills:
                        skill = skill_compiler.compile_trajectory_to_skill(traj, domain=f"self_play_{config.domain}")
                        compiled_skills.append(skill.id)
                        entry["compiled_skill_id"] = skill.id

                    if first_fail is not None:
                        fail_code, fail_err = first_fail
                        self._append_dpo_pair({
                            "prompt": objective,
                            "chosen": win_code,
                            "rejected": fail_code,
                            "rejection_reason": fail_err,
                            "source": "self_play_rlvr",
                            "model": config.model,
                            "trajectory_id": traj.id,
                            "timestamp": time.time(),
                        })
                        dpo_created += 1
                        entry["dpo_pair_generated"] = True
                elif first_fail is not None:
                    entry["error"] = first_fail[1][:200]

                session_results.append(entry)

            summary = {
                "status": "stopped" if self._stop_requested else "completed",
                "domain": config.domain,
                "topic": config.topic,
                "model": config.model,
                "docs_ingested": len(doc_snippets),
                "challenges_attempted": len(session_results),
                "verified_wins": verified_wins,
                "dpo_pairs_generated": dpo_created,
                "compiled_skills": compiled_skills,
                "duration_seconds": round(time.time() - started_at, 2),
                "results": session_results,
            }
            self._stats["total_sessions"] += 1
            self._stats["total_challenges_attempted"] += len(session_results)
            self._stats["total_verified_wins"] += verified_wins
            self._stats["total_dpo_pairs_generated"] += dpo_created
            self._stats["last_session"] = summary
            self._save_state()
            return summary
        finally:
            self._running = False
            self._stop_requested = False


self_play_explorer = SelfPlayExplorer()
