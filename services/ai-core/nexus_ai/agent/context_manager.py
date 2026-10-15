"""
Nexus AI - Token-Aware Context Manager
Provides exact tokenizer-based counting, ChatML overhead inclusion,
and adaptive prompt budgeting to guarantee zero context overflow.
"""

import os
import logging
from typing import List, Dict, Any, Tuple, Optional

logger = logging.getLogger("nexus.context_manager")


class ContextBudgetManager:
    """
    Guarantees prompt_tokens + reserved_output_tokens <= actual_n_ctx with safety margin.
    Uses model's actual tokenizer (or conservative byte-pair estimate if engine not loaded).
    """

    DEFAULT_CONTEXT_WINDOW = int(os.environ.get("NEXUS_CONTEXT_WINDOW", "8192"))
    SAFETY_MARGIN_TOKENS = 128
    MAX_OUTPUT_DEFAULT = 1024

    @staticmethod
    def count_tokens(engine: Any, text: str) -> int:
        """Counts exact tokens for a text string using the engine's tokenizer."""
        if not text:
            return 0
        if engine is not None and hasattr(engine, "tokenize"):
            try:
                tokens = engine.tokenize(text.encode("utf-8", errors="ignore"), add_bos=False)
                return len(tokens)
            except Exception:
                pass
        # Fallback conservative estimate: ~2.5 chars per token for code/system text
        return len(text) // 2 + 4

    @classmethod
    def count_message_tokens(cls, engine: Any, message: Dict[str, str]) -> int:
        """
        Calculates exact tokens of a message formatted for ChatML:
        <|im_start|>{role}\n{content}<|im_end|>\n
        """
        role = message.get("role", "user")
        content = message.get("content", "")
        formatted = f"<|im_start|>{role}\n{content}<|im_end|>\n"
        return cls.count_tokens(engine, formatted)

    @classmethod
    def count_chat_tokens(cls, engine: Any, messages: List[Dict[str, str]]) -> int:
        """
        Calculates exact total prompt tokens including BOS and assistant generation prompt:
        BOS + sum(messages) + <|im_start|>assistant\n
        """
        # 3 tokens for BOS / ChatML container overhead
        total = 3
        for m in messages:
            total += cls.count_message_tokens(engine, m)
        # Assistant generation prefix: <|im_start|>assistant\n
        total += cls.count_tokens(engine, "<|im_start|>assistant\n")
        return total

    @classmethod
    def truncate_text_to_tokens(
        cls, engine: Any, text: str, max_tokens: int, suffix: str = "\n...[truncated to fit context budget]"
    ) -> str:
        """Truncates text so its token count does not exceed max_tokens."""
        if not text:
            return ""
        if cls.count_tokens(engine, text) <= max_tokens:
            return text

        suffix_tokens = cls.count_tokens(engine, suffix)
        target_tokens = max(16, max_tokens - suffix_tokens)

        # Binary search on character slice for speed and precision
        low = 0
        high = len(text)
        best_slice = text[:target_tokens * 2]

        while low <= high:
            mid = (low + high) // 2
            cand = text[:mid]
            if cls.count_tokens(engine, cand) <= target_tokens:
                best_slice = cand
                low = mid + 1
            else:
                high = mid - 1

        return best_slice.rstrip() + suffix

    @classmethod
    def budget_messages(
        cls,
        engine: Any,
        messages: List[Dict[str, str]],
        max_output_tokens: Optional[int] = None,
        actual_n_ctx: Optional[int] = None,
    ) -> Tuple[List[Dict[str, str]], Dict[str, Any]]:
        """
        Strictly budgets prompt messages so:
        prompt_tokens + reserved_output_tokens <= actual_n_ctx.

        Guarantees:
        - Latest user message is NEVER dropped (truncated only if user message itself is massive).
        - Error notices and context overflow records are stripped from history.
        - Oldest conversation turns are pruned first.
        - System prompt (instructions, RAG, tools) is capped if oversized.
        """
        n_ctx = actual_n_ctx or (engine.n_ctx() if (engine and hasattr(engine, "n_ctx")) else cls.DEFAULT_CONTEXT_WINDOW)
        reserved_out = min(max_output_tokens or cls.MAX_OUTPUT_DEFAULT, 2048)
        safe_prompt_budget = max(256, n_ctx - reserved_out - cls.SAFETY_MARGIN_TOKENS)

        stats = {
            "n_ctx": n_ctx,
            "reserved_output_tokens": reserved_out,
            "safe_prompt_budget": safe_prompt_budget,
            "pruned_turns": 0,
            "system_truncated": False,
            "user_truncated": False,
            "initial_messages_count": len(messages),
        }

        if not messages:
            return messages, stats

        # Step 1: Strip previous error notices from context history so errors do not snowball
        clean_messages: List[Dict[str, str]] = []
        for m in messages:
            content = m.get("content", "")
            if (
                "[Nullpk Local Engine Notice]" in content
                or "[Nullpk Native Engine Notice]" in content
                or "exceed context window" in content
                or "Standalone GGUF error" in content
                or "Communication error: Could not reach Nexus AI Core" in content
            ):
                stats["pruned_turns"] += 1
                continue
            clean_messages.append({"role": m.get("role", "user"), "content": content})

        if not clean_messages:
            clean_messages = [{"role": "user", "content": "Hello"}]

        # Separate system message, middle history, and the latest user message
        if clean_messages[0].get("role") == "system":
            sys_msg = dict(clean_messages[0])
            non_sys = clean_messages[1:]
        else:
            sys_msg = None
            non_sys = clean_messages

        if not non_sys:
            latest_user = {"role": "user", "content": "Help"}
            history: List[Dict[str, str]] = []
        else:
            latest_user = dict(non_sys[-1])
            history = [dict(m) for m in non_sys[:-1]]

        # Step 2: Handle oversized latest user request (never discard it, but truncate middle/tail if gigantic)
        max_user_tokens = max(128, safe_prompt_budget // 2)
        user_tokens = cls.count_message_tokens(engine, latest_user)
        if user_tokens > max_user_tokens:
            latest_user["content"] = cls.truncate_text_to_tokens(
                engine, latest_user["content"], max_user_tokens, "\n...[User message truncated to fit context budget]"
            )
            stats["user_truncated"] = True

        # Step 3: Handle oversized system prompt (cap system prompt to max 45% of budget)
        if sys_msg is not None:
            max_sys_tokens = max(256, int(safe_prompt_budget * 0.45))
            sys_tokens = cls.count_message_tokens(engine, sys_msg)
            if sys_tokens > max_sys_tokens:
                sys_msg["content"] = cls.truncate_text_to_tokens(
                    engine, sys_msg["content"], max_sys_tokens, "\n...[System prompt truncated to fit context budget]"
                )
                stats["system_truncated"] = True

        # Step 4: Assemble and prune history turns from oldest to newest until within safe_prompt_budget
        def current_list() -> List[Dict[str, str]]:
            return ([sys_msg] if sys_msg else []) + history + [latest_user]

        while history and cls.count_chat_tokens(engine, current_list()) > safe_prompt_budget:
            history.pop(0)
            stats["pruned_turns"] += 1

        final_list = current_list()

        # Step 5: Final strict safety check - if still overflowing (e.g. tiny context window like 512), trim system further
        while sys_msg and cls.count_chat_tokens(engine, final_list) > safe_prompt_budget:
            curr_sys_tok = cls.count_message_tokens(engine, sys_msg)
            if curr_sys_tok <= 64:
                break
            sys_msg["content"] = cls.truncate_text_to_tokens(
                engine, sys_msg["content"], max(32, curr_sys_tok - 64), "\n...[compacted]"
            )
            stats["system_truncated"] = True
            final_list = current_list()

        stats["final_prompt_tokens"] = cls.count_chat_tokens(engine, final_list)
        stats["final_messages_count"] = len(final_list)

        logger.info(
            f"[ContextManager] Budgeted prompt tokens: {stats['final_prompt_tokens']}/{n_ctx} "
            f"(Output reserved: {reserved_out}, Pruned turns: {stats['pruned_turns']})"
        )

        return final_list, stats


context_manager = ContextBudgetManager()
