# Conversational routing repair — 20 October 2026

## Observed problem

The request `whats your name` became an autonomous task to navigate a name-collection website and create/search files. The old classifier forced all Agent-mode messages into task execution. The conversational system prompt also emphasized browser automation, broad system permissions, and proactive actions. Finally, a response-code interceptor could execute browser/app calls that appeared in model-generated text.

The erroneous plan was not evidence of training progress: it changed the user's requested outcome from an answer about the assistant to collecting a person's name.

## General repair

- Removed the old keyword intent classifier from the production router.
- Agent mode now grants the ability to execute requested actions; it does not itself select task execution.
- Nullpk 3B first describes the requested result and decides between conversation and external action. Only action requests receive a second model decision selecting the task category.
- Native JSON-schema constrained generation ensures routing decisions have a parseable structure. Invalid decisions keep tools unavailable for that turn.
- Conversational replies use a concise assistant identity and relevant reference context, without a tool catalogue or imperative browser directives.
- Removed automatic execution of code blocks from conversational responses. Model-generated prose/code is not action authorization.
- Direct browser handlers require an action intent; mentioning a URL in an explanatory question no longer bypasses the intent decision. Explicit search requests take precedence over navigation to a mentioned domain.
- Removed the canned greeting response. There is no phrase-specific name-response branch.

The system identity still tells the model that it is Nullpk inside Nexus, as normal assistant context. The model generates the actual answer.

## Evidence

Real model: `nullpk-3b.gguf`, SHA-256 `9c9f56a391a3abbd5b89d0245bf6106081bcc3173119d4229235dd9d23253f94`.

`docs/baseline/semantic-routing-2026-10-20-3b-v3.json` records **16/16** correctly routed regression cases, including typos, indirect identity questions, explanations mentioning browser/file operations, a question containing the reported example URL, and explicit website/search/coding actions.

For `whats your name`, the real model generated:

> My name is Nullpk.

The response had no task ID and no tool calls. This sentence came from native inference, not a stored response template.

An earlier seven-way model router still misclassified the reported question. A subsequent binary router passed 11/12 cases. Asking the model to describe the requested result before choosing conversation/action passed the expanded 16-case regression set. Keep those limitations in mind: this is a small regression set, not proof that all future intent decisions are correct.

Latest routing regression run: **13 passed**. A prior combined routing/native-isolation run passed **24 tests**. The previous direct-search routing failure is covered and now passes.

```powershell
.\services\ai-core\venv\Scripts\python.exe -m pytest tests/test_semantic_chat_routing.py tests/test_router_direct_actions.py tests/test_router_concurrency.py -q --disable-warnings
.\services\ai-core\venv\Scripts\python.exe scripts/verify_semantic_routing.py --output docs/baseline/semantic-routing-NEW-RUN-3b.json
```

## Limits and activation

This repairs the model's reasoning and execution flow. It does not change its weights or complete the self-training loop. General skill learning, teacher-assisted execution, recovered-failure verification, and the remaining Phase 1 acceptance checks are still open.

Verification used disposable source copies and the real local 3B weights. A live-backend readiness request timed out, so these results do not establish that the already-running backend has loaded the repair. Restart the Nexus Python backend to activate the changed source.

Later activation update: the idle backend was restarted and verified live. `live-routing-verification-2026-10-20.json` confirms the correct generated name response with no task/tools, and `live-file-verification-2026-10-20-3b.json` confirms a correctly completed file task. No further restart is needed for these changes.
