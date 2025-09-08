"""
TargetEfficiency58 Strategy - Performance optimization with 58% minimum efficiency floor
Optimizes for minimal rejections while ensuring efficiency stays above 58%
"""

import random
from strategies.base import AdmissionStrategy, StrategyMetadata


class TargetEfficiency58(AdmissionStrategy):
    """Strategy that optimizes performance while maintaining minimum 58% efficiency."""

    def _get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="TargetEfficiency58",
            version="2.0.0",
            author="AI Research", 
            description="Performance optimization with 58% minimum efficiency constraint - aims for minimal rejections",
            category="experimental",
            min_performance_rank=5,
            tags=["efficiency-floor", "performance-optimized", "constraint-based"]
        )

    def __init__(self):
        super().__init__()
        self.min_efficiency = 58.0  # Minimum efficiency floor (not target!)
        self.safety_margin = 2.0   # Stay 2% above minimum for safety
        self.min_decisions = 20    # Need enough data before efficiency checks

    def initialize_game(self, game_config=None):
        super().initialize_game(game_config)
        self.admitted_count = 0
        self.total_decisions = 0

    def _calculate_current_efficiency(self) -> float:
        """Calculate current efficiency as percentage."""
        if self.total_decisions == 0:
            return 100.0  # Start optimistic
        return (self.admitted_count / self.total_decisions) * 100

    def _efficiency_allows_admission(self) -> bool:
        """Check if we can admit without dropping below minimum efficiency."""
        if self.total_decisions < self.min_decisions:
            return True  # Early game - be optimistic
        
        # Calculate what efficiency would be if we admit this person
        future_admitted = self.admitted_count + 1
        future_total = self.total_decisions + 1
        future_efficiency = (future_admitted / future_total) * 100
        
        # Allow admission if it keeps us above the safety threshold
        return future_efficiency >= (self.min_efficiency + self.safety_margin)

    def make_decision(self, attributes: dict, stats: dict) -> bool:
        """Make admission decision optimizing performance while maintaining 58%+ efficiency."""
        w = 1 if attributes.get("well_dressed") else 0
        y = 1 if attributes.get("young") else 0
        total_attrs = w + y

        # PERFORMANCE-FIRST LOGIC: Optimize for minimal rejections
        try:
            rem_w = stats["quotas"]["well_dressed"]["needed"]
            rem_y = stats["quotas"]["young"]["needed"]
            admitted = stats["admitted"]
            target_capacity = stats["target_capacity"]
            remaining_capacity = target_capacity - admitted
            progress = admitted / target_capacity if target_capacity > 0 else 0

            # 1. Always admit dual-attribute people (best performance)
            if total_attrs == 2:
                if self._efficiency_allows_admission():
                    admit = True
                else:
                    # Even if efficiency constraint blocks, still admit if desperately needed
                    admit = (rem_w > 0 and rem_y > 0)
            
            # 2. Smart single-attribute admission
            elif total_attrs == 1:
                # Check quota urgency
                urgent_need = False
                if w and rem_w > remaining_capacity * 0.5:  # Well-dressed needed
                    urgent_need = True
                if y and rem_y > remaining_capacity * 0.5:  # Young needed
                    urgent_need = True
                
                if urgent_need:
                    # Urgent need - admit if efficiency allows
                    admit = self._efficiency_allows_admission()
                else:
                    # Not urgent - be more selective based on game progress
                    if progress < 0.4:  # Early game - be generous
                        admit = self._efficiency_allows_admission()
                    else:  # Late game - be selective
                        admit = self._efficiency_allows_admission() and (rem_w > 0 or rem_y > 0)
            
            # 3. Zero-attribute people - almost never admit unless desperate
            else:
                # Only admit if we have tons of room and efficiency is very high
                current_eff = self._calculate_current_efficiency()
                admit = (current_eff > 70.0 and remaining_capacity > 200 and 
                        self._efficiency_allows_admission())

        except (KeyError, ZeroDivisionError):
            # Fallback: Conservative approach
            admit = total_attrs > 0 and self._efficiency_allows_admission()

        # Update counters
        if admit:
            self.admitted_count += 1
        self.total_decisions += 1

        return admit

    def finalize_game(self, final_stats: dict):
        super().finalize_game(final_stats)
        
        # Log final efficiency achieved
        final_efficiency = self._calculate_current_efficiency()
        if hasattr(self.performance, 'target_efficiency'):
            self.performance.target_efficiency = final_efficiency
        
        # Update average efficiency for performance tracking
        if hasattr(self.performance, 'avg_efficiency'):
            self.performance.avg_efficiency = final_efficiency