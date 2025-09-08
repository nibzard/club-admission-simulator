"""
QuotaFocusedTracker Strategy - Aggressive quota fulfillment
Priority: Meet quotas first, then reach 1000 admitted, minimize rejections
"""

from strategies.base import AdmissionStrategy, StrategyMetadata


class QuotaFocusedTracker(AdmissionStrategy):
    """Strategy focused on winning by meeting quotas and reaching 1000 admitted."""

    def _get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="QuotaFocusedTracker",
            version="1.0.0",
            author="Claude",
            description="Aggressive quota-first strategy to ensure game completion",
            category="experimental",
            min_performance_rank=1,
            tags=["quota-focused", "aggressive", "winning"]
        )

    def make_decision(self, attributes: dict, stats: dict) -> bool:
        """Make admission decision with quota-first priority."""
        young = attributes.get("young", False)
        well_dressed = attributes.get("well_dressed", False)
        
        # Extract game state
        try:
            young_needed = stats["quotas"]["young"]["needed"]
            wd_needed = stats["quotas"]["well_dressed"]["needed"]
            admitted = stats["admitted"]
            capacity_remaining = stats["target_capacity"] - admitted
        except KeyError:
            # Fallback if stats format is different
            return young or well_dressed
        
        # If no capacity left, reject
        if capacity_remaining <= 0:
            return False
            
        # PRIORITY 1: Always admit if we have both attributes
        if young and well_dressed:
            return True
            
        # PRIORITY 2: Aggressively admit singles if quota is still needed
        if young and young_needed > 0:
            return True
        if well_dressed and wd_needed > 0:
            return True
            
        # PRIORITY 3: Once quotas are met, admit everyone to reach 1000
        if young_needed == 0 and wd_needed == 0:
            return True  # Fill to capacity
            
        # PRIORITY 4: If quotas are in danger, be more liberal
        progress = admitted / stats["target_capacity"]
        if progress > 0.6:  # Late in game
            young_ratio = young_needed / capacity_remaining if capacity_remaining > 0 else 0
            wd_ratio = wd_needed / capacity_remaining if capacity_remaining > 0 else 0
            
            # If quota ratio is high, admit anyone with that attribute
            if young_ratio > 0.4 and young:
                return True
            if wd_ratio > 0.4 and well_dressed:
                return True
                
        # PRIORITY 5: Early/mid game - admit singles but reject fillers
        if progress < 0.6:
            return young or well_dressed
            
        # PRIORITY 6: Very late game desperation - admit some fillers
        if progress > 0.8 and (young_needed > 0 or wd_needed > 0):
            return True  # Desperate - admit anything
            
        # Default: reject fillers in mid-game
        return False