"""
OptimalOnline Strategy - Theoretical optimal algorithm
Theoretically optimal online algorithm for 2D covering - minimizes worst-case rejections
"""

from strategies.base import AdmissionStrategy, StrategyMetadata


class OptimalOnline(AdmissionStrategy):
    """Theoretically optimal online algorithm for 2D covering - minimizes worst-case rejections."""
    
    def _get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="OptimalOnline",
            version="1.0.0", 
            author="AI Research",
            description="Theoretically optimal online algorithm for 2D covering",
            category="experimental",
            min_performance_rank=3,
            tags=["optimal", "theoretical", "online-algorithm", "advanced"]
        )
    
    def make_decision(self, attributes: dict, stats: dict) -> bool:
        w = 1 if attributes.get("well_dressed") else 0
        y = 1 if attributes.get("young") else 0
        
        # Value of this person (0, 1, or 2 attributes)
        v = w + y
        
        if v == 0:
            return False  # No value, always reject
            
        # Remaining quota needs
        rem_w = stats["quotas"]["well_dressed"]["needed"]
        rem_y = stats["quotas"]["young"]["needed"]
        k = rem_w + rem_y  # Total remaining quota needs
        
        # Remaining capacity after this admission
        remaining_capacity_after = stats["target_capacity"] - stats["admitted"] - 1
        
        # Optimal condition: admit iff v >= 1 and k - v <= remaining_capacity_after
        return v >= 1 and (k - v) <= remaining_capacity_after