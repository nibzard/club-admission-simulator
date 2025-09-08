"""
AdaptiveThreshold Strategy - High performing core strategy
Dynamically adjusts admission thresholds based on game progress with tunable parameters
"""

from strategies.base import AdmissionStrategy, StrategyMetadata
from strategies.meta.parameter_optimization import ParameterDefinition, ParameterType
from typing import Dict, Any, List


class AdaptiveThreshold(AdmissionStrategy):
    """Hybrid approach that switches from lenient to strict based on game progress with tunable parameters"""
    
    def __init__(self):
        # Initialize tunable parameters with default values
        self.early_game_threshold = 0.3  # When to switch from early to mid game
        self.mid_game_threshold = 0.7   # When to switch from mid to late game
        self.mid_game_capacity_factor = 0.4  # Factor for mid-game capacity checks
        
        # Call parent init (which will load optimized parameters if available)
        super().__init__()
    
    def _get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="AdaptiveThreshold",
            version="1.0.0",
            author="Core Team", 
            description="Dynamically adjusts admission thresholds based on game progress",
            category="core",
            min_performance_rank=15,
            tags=["adaptive", "threshold", "hybrid", "optimizable"]
        )
    
    def get_tunable_parameters(self) -> List[ParameterDefinition]:
        """Define tunable parameters for optimization."""
        return [
            ParameterDefinition(
                name="early_game_threshold",
                param_type=ParameterType.FLOAT,
                default_value=0.3,
                min_value=0.1,
                max_value=0.5,
                description="Progress threshold for switching from early to mid game"
            ),
            ParameterDefinition(
                name="mid_game_threshold",
                param_type=ParameterType.FLOAT,
                default_value=0.7,
                min_value=0.5,
                max_value=0.9,
                description="Progress threshold for switching from mid to late game"
            ),
            ParameterDefinition(
                name="mid_game_capacity_factor",
                param_type=ParameterType.FLOAT,
                default_value=0.4,
                min_value=0.2,
                max_value=0.8,
                description="Factor for determining urgency in mid-game capacity checks"
            )
        ]
    
    def make_decision(self, attributes: Dict[str, Any], stats: Dict[str, Any]) -> bool:
        w = 1 if attributes.get("well_dressed") else 0
        y = 1 if attributes.get("young") else 0
        
        if (w + y) == 0:
            return False
            
        rem_w = stats["quotas"]["well_dressed"]["needed"]
        rem_y = stats["quotas"]["young"]["needed"]
        remaining_capacity = stats["target_capacity"] - stats["admitted"]
        
        # CRITICAL: After quotas are met, fill venue to full capacity
        if rem_w == 0 and rem_y == 0:
            return True
        
        # Calculate progress through game
        progress = stats["admitted"] / stats["target_capacity"]
        
        # Early game: be more lenient (admit anyone with desired attributes)
        if progress < self.early_game_threshold:
            return (w + y) > 0
            
        # Mid game: moderate selectivity
        elif progress < self.mid_game_threshold:
            # Prefer people with both attributes, but admit singles if quotas are at risk
            if (w + y) == 2:
                return True
            elif (w + y) == 1:
                # Check if we need this specific attribute urgently
                if w and rem_w > remaining_capacity * self.mid_game_capacity_factor:
                    return True
                if y and rem_y > remaining_capacity * self.mid_game_capacity_factor:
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
