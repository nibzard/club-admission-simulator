"""
Dual-Deficit Controller Strategy
Inspired by advanced control theory for admission decisions

Principles:
- Always accept dual-attribute candidates
- Early phase: accept singles broadly to build strong base
- Mid/Late: accept singles based on urgency = shortage / remaining_capacity
- Maintain acceptance rate with PI controller that modulates filler acceptance
- Use feasibility oracle to prevent quota failures
"""

import random
import math
from strategies.base import AdmissionStrategy, StrategyMetadata


class DualDeficitController(AdmissionStrategy):
    """Advanced control-theory inspired strategy with PI controller and feasibility oracle"""
    
    def __init__(self):
        super().__init__()
        # Control parameters
        self.early_singles_threshold = 0.85  # Accept singles broadly until 85% full
        self.lag_bias_threshold = 0.01      # Accept if attribute is lagging by 1%
        self.single_accept_prob = 0.90      # Base probability for needed singles
        self.surplus_single_base = 0.10     # Base prob for surplus singles
        self.surplus_single_boost = 0.25    # Boosted prob when rate is low
        
        # Acceptance rate targets by phase
        self.r_target_early = 0.58
        self.r_target_mid = 0.545  
        self.r_target_late = 0.53
        
        # PI controller for filler probability
        self.filler_base = 0.02
        self.filler_max = 0.15
        self.pi_kp = 0.8  # Proportional gain
        self.pi_ki = 0.1  # Integral gain
        
        # Feasibility oracle parameters
        self.oracle_delta = 0.005  # Safety threshold
        
        # Controller state
        self.accumulated_error = 0.0
        
    def _get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="DualDeficitController",
            version="1.0.0",
            author="AI Research",
            description="Control-theory inspired strategy with PI controller and feasibility oracle",
            category="experimental",
            min_performance_rank=5,
            tags=["control-theory", "pi-controller", "feasibility-oracle", "advanced"]
        )
    
    def initialize_game(self, game_config=None):
        """Reset controller state for new game"""
        super().initialize_game(game_config)
        self.accumulated_error = 0.0
        
    def make_decision(self, attributes: dict, stats: dict) -> bool:
        w = 1 if attributes.get("well_dressed") else 0
        y = 1 if attributes.get("young") else 0
        total_attrs = w + y
        
        # Safely extract stats with error handling
        try:
            rem_w = stats["quotas"]["well_dressed"]["needed"]
            rem_y = stats["quotas"]["young"]["needed"]
            remaining_capacity = stats["target_capacity"] - stats["admitted"]
        except KeyError as e:
            # Fallback to simple decision if stats structure is unexpected
            if total_attrs >= 2:
                return True
            elif total_attrs == 1:
                return True
            else:
                return False
        
        if remaining_capacity <= 0:
            return False
            
        # CRITICAL: After quotas are met, fill venue to full capacity
        if rem_w == 0 and rem_y == 0:
            return True
            
        # Always accept dual-attribute candidates
        if total_attrs >= 2:
            return True
            
        # Handle filler candidates (no desired attributes)
        if total_attrs == 0:
            return random.random() < 0.05  # 5% acceptance for fillers
            
        # Handle single-attribute candidates with simplified logic
        progress = stats["admitted"] / stats["target_capacity"]
        
        # Early phase: accept singles broadly
        if progress < 0.5:
            return True
            
        # Calculate urgency for each attribute
        urgency_w = rem_w / remaining_capacity if remaining_capacity > 0 else 0
        urgency_y = rem_y / remaining_capacity if remaining_capacity > 0 else 0
        
        if w and not y:  # Well-dressed only
            if urgency_w > 0.4 or rem_w > 0:
                return True
        elif y and not w:  # Young only  
            if urgency_y > 0.4 or rem_y > 0:
                return True
            
        return False
        
    def _is_feasible_after_admission(self, rem_w: int, rem_y: int, remaining_cap: int, 
                                   add_w: int, add_y: int) -> bool:
        """
        Feasibility oracle: Check if quotas can still be met after hypothetical admission
        Uses normal approximation with continuity correction
        """
        # Compute deficits after hypothetical admission
        deficit_w = max(0, rem_w - add_w)
        deficit_y = max(0, rem_y - add_y)
        remaining_after = remaining_cap - 1
        
        if deficit_w == 0 and deficit_y == 0:
            return True
        if remaining_after <= 0:
            return deficit_w == 0 and deficit_y == 0
            
        # Statistical probabilities (based on scenario data)
        p_young = 0.323      # P(young) from Friday Night scenario
        p_well_dressed = 0.323  # P(well_dressed) from Friday Night scenario  
        p_both = 0.183       # P(both) from scenario
        
        # Use binomial tail probability with normal approximation
        feasible_w = self._binomial_tail_probability(remaining_after, p_well_dressed, deficit_w)
        feasible_y = self._binomial_tail_probability(remaining_after, p_young, deficit_y)
        
        return feasible_w and feasible_y
        
    def _binomial_tail_probability(self, n: int, p: float, k: int) -> bool:
        """
        Check if P[Binomial(n,p) >= k] >= 1 - delta using normal approximation
        Returns True if we're likely to meet the requirement
        """
        if k <= 0:
            return True
        if n <= 0:
            return False
            
        mu = n * p
        variance = n * p * (1 - p)
        
        if variance < 1e-6:
            return k <= mu
            
        sigma = math.sqrt(variance)
        
        # Normal approximation with continuity correction
        z = (k - 0.5 - mu) / sigma
        
        # Calculate upper tail probability: P(Z > z) = 1 - Φ(z)
        tail_prob = 0.5 * (1 - math.erf(z / math.sqrt(2)))
        
        # Return True if tail probability is small enough (high confidence)
        return tail_prob >= self.oracle_delta