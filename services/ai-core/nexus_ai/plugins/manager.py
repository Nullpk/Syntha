import os
import importlib.util
from typing import Dict
from .sdk import NexusPlugin

class PluginManager:
    def __init__(self, plugin_dir: str = "./community_plugins"):
        self.plugin_dir = plugin_dir
        self.plugins: Dict[str, NexusPlugin] = {}
        if not os.path.exists(self.plugin_dir):
            os.makedirs(self.plugin_dir, exist_ok=True)
            
    def discover_and_load(self):
        """Scans the plugin directory and loads all valid Nexus plugins."""
        for filename in os.listdir(self.plugin_dir):
            if filename.endswith(".py") and not filename.startswith("__"):
                module_name = filename[:-3]
                file_path = os.path.join(self.plugin_dir, filename)
                
                # Dynamically load the module
                spec = importlib.util.spec_from_file_location(module_name, file_path)
                if spec and spec.loader:
                    module = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(module)
                    
                    # Find classes that inherit from NexusPlugin
                    for attr_name in dir(module):
                        attr = getattr(module, attr_name)
                        if isinstance(attr, type) and issubclass(attr, NexusPlugin) and attr is not NexusPlugin:
                            instance = attr()
                            meta = instance.get_metadata()
                            self.plugins[meta.id] = instance
                            print(f"Loaded Plugin: {meta.name} (v{meta.version})")

    def get_all_plugins(self) -> Dict[str, NexusPlugin]:
        return self.plugins
