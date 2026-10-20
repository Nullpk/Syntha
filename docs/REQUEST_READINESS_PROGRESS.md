# Request readiness and blocked search handling

2026-10-20

The reported `find me cheapest filight` request previously triggered a literal browser search before collecting route/dates. Google returned a challenge page whose policy/help links were displayed as successful search results.

Changes:
- Direct actions receive a separate local-model readiness assessment using recent conversation history. The model lists essential missing choices. A nonempty list returns a clarification without tools. Question formatting uses the list directly to avoid invented dates/cities from a second generation.
- Browser search recognizes Google `/sorry` and common human-verification/unusual-traffic page text before extracting links. These responses are blocked, have no results, and are not captured as successful training trajectories. No challenge bypass is attempted.
- Successful navigation wording now distinguishes extracted links from verified answers.

Validation: 48 focused tests passed, including no tools during clarification, history, blocked-page recognition, and no training capture for blocked searches. `scripts/verify_request_readiness.py` runs real Nullpk 3B in an isolated source copy. Reports v1–v5 retain unsuccessful iterations. Final report: `baseline/request-readiness-v5-2026-10-20.json`.

The exact reported flight prompt now returns `Could you provide departure city, destination city?` without a browser call. This omits dates, so it is only a partial clarification. The final six-case routing measurement is 4/6, not a general readiness pass: restaurant booking still bypasses clarification, and a fully specified one-way flight redundantly asks for departure date. Earlier generated questions invented dates/cities; direct rendering of model-listed fields removes that generation stage. Full semantic reliability, multi-turn task resolution, semantic query construction, and independently verified price comparison remain unfinished. No claim of flight-price comparison success is made.


## Multi-turn follow-up

The router now considers up to 12 recent messages. Classification receives user requests and updates together. Readiness receives user text only, avoiding assistant questions as apparent user requirements. When the model claims a choice is missing, up to four fields receive a bounded literal-evidence review. Only a nonempty exact quote from user text can clear a claimed omission. This is a model-based semantic check plus deterministic grounding, not a flight-specific answer.

When clarification is complete, web_search receives concatenated user requests/updates, preserving supplied route/date details even when the generated requested_result summary omits them. Tests cover short clarification answers reaching the tool and a false missing-date claim being cleared by literal evidence. 58 focused tests passed.

Real Nullpk 3B diagnostic `baseline/request-readiness-v10-2026-10-20.json`: 3/3 selected cases passed (incomplete flight asks before tools; general documentation search proceeds; multi-turn route/date becomes DIRECT_ACTION with query `Find cheapest flights Lahore to Dubai November 12 2026, one way`). Name reply remained conversational. This is a small diagnostic, not a general readiness benchmark. Earlier v6–v9 failures are preserved; the attempted structured-choice extraction was rejected after regression and is not shipped.

Remaining limitations: initial flight clarification still misses departure date in the measured prompt; the evidence-review model can semantically misidentify a quote even though literal grounding prevents fabricated quotes; a short history window can omit old details; concatenated user history may include unrelated older topics. There is no durable pending-search state machine yet, no weight training, and live API search still requires the configured search key. Do not claim these three selected routing cases prove fully reliable travel assistance.
