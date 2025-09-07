"""
AdaptiveThreshold Strategy - High performing core strategy
Dynamically adjusts admission thresholds based on game progress
"""

from strategies.base import AdmissionStrategy, StrategyMetadata
from typing import Dict, Any


class AdaptiveThreshold(AdmissionStrategy):
    """Hybrid approach that switches from lenient to strict based on game progress"""
    
    def _get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="AdaptiveThreshold",
            version="1.0.0",
            author="Core Team", 
            description="Dynamically adjusts admission thresholds based on game progress",
            category="core",
            min_performance_rank=15,
            tags=["adaptive", "threshold", "hybrid"]
        )
    
    def make_decision(self, attributes: Dict[str, Any], stats: Dict[str, Any]) -> bool:
        w = 1 if attributes.get("well_dressed") else 0
        y = 1 if attributes.get("young") else 0
        
        if (w + y) == 0:
            return False
            
        rem_w = stats["quotas"]["well_dressed"]["needed"]
        rem_y = stats["quotas"]["young"]["needed"]
        remaining_capacity = stats["target_capacity"] - stats["admitted"]
        
        # Calculate progress through game
        progress = stats["admitted"] / stats["target_capacity"]
        
        # Early game: be more lenient (admit anyone with desired attributes)
        if progress < 0.3:
            return (w + y) > 0
            
        # Mid game: moderate selectivity
        elif progress < 0.7:
            # Prefer people with both attributes, but admit singles if quotas are at risk
            if (w + y) == 2:
                return True
            elif (w + y) == 1:
                # Check if we need this specific attribute urgently
                if w and rem_w > remaining_capacity * 0.4:
                    return True
                if y and rem_y > remaining_capacity * 0.4:
                    return True
                return False
            return False  # Explicit fallback for mid game
        
        # Late game: very selective
        else:
            # Only admit if we specifically need their attributes
            needed_attributes = 0
            if w and rem_w > 0:
                needed_attributes += 1
            if y and rem_y > 0:
                needed_attributes += 1
                
            # Must have at least one needed attribute and ensure quotas remain feasible
            if needed_attributes == 0:
                return False
                
            return max(rem_w - w, rem_y - y) <= (remaining_capacity - 1)
        
        return False  # Final fallback to ensure all paths return bool
