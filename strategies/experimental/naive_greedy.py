"""
NaiveGreedy Strategy - Simple experimental baseline
Admits anyone with at least one desired attribute
"""

from strategies.base import AdmissionStrategy, StrategyMetadata


class NaiveGreedy(AdmissionStrategy):
    """Admits anyone with at least one desired attribute."""
    
    def _get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="NaiveGreedy",
            version="1.0.0",
            author="Core Team",
            description="Simple baseline - admits anyone with at least one desired attribute",
            category="experimental",
            min_performance_rank=12,
            tags=["baseline", "simple", "greedy"]
        )
    
    def make_decision(self, attributes: dict, stats: dict) -> bool:
        return any(attributes.values())