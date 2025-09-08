"""
Base Strategy Module
Provides the abstract base class for all admission strategies
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, Tuple, List
from datetime import datetime
from dataclasses import dataclass, field


@dataclass
class StrategyMetadata:
    """Metadata for strategy tracking and management"""
    name: str
    version: str = "1.0.0"
    author: str = "Unknown"
    description: str = ""
    created_at: datetime = field(default_factory=datetime.now)
    category: str = "experimental"  # core, experimental, retired
    min_performance_rank: int = 10  # Auto-retire if not in top N
    enabled: bool = True
    tags: list = field(default_factory=list)
    
    
@dataclass
class StrategyPerformance:
    """Track strategy performance metrics"""
    total_games: int = 0
    successful_games: int = 0
    avg_rejections: float = 0.0
    best_rejections: float = float('inf')
    worst_rejections: int = 0
    avg_efficiency: float = 0.0
    last_run: Optional[datetime] = None
    leaderboard_rank: Optional[int] = None
    

class AdmissionStrategy(ABC):
    """Abstract base class for admission strategies"""
    
    def __init__(self):
        self.metadata = self._get_metadata()
        self.performance = StrategyPerformance()
        self.current_game_stats = {}
        self._optimized_params_loaded = False
        
        # Load optimized parameters if available
        self._load_optimized_parameters()
        
    @abstractmethod
    def _get_metadata(self) -> StrategyMetadata:
        """Return strategy metadata"""
        pass
        
    @abstractmethod
    def make_decision(self, attributes: Dict[str, Any], stats: Dict[str, Any]) -> bool:
        """
        Make admission decision based on candidate attributes and game stats
        
        Args:
            attributes: Candidate's attributes (young, well_dressed)
            stats: Current game statistics
            
        Returns:
            True to admit, False to reject
        """
        pass
    
    def get_tunable_parameters(self) -> List['ParameterDefinition']:
        """
        Return list of tunable parameters for optimization.
        Override in child classes to enable parameter optimization.
        """
        return []
    
    def _load_optimized_parameters(self):
        """Load optimized parameters if available."""
        if self._optimized_params_loaded:
            return
            
        try:
            # Lazy import to avoid circular dependency
            from strategies.meta.parameter_optimization import ParameterStorage
            
            storage = ParameterStorage()
            optimized_params = storage.load_best_parameters(self.__class__.__name__)
            
            if optimized_params:
                # Apply optimized parameters
                for param_name, param_value in optimized_params.items():
                    if hasattr(self, param_name):
                        setattr(self, param_name, param_value)
                        print(f"Loaded optimized parameter {param_name}={param_value} for {self.__class__.__name__}")
                
                self._optimized_params_loaded = True
                
        except Exception as e:
            # Fail silently if optimization framework not available
            pass
    
    def supports_parameter_optimization(self) -> bool:
        """Check if this strategy supports parameter optimization."""
        return len(self.get_tunable_parameters()) > 0
        
    def initialize_game(self, game_config: Optional[Dict] = None):
        """Called at the start of each game"""
        self.current_game_stats = {}
        
    def finalize_game(self, final_stats: Dict[str, Any]):
        """Called at the end of each game with final statistics"""
        if final_stats.get('completed'):
            self.performance.total_games += 1
            if final_stats.get('quotas_met'):
                self.performance.successful_games += 1
                
            rejections = final_stats.get('rejected', 0)
            if rejections < self.performance.best_rejections:
                self.performance.best_rejections = rejections
            if rejections > self.performance.worst_rejections:
                self.performance.worst_rejections = rejections
                
            # Update rolling averages
            n = self.performance.total_games
            self.performance.avg_rejections = (
                (self.performance.avg_rejections * (n - 1) + rejections) / n
            )
            
            efficiency = final_stats.get('efficiency', 0)
            self.performance.avg_efficiency = (
                (self.performance.avg_efficiency * (n - 1) + efficiency) / n
            )
            
        self.performance.last_run = datetime.now()
        
    def should_retire(self, leaderboard_rank: Optional[int] = None) -> bool:
        """Check if strategy should be retired based on performance"""
        if leaderboard_rank:
            self.performance.leaderboard_rank = leaderboard_rank
            
        # Don't retire core strategies
        if self.metadata.category == "core":
            return False
            
        # Check if we have enough data
        if self.performance.total_games < 10:
            return False
            
        # Retire if consistently poor performance
        if self.performance.leaderboard_rank:
            return self.performance.leaderboard_rank > self.metadata.min_performance_rank
            
        return False
        
    def get_score(self) -> float:
        """Get overall performance score for ranking"""
        if self.performance.total_games == 0:
            return float('inf')
            
        # Primary metric: average rejections (lower is better)
        # Secondary: success rate
        success_rate = self.performance.successful_games / self.performance.total_games
        
        # Penalize strategies that don't meet quotas
        penalty = 1.0 if success_rate > 0.9 else 2.0
        
        return self.performance.avg_rejections * penalty
        
    def __str__(self):
        return self.metadata.name
        
    def __repr__(self):
        return f"<Strategy: {self.metadata.name} v{self.metadata.version}>"