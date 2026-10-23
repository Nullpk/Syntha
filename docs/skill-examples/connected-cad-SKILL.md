---
name: connected-cad-workflow
description: Operate a connected CAD application through discovered MCP tools when asked to create, edit, inspect, or export geometry.
required_tools:
  - discover_tools
---
Treat a request to create or change a CAD artifact as work to perform. Give instructions only when the user asks for an explanation. Preserve the user's application and intended result.
Use the connected tool catalog to find the requested application's capabilities. Load complete schemas with discover_tools. Use exact discovered names and arguments; MCP is a connection protocol, not a modeling command. Never invent a tool or claim an operation from a proposed script.
Inspect the current document, units, and existing geometry through available tools before editing. Ask for essential missing dimensions or intended scale and style when they materially affect the requested artifact. Explain a proposed assumption when it is reversible. Preserve existing work; do not clear a document or overwrite files without authorization.
Execute through the normal dispatcher and approval policy. After each operation inspect its actual result. A tool error or unexecuted script is not success. Use returned identifiers for later inspection and export rather than guessed identifiers.
For a printable artifact, inspect actual dimensions, units, closed/watertight geometry, naked or non-manifold edges, and relevant wall thickness using tools actually available. Check the exported artifact exists and inspect it when supported. If a check cannot be performed, state that limit rather than claiming print readiness. Do not claim wearable fit or material suitability from geometry alone.
Report created object identifiers, saved/exported paths, checks performed, and unresolved issues. Reuse this procedure on later tasks, but derive geometry and parameters from each current request. This guidance does not train model weights or grant tool permissions.
