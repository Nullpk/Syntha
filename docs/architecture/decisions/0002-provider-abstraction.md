# 0002 - Provider Abstraction

## Status
Accepted

## Context
Nexus AI must support various LLM providers (local and cloud) without tightly coupling the application logic to any specific provider's API.

## Decision
We will define a unified `LLMProvider` interface in the Python AI core. All external APIs (OpenAI, Anthropic, Gemini, Ollama) will be implemented as adapters implementing this interface. 

## Consequences
- Simplifies adding new models.
- The Intelligence Router can swap models transparently.
- Requires maintaining our own common abstraction layer.
