"""
PrioritizeBoth Strategy - Solid core strategy
Always admits people with both attributes, otherwise admits anyone with at least one
"""

from strategies.base import AdmissionStrategy, StrategyMetadata


class PrioritizeBoth(AdmissionStrategy):
    """Always admits people with both attributes, otherwise admits anyone with at least one."""
    
    def _get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="PrioritizeBoth",
            version="1.0.0",
            author="Core Team",
            description="Always admits people with both attributes, otherwise admits anyone with at least one",
            category="core", 
            min_performance_rank=15,
            tags=["simple", "dual-priority"]
        )
    
    def make_decision(self, attributes: dict, stats: dict) -> bool:
        w = 1 if attributes.get("well_dressed") else 0
        y = 1 if attributes.get("young") else 0

        if (w + y) >= 2:
            return True
        return (w + y) >= 1