from typing import Dict, Any, List, Optional
from abc import ABC, abstractmethod
from pydantic import BaseModel

class PluginMetadata(BaseModel):
    id: str
    name: str
    version: str
    description: str
    author: str
    required_permissions: List[str] = []

class ToolParam(BaseModel):
    name: str
    type: str
    description: str
    required: bool = True

class PluginTool(BaseModel):
    name: str
    description: str
    parameters: List[ToolParam]

class NexusPlugin(ABC):
    """
    Base class for all Nexus AI plugins.
    Third-party developers inherit from this to create custom skills and agents.
    """
    
    @abstractmethod
    def get_metadata(self) -> PluginMetadata:
        """Returns metadata about the plugin, including required OS permissions."""
        pass

    @abstractmethod
    def get_tools(self) -> List[PluginTool]:
        """Returns a list of tools this plugin exposes to the LLM."""
        pass

    @abstractmethod
    async def execute_tool(self, tool_name: str, args: Dict[str, Any]) -> Any:
        """Executes a specific tool exposed by the plugin."""
        pass

    async def on_install(self):
        """Lifecycle hook called when the plugin is first installed."""
        pass
        
    async def on_uninstall(self):
        """Lifecycle hook called when the plugin is removed."""
        pass
