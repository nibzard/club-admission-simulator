"""
ForwardLookingGreedy Strategy - Original proven core strategy
Admits if quotas can still be met after admission
"""

from strategies.base import AdmissionStrategy, StrategyMetadata


class ForwardLookingGreedy(AdmissionStrategy):
    """The original strategy. Admits if quotas can still be met after admission."""
    
    def _get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="ForwardLookingGreedy",
            version="1.0.0", 
            author="Core Team",
            description="Original strategy - admits if quotas can still be met after admission",
            category="core",
            min_performance_rank=20,
            tags=["original", "greedy", "quota-safe"]
        )
    
    def make_decision(self, attributes: dict, stats: dict) -> bool:
        w = 1 if attributes.get("well_dressed") else 0
        y = 1 if attributes.get("young") else 0
        
        if (w + y) == 0:
            return False

        rem_w = stats["quotas"]["well_dressed"]["needed"]
        rem_y = stats["quotas"]["young"]["needed"]
        
        # CRITICAL: After quotas are met, fill venue to full capacity
        if rem_w == 0 and rem_y == 0:
            return True
        
        # Check if admitting this person makes it impossible to fill the largest remaining quota
        return max(rem_w - w, rem_y - y) <= (stats["target_capacity"] - (stats["admitted"] + 1))