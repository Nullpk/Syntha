# Durable pending-search state

Implemented 2026-10-20.

Named conversations now retain unfinished search requests in a local SQLite store, separate from model weights and training data. Saved context contains user updates and clarification questions; no credentials or tool approvals are stored. The backend injects this store into the router. Anonymous/default sessions do not persist pending work, avoiding cross-client state leakage.

On a later turn the selected local model classifies the current goal relative to the pending request: CONTINUE, CANCEL, or NEW. Continuing uses saved request context even when the client supplies no history; cancellation removes the state; a new topic removes it and still processes the current question. Invalid relation output asks the user what to do and does not execute. CHAT mode does not resume pending tools.

Clarifications and failed web searches remain saved. A successful web search clears state; a handoff to an autonomous task clears the search state. Continuing user details are retained even if the router answers conversationally. Each named conversation is serialized within the running router. Different conversations remain independent. Changing workspace invalidates old pending work. Deleting/clearing a conversation clears its pending state. Requests expire after seven days and have explicit context-size limits.

Validation: 67 focused tests passed. These cover persistence across store/router recreation, session/workspace isolation, expiration, continue/cancel/new behavior, invalid classification, chat isolation, retry retention, and prior teacher/routing/runtime tests. Real Nullpk 3B diagnostic `baseline/pending-search-v2-2026-10-20.json` passed three selected relation cases. Downstream routing was stubbed in that diagnostic to isolate relationship classification; it does not prove end-to-end search completion. The earlier report retains a failed unrelated-topic case. The revised classifier first describes the current goal before choosing a relation.

Limitations: semantic relation classification can still be wrong; three cases are a smoke test only. No durable fact-extraction/state machine for arbitrary goals is claimed. Readiness limitations in REQUEST_READINESS_PROGRESS.md remain, including missing some required fields and a bounded history window. A live web search still requires a Brave Search API key. This change does not train model weights.
