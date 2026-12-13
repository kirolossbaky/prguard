"""Specialist reviewer agents. Each returns structured findings, never prose."""
from .security import SecurityAgent
from .performance import PerformanceAgent
from .coverage import CoverageAgent
from .quality import QualityAgent


def default_agents(config=None):
    return [
        SecurityAgent(config),
        PerformanceAgent(config),
        CoverageAgent(config),
        QualityAgent(config),
    ]
