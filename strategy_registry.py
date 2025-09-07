"""
Strategy Registry - Dynamic discovery and management of strategies
"""

import os
import sys
import importlib
import importlib.util
from pathlib import Path
from typing import Dict, List, Optional, Type
import logging
from datetime import datetime
import json

from strategies.base import AdmissionStrategy, StrategyMetadata

logger = logging.getLogger(__name__)


class StrategyRegistry:
    """Registry for dynamically discovering and managing strategies"""
    
    def __init__(self, strategies_dir: str = "strategies"):
        self.strategies_dir = Path(strategies_dir)
        self.strategies: Dict[str, Type[AdmissionStrategy]] = {}
        self.instances: Dict[str, AdmissionStrategy] = {}
        self.performance_file = "strategy_performance.json"
        self.config_file = "strategy_config.json"
        self.load_config()
        
    def load_config(self):
        """Load strategy configuration"""
        self.config = {
            "auto_retire": True,
            "min_games_before_retirement": 10,
            "retirement_threshold_rank": 10,
            "categories": ["core", "experimental", "retired"],
            "scan_interval_seconds": 60,
            "enabled_categories": ["core", "experimental"]
        }
        
        if Path(self.config_file).exists():
            with open(self.config_file, 'r') as f:
                saved_config = json.load(f)
                self.config.update(saved_config)
                
    def save_config(self):
        """Save strategy configuration"""
        with open(self.config_file, 'w') as f:
            json.dump(self.config, f, indent=2)
            
    def discover_strategies(self, force_reload: bool = False) -> Dict[str, Type[AdmissionStrategy]]:
        """
        Discover all strategy modules in the strategies directory
        
        Args:
            force_reload: Force reload of all modules
            
        Returns:
            Dictionary of strategy name to class
        """
        discovered = {}
        
        # Scan each category directory
        for category in self.config["enabled_categories"]:
            category_dir = self.strategies_dir / category
            if not category_dir.exists():
                category_dir.mkdir(parents=True, exist_ok=True)
                continue
                
            # Find all Python files
            for py_file in category_dir.glob("*.py"):
                if py_file.name.startswith('_') or py_file.name == '__init__.py':
                    continue
                    
                try:
                    # Dynamically import the module
                    module_name = f"strategies.{category}.{py_file.stem}"
                    
                    if force_reload and module_name in sys.modules:
                        # Reload if already imported
                        module = importlib.reload(sys.modules[module_name])
                    else:
                        spec = importlib.util.spec_from_file_location(module_name, py_file)
                        if spec is None:
                            logger.warning(f"No spec found for {py_file}")
                            continue
                        module = importlib.util.module_from_spec(spec)
                        sys.modules[module_name] = module
                        if spec.loader is None:
                            logger.warning(f"No loader for {py_file}")
                            continue
                        spec.loader.exec_module(module)
                    
                    # Find all AdmissionStrategy subclasses
                    for attr_name in dir(module):
                        attr = getattr(module, attr_name)
                        if (isinstance(attr, type) and 
                            issubclass(attr, AdmissionStrategy) and 
                            attr != AdmissionStrategy):
                            
                            # Create instance to get metadata
                            instance = attr()
                            strategy_name = instance.metadata.name
                            
                            if instance.metadata.enabled:
                                discovered[strategy_name] = attr
                                logger.info(f"Discovered strategy: {strategy_name} in {category}")
                            else:
                                logger.info(f"Skipping disabled strategy: {strategy_name}")
                                
                except Exception as e:
                    logger.error(f"Failed to load strategy from {py_file}: {e}")
                    
        self.strategies = discovered
        return discovered
        
    def get_strategy_instance(self, name: str) -> Optional[AdmissionStrategy]:
        """Get or create a strategy instance by name"""
        if name not in self.strategies:
            logger.warning(f"Strategy {name} not found in registry")
            return None
            
        if name not in self.instances:
            self.instances[name] = self.strategies[name]()
            self.load_performance(self.instances[name])
            
        return self.instances[name]
        
    def get_all_active_strategies(self) -> List[AdmissionStrategy]:
        """Get all active strategy instances"""
        active = []
        for name in self.strategies:
            instance = self.get_strategy_instance(name)
            if instance and not instance.should_retire():
                active.append(instance)
        return active
        
    def load_performance(self, strategy: AdmissionStrategy):
        """Load saved performance data for a strategy"""
        if not Path(self.performance_file).exists():
            return
            
        try:
            with open(self.performance_file, 'r') as f:
                all_performance = json.load(f)
                
            if strategy.metadata.name in all_performance:
                perf_data = all_performance[strategy.metadata.name]
                strategy.performance.total_games = perf_data.get('total_games', 0)
                strategy.performance.successful_games = perf_data.get('successful_games', 0)
                strategy.performance.avg_rejections = perf_data.get('avg_rejections', 0)
                strategy.performance.best_rejections = perf_data.get('best_rejections', float('inf'))
                strategy.performance.worst_rejections = perf_data.get('worst_rejections', 0)
                strategy.performance.avg_efficiency = perf_data.get('avg_efficiency', 0)
                strategy.performance.leaderboard_rank = perf_data.get('leaderboard_rank')
                
                if perf_data.get('last_run'):
                    strategy.performance.last_run = datetime.fromisoformat(perf_data['last_run'])
                    
        except Exception as e:
            logger.error(f"Failed to load performance data: {e}")
            
    def save_performance(self):
        """Save performance data for all strategies"""
        all_performance = {}
        
        for name, instance in self.instances.items():
            all_performance[name] = {
                'total_games': instance.performance.total_games,
                'successful_games': instance.performance.successful_games,
                'avg_rejections': instance.performance.avg_rejections,
                'best_rejections': instance.performance.best_rejections if instance.performance.best_rejections != float('inf') else None,
                'worst_rejections': instance.performance.worst_rejections,
                'avg_efficiency': instance.performance.avg_efficiency,
                'leaderboard_rank': instance.performance.leaderboard_rank,
                'last_run': instance.performance.last_run.isoformat() if instance.performance.last_run else None
            }
            
        with open(self.performance_file, 'w') as f:
            json.dump(all_performance, f, indent=2)
            
    def update_leaderboard_ranks(self, leaderboard: List[Dict]):
        """Update strategy ranks based on leaderboard"""
        for rank, entry in enumerate(leaderboard, 1):
            strategy_name = entry.get('strategy')
            if strategy_name in self.instances:
                self.instances[strategy_name].performance.leaderboard_rank = rank
                
    def retire_underperforming(self) -> List[str]:
        """Move underperforming strategies to retired category"""
        if not self.config["auto_retire"]:
            return []
            
        retired = []
        for name, instance in self.instances.items():
            if instance.should_retire():
                # Move the strategy file to retired directory
                source_file = self._find_strategy_file(name)
                if source_file:
                    retired_dir = self.strategies_dir / "retired"
                    retired_dir.mkdir(exist_ok=True)
                    
                    dest_file = retired_dir / source_file.name
                    try:
                        source_file.rename(dest_file)
                        retired.append(name)
                        logger.info(f"Retired strategy {name} to {dest_file}")
                    except Exception as e:
                        logger.error(f"Failed to retire strategy {name}: {e}")
                        
        # Remove retired strategies from registry
        for name in retired:
            if name in self.strategies:
                del self.strategies[name]
            if name in self.instances:
                del self.instances[name]
                
        return retired
        
    def _find_strategy_file(self, strategy_name: str) -> Optional[Path]:
        """Find the file containing a strategy"""
        for category in self.config["categories"]:
            category_dir = self.strategies_dir / category
            for py_file in category_dir.glob("*.py"):
                # Quick check if file might contain the strategy
                with open(py_file, 'r') as f:
                    content = f.read()
                    if strategy_name in content:
                        return py_file
        return None
        
    def promote_strategy(self, strategy_name: str, to_category: str = "core"):
        """Promote a strategy to a different category"""
        source_file = self._find_strategy_file(strategy_name)
        if not source_file:
            logger.error(f"Strategy file for {strategy_name} not found")
            return False
            
        dest_dir = self.strategies_dir / to_category
        dest_dir.mkdir(exist_ok=True)
        dest_file = dest_dir / source_file.name
        
        try:
            source_file.rename(dest_file)
            logger.info(f"Promoted strategy {strategy_name} to {to_category}")
            
            # Update metadata if instance exists
            if strategy_name in self.instances:
                self.instances[strategy_name].metadata.category = to_category
                
            return True
        except Exception as e:
            logger.error(f"Failed to promote strategy {strategy_name}: {e}")
            return False
            
    def get_summary(self) -> Dict:
        """Get summary of all strategies"""
        summary = {
            "total": len(self.strategies),
            "active": len(self.get_all_active_strategies()),
            "by_category": {},
            "top_performers": []
        }
        
        # Count by category
        for category in self.config["categories"]:
            category_dir = self.strategies_dir / category
            if category_dir.exists():
                count = len(list(category_dir.glob("*.py")))
                summary["by_category"][category] = count
                
        # Get top performers
        active_strategies = self.get_all_active_strategies()
        active_strategies.sort(key=lambda s: s.get_score())
        
        for strategy in active_strategies[:5]:
            summary["top_performers"].append({
                "name": strategy.metadata.name,
                "avg_rejections": strategy.performance.avg_rejections,
                "games_played": strategy.performance.total_games,
                "success_rate": strategy.performance.successful_games / max(1, strategy.performance.total_games)
            })
            
        return summary
