from typing import Dict, Any, List
from nexus_ai.providers.base import LLMProvider, ChatRequest, ChatMessage
from nexus_ai.rag.store import VectorStore
from nexus_ai.mcp.manager import MCPManager
from nexus_ai.agent.memory import MemoryManager

class IntelligenceRouter:
    def __init__(self, provider: LLMProvider, vector_store: VectorStore, mcp_manager: MCPManager, memory_manager: MemoryManager):
        self.provider = provider
        self.vector_store = vector_store
        self.mcp_manager = mcp_manager
        self.memory_manager = memory_manager

    async def process_message(self, user_message: str, session_history: List[Dict[str, str]] = None, training_mode: bool = False) -> Any:
        # Step 1: Inject Memory
        facts = self.memory_manager.get_relevant_facts(user_message)
        memory_context = "User Facts:\n- " + "\n- ".join(facts) if facts else "No known user facts."

        # Step 2: Inject Knowledge (RAG)
        rag_results = self.vector_store.search(user_message, limit=3)
        knowledge_context = "Project Knowledge:\n"
        if rag_results:
            for idx, res in enumerate(rag_results):
                knowledge_context += f"Document {idx+1}:\n{res['content']}\n"
        else:
            knowledge_context += "No project knowledge found."

        # Step 3: Inject Tools
        tools = self.mcp_manager.get_all_tools()
        tools_context = f"Available Tools: {len(tools)} tools registered." # MVP simplification

        system_prompt = f"""You are Nexus AI, a Personal AI Operating System.
        
{memory_context}

{knowledge_context}

{tools_context}

You have the ability to execute actions on the user's computer.
To run a shell command, output EXACTLY this format in your response:
<RUN_COMMAND>your_command_here</RUN_COMMAND>

To navigate a browser to a URL and extract its text, output EXACTLY this format:
<BROWSER_NAVIGATE>https://example.com</BROWSER_NAVIGATE>

Only use these tools if necessary to fulfill the user's request. The user will be prompted to approve the action before it executes, and the result will be fed back to you.
"""
        messages = [ChatMessage(role="system", content=system_prompt)]
        
        if session_history:
            for msg in session_history:
                messages.append(ChatMessage(role=msg["role"], content=msg["content"]))
                
        messages.append(ChatMessage(role="user", content=user_message))

        request = ChatRequest(
            model="default",
            messages=messages,
            stream=False
        )

        # In production, we'd loop for tool usage. For MVP router, just dispatch chat.
        response = await self.provider.chat(request)
        if training_mode:
            from nexus_ai.forge.distillation import forge
            steps = [{"action": "chat", "result": response.content}]
            forge.capture_trajectory(user_message, "User Training Mode", steps)
            
        return response
