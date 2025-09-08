"""
Strategy Template - Use this as a starting point for new strategies

To create a new strategy:
1. Copy this file to strategies/experimental/your_strategy_name.py
2. Rename the class and update metadata
3. Implement make_decision method
4. The system will auto-discover your strategy on next run
"""

from strategies.base import AdmissionStrategy, StrategyMetadata


class YourStrategyName(AdmissionStrategy):
    """Brief description of your strategy's approach"""
    
    def _get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="YourStrategyName",  # Must match class name
            version="1.0.0",
            author="Your Name",
            description="Detailed description of strategy approach and goals",
            category="experimental",  # Start as experimental
            min_performance_rank=10,  # Will be retired if not in top N
            tags=["tag1", "tag2", "approach-type"]
        )
    
    def initialize_game(self, game_config=None):
        """Optional: Called at start of each game for setup"""
        super().initialize_game(game_config)
        # Add any per-game initialization here
        self.game_specific_state = {}
    
    def make_decision(self, attributes: dict, stats: dict) -> bool:
        """
        Core decision logic - REQUIRED
        
        Args:
            attributes: {'young': bool, 'well_dressed': bool}
            stats: {
                'admitted': int,
                'target_capacity': int, 
                'quotas': {
                    'young': {'needed': int},
                    'well_dressed': {'needed': int}
                }
            }
            
        Returns:
            True to admit, False to reject
        """
        w = 1 if attributes.get("well_dressed") else 0
        y = 1 if attributes.get("young") else 0
        
        rem_w = stats["quotas"]["well_dressed"]["needed"]
        rem_y = stats["quotas"]["young"]["needed"] 
        remaining_capacity = stats["target_capacity"] - stats["admitted"]
        
        if remaining_capacity <= 0:
            return False
            
        # CRITICAL: After quotas are met, fill venue to full capacity (1000)
        if rem_w == 0 and rem_y == 0:
            # Admit everyone to reach target capacity
            return True
            
        # YOUR STRATEGY LOGIC GOES HERE - for when quotas not yet met
        # Example basic structure:
        
        if (w + y) == 0:
            return False  # Never admit people with no desired attributes when quotas unmet
            
        # Always admit dual-attribute candidates (common pattern)
        if (w + y) == 2:
            return True
            
        # Your decision logic for single-attribute candidates
        # Consider factors like:
        # - Game progress: stats["admitted"] / stats["target_capacity"]
        # - Quota urgency: rem_w, rem_y vs remaining_capacity
        # - Statistical expectations of future candidates
        # - Risk vs reward trade-offs
        
        # Simple example - replace with your logic:
        return (w + y) >= 1
        
    def finalize_game(self, final_stats: dict):
        """Optional: Called at end of each game with results"""
        super().finalize_game(final_stats)
        # Add any post-game analysis or learning here


# Additional strategy classes can be added to the same file
class AlternativeStrategy(AdmissionStrategy):
    """Another strategy variant"""
    
    def _get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="AlternativeStrategy",
            version="1.0.0", 
            author="Your Name",
            description="Alternative approach",
            category="experimental",
            min_performance_rank=8,
            tags=["alternative", "variant"]
        )
    
    def make_decision(self, attributes: dict, stats: dict) -> bool:
        # Different strategy logic
        return False  # Placeholder