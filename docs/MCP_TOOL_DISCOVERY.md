# Connected CAD tool discovery and guidance

2026-10-21. The reported request to create a printable shoe in Rhino received a tutorial. Rhino was connected with 32 tools, but the planner and executor exposed only the first 15 registered tools, hiding the connected CAD tools. The MCP wrapper also discarded their input schemas and could collide when two servers used the same tool name.

The planner now sees a name/description catalog of registered tools. The executor sees that catalog and a read-only `discover_tools` capability that loads up to eight named schemas. Successfully discovered tools are remembered on the task and their full schemas are included in subsequent execution prompts. MCP definitions preserve nested argument schemas under an `arguments` object and use server-qualified identities. Disconnect/reconnect refresh removes stale tools. Discovery cannot execute a target tool or bypass its existing sensitive-action approval policy. Discovery alone is excluded from final task-success evidence.

The semantic intent gate now explains collaborative creation requests and distinguishes them from tutorial questions without a Rhino keyword route. After the gate identifies an action, a later CHAT subtype cannot silently downgrade it into an instructional answer. Explicit CHAT mode remains conversational. The authenticated `/agent/route/preview` endpoint performs classification without executing tools.

A reusable instruction skill, `connected-cad-workflow`, was installed and enabled in Nexus. Source: `skill-examples/connected-cad-SKILL.md`. It teaches discovery of actual tool names/schemas, inspecting document state and units, resolving material missing requirements, preserving existing work, executing through normal authorization, and verifying geometry/export before claiming print readiness. One Gemini teacher consultation returned only an incomplete intent-recognition fragment; that fragment was not installed as a complete lesson. The saved skill is reviewed procedural guidance authored for this workflow, not a trained model adapter.

Live Nullpk 3B checks:

- The exact reported request routes to CODING_TASK, which enters the action runtime. The category is broad; it is not yet a geometry execution result. The classifier's resolved paraphrase changed MCP to MIP, so the original user objective remains the authoritative execution input.
- A tutorial-control question stays CHAT.
- In a tool-selection preview the first response chose one real Rhino tool and invented `g1_list_objects`. After one ordinary unavailable-tool validation message, it corrected its choice to the registered `get_context` tool. Both attempts are retained in `baseline/rhino-tool-discovery-2026-10-21.json`.
- Routing evidence is retained in `baseline/rhino-routing-2026-10-21.json`.

The native previews did not execute Rhino commands or modify geometry. They verify routing and schema selection with correction, not a completed printable shoe, arbitrary CAD competence, or neural weight learning. Geometry-specific independent outcome checks are still needed before claiming general CAD task correctness. Existing saved plans/skills using old unqualified dynamic MCP names may require replanning or updating their required tool names.

Validation: 122 selected regression tests passed. Tests cover preserved nested schemas, server identity collisions, stale-tool removal, visibility beyond the first 15 tools, discovered schema reuse, approval enforcement, action subtype preservation, and rejection of discovery-only success.
