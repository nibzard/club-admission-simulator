"""
RBCRImproved Strategy - Experimental high-performance strategy
Improved RBCR - optimized rejection cost calculation with tunable parameters
"""

from strategies.base import AdmissionStrategy, StrategyMetadata
from strategies.meta.parameter_optimization import ParameterDefinition, ParameterType
from typing import List


class RBCRImproved(AdmissionStrategy):
    """Improved RBCR - optimized rejection cost calculation with tunable parameters."""
    
    def __init__(self):
        # Initialize tunable parameters with default values
        self.progress_multiplier = 1.5  # How much to increase rejection cost as game progresses
        self.shortage_penalty_mult = 8.0  # Multiplier for shortage penalty
        self.admission_threshold_base = 2.0  # Base admission threshold
        self.admission_threshold_decay = 1.2  # How much threshold decays with progress
        self.attr_probability = 0.323  # Expected probability of each attribute
        
        # Call parent init (which will load optimized parameters if available)
        super().__init__()
    
    def _get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="RBCRImproved",
            version="1.0.0",
            author="AI Research",
            description="Improved RBCR - optimized rejection cost calculation achieving ~1077 avg rejections",
            category="experimental",
            min_performance_rank=5,  # High-performing strategy
            tags=["rbcr", "rejection-minimization", "advanced", "top-performer", "optimizable"]
        )
    
    def get_tunable_parameters(self) -> List[ParameterDefinition]:
        """Define tunable parameters for optimization."""
        return [
            ParameterDefinition(
                name="progress_multiplier",
                param_type=ParameterType.FLOAT,
                default_value=1.5,
                min_value=1.0,
                max_value=3.0,
                description="Multiplier for how rejection cost increases with game progress"
            ),
            ParameterDefinition(
                name="shortage_penalty_mult",
                param_type=ParameterType.FLOAT,
                default_value=8.0,
                min_value=2.0,
                max_value=20.0,
                description="Multiplier for penalty when short on required attributes"
            ),
            ParameterDefinition(
                name="admission_threshold_base",
                param_type=ParameterType.FLOAT,
                default_value=2.0,
                min_value=0.5,
                max_value=5.0,
                description="Base admission threshold value"
            ),
            ParameterDefinition(
                name="admission_threshold_decay",
                param_type=ParameterType.FLOAT,
                default_value=1.2,
                min_value=0.5,
                max_value=2.5,
                description="How much admission threshold decays with progress"
            ),
            ParameterDefinition(
                name="attr_probability",
                param_type=ParameterType.FLOAT,
                default_value=0.323,
                min_value=0.2,
                max_value=0.5,
                description="Expected probability of each attribute appearing"
            )
        ]
    
    def make_decision(self, attributes: dict, stats: dict) -> bool:
        w = 1 if attributes.get("well_dressed") else 0
        y = 1 if attributes.get("young") else 0
        
        rem_w = stats["quotas"]["well_dressed"]["needed"]
        rem_y = stats["quotas"]["young"]["needed"]
        remaining_capacity = stats["target_capacity"] - stats["admitted"]
        
        if remaining_capacity <= 0:
            return False
            
        # After quotas are met, fill venue to capacity
        if rem_w == 0 and rem_y == 0:
            # Admit everyone to reach 1000
            return True
            
        # Original logic when quotas not yet met
        if (w + y) == 0:
            return False
            
        # Always admit dual-attribute
        if (w + y) == 2:
            return True
            
        # Simplified RBCR: Focus on core rejection minimization
        admitted = stats["admitted"]
        progress = admitted / stats["target_capacity"]
        
        # Dynamic rejection cost that increases as we progress
        base_rejection_cost = w + y
        progress_mult = 1.0 + (progress * self.progress_multiplier)
        rejection_cost = base_rejection_cost * progress_mult
        
        # Expected future supply of this attribute type
        future_supply = self.attr_probability * remaining_capacity
        
        # Shortage penalty if we don't have enough future supply
        shortage_w = max(0, rem_w - future_supply) if w else 0
        shortage_y = max(0, rem_y - future_supply) if y else 0
        shortage_penalty = (shortage_w + shortage_y) * self.shortage_penalty_mult
        
        # Admission threshold decreases as we get closer to end
        admission_threshold = self.admission_threshold_base - (progress * self.admission_threshold_decay)
        
        total_cost = rejection_cost + shortage_penalty
        
        return total_cost > admission_threshold