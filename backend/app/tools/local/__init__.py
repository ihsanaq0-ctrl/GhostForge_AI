"""Local tool adapters — tools that run directly on the platform machine."""
from app.tools.local.base import LocalTool
from app.tools.local.nmap import NmapTool
from app.tools.local.nuclei import NucleiTool
from app.tools.local.yara import YaraTool
from app.tools.local.volatility import VolatilityTool

__all__ = ["LocalTool", "NmapTool", "NucleiTool", "YaraTool", "VolatilityTool"]
