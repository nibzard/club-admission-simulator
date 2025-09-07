"""
Strategy Manager - High-level management and orchestration of strategies
"""

import logging
import time
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Any
import requests
from pathlib import Path
import json

from strategy_registry import StrategyRegistry
from strategies.base import AdmissionStrategy

logger = logging.getLogger(__name__)


class StrategyManager:
    """High-level manager for strategy execution and lifecycle"""
    
    def __init__(self, api_base_url: str = "http://127.0.0.1:8000"):
        self.api_base_url = api_base_url
        self.registry = StrategyRegistry()
        self.last_discovery = None
        self.last_leaderboard_update = None
        
        # Auto-discover strategies on startup
        self.refresh_strategies()
        
    def refresh_strategies(self, force: bool = False):
        """Refresh strategy discovery and performance data"""
        if not force and self.last_discovery:
            # Don't refresh too frequently
            if datetime.now() - self.last_discovery < timedelta(seconds=30):
                return
                
        logger.info("Refreshing strategy registry...")
        discovered = self.registry.discover_strategies(force_reload=force)
        self.last_discovery = datetime.now()
        
        logger.info(f"Discovered {len(discovered)} strategies")
        
        # Update leaderboard ranks if available
        try:
            self.update_leaderboard_ranks()
        except Exception as e:
            logger.warning(f"Could not update leaderboard ranks: {e}")
            
    def get_active_strategies(self) -> List[AdmissionStrategy]:
        """Get all currently active strategies"""
        self.refresh_strategies()
        return self.registry.get_all_active_strategies()
        
    def run_strategy_games(self, games_per_strategy: int = 1, 
                          strategy_filter: Optional[List[str]] = None) -> Dict[str, Any]:
        """
        Run games for all active strategies
        
        Args:
            games_per_strategy: Number of games to run per strategy
            strategy_filter: Optional list of strategy names to run
            
        Returns:
            Summary of results
        """
        active_strategies = self.get_active_strategies()
        
        if strategy_filter:
            active_strategies = [s for s in active_strategies if s.metadata.name in strategy_filter]
            
        results = {}
        retired_strategies = []
        
        logger.info(f"Running {games_per_strategy} games for {len(active_strategies)} strategies")
        
        for strategy in active_strategies:
            logger.info(f"Testing Strategy: {strategy.metadata.name}")
            
            strategy_results = []
            successful_games = 0
            
            for game_num in range(games_per_strategy):
                try:
                    game_result = self._run_single_game(strategy, game_num + 1)
                    if game_result:
                        strategy_results.append(game_result)
                        if game_result.get('quotas_met', False):
                            successful_games += 1
                            
                except Exception as e:
                    logger.error(f"Game {game_num + 1} failed for {strategy.metadata.name}: {e}")
                    
            if strategy_results:
                # Calculate averages
                avg_rejections = sum(r.get('rejected', 0) for r in strategy_results) / len(strategy_results)
                avg_efficiency = sum(r.get('efficiency', 0) for r in strategy_results) / len(strategy_results)
                
                results[strategy.metadata.name] = {
                    'games_completed': len(strategy_results),
                    'games_successful': successful_games,
                    'avg_rejections': avg_rejections,
                    'avg_efficiency': avg_efficiency,
                    'best_rejections': min(r.get('rejected', float('inf')) for r in strategy_results),
                    'results': strategy_results
                }
                
                # Update strategy performance
                final_stats = {
                    'completed': True,
                    'quotas_met': successful_games > 0,
                    'rejected': avg_rejections,
                    'efficiency': avg_efficiency
                }
                strategy.finalize_game(final_stats)
                
            else:
                logger.warning(f"No games completed for {strategy.metadata.name}")
                results[strategy.metadata.name] = {
                    'games_completed': 0,
                    'error': 'No games completed'
                }
                
        # Save performance data
        self.registry.save_performance()
        
        # Check for retirement after all games
        if self.registry.config["auto_retire"]:
            retired = self.registry.retire_underperforming()
            if retired:
                logger.info(f"Retired strategies: {retired}")
                retired_strategies.extend(retired)
                
        return {
            'total_strategies': len(active_strategies),
            'completed_strategies': len([r for r in results.values() if r['games_completed'] > 0]),
            'retired_strategies': retired_strategies,
            'results': results,
            'summary': self._generate_summary(results)
        }
        
    def _run_single_game(self, strategy: AdmissionStrategy, game_num: int) -> Optional[Dict]:
        """Run a single game for a strategy"""
        try:
            # Create game using existing API
            response = requests.post(f"{self.api_base_url}/game", 
                                   json={"strategy_name": strategy.metadata.name})
            response.raise_for_status()
            game_data = response.json()
            game_id = game_data["game_id"]
            
            strategy.initialize_game()
            
            # Get initial game state
            response = requests.get(f"{self.api_base_url}/game/{game_id}")
            response.raise_for_status()
            game_state = response.json()
            
            stats = {
                "admitted": 0,
                "target_capacity": game_state["target_capacity"],
                "quotas": {
                    attr: {"needed": data["needed"]}
                    for attr, data in game_state["constraints"].items()
                }
            }
            
            # Play the game using existing API pattern
            while stats["admitted"] < stats["target_capacity"]:
                # Get next person
                response = requests.post(f"{self.api_base_url}/game/{game_id}/person")
                response.raise_for_status()
                attributes = response.json().get("attributes", {})
                
                # Make decision
                decision = strategy.make_decision(attributes, stats)
                
                # Submit decision
                response = requests.post(f"{self.api_base_url}/game/{game_id}/decision",
                                       json={"admit": decision, "attributes": attributes})
                response.raise_for_status()
                
                # Update local stats
                if decision:
                    stats["admitted"] += 1
                    if attributes.get("well_dressed"):
                        stats["quotas"]["well_dressed"]["needed"] -= 1
                    if attributes.get("young"):
                        stats["quotas"]["young"]["needed"] -= 1
            
            # Get final results from leaderboard
            response = requests.get(f"{self.api_base_url}/leaderboard")
            response.raise_for_status()
            leaderboard = response.json()
            
            # Find our game result
            for result in leaderboard:
                if result["game_id"] == game_id:
                    return {
                        'game_id': game_id,
                        'young': result['young'],
                        'well_dressed': result['well_dressed'], 
                        'admitted': result['admitted'],
                        'rejected': result['rejected'],
                        'efficiency': result['efficiency'],
                        'quotas_met': (result['young'] >= 600 and result['well_dressed'] >= 600)
                    }
            
            return None
            
        except requests.exceptions.RequestException as e:
            logger.error(f"API error during game: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error during game: {e}")
            return None
            
    def _generate_summary(self, results: Dict) -> Dict:
        """Generate summary statistics from results"""
        successful_results = {name: data for name, data in results.items() 
                            if data['games_completed'] > 0}
        
        if not successful_results:
            return {"error": "No successful games"}
            
        # Find best performer (lowest average rejections)
        best_strategy = min(successful_results.items(), 
                          key=lambda x: x[1]['avg_rejections'])
        
        # Calculate overall stats
        total_games = sum(data['games_completed'] for data in successful_results.values())
        avg_rejections_overall = sum(data['avg_rejections'] * data['games_completed'] 
                                   for data in successful_results.values()) / total_games
        
        return {
            'best_strategy': {
                'name': best_strategy[0],
                'avg_rejections': best_strategy[1]['avg_rejections'],
                'success_rate': best_strategy[1]['games_successful'] / best_strategy[1]['games_completed']
            },
            'total_games_played': total_games,
            'overall_avg_rejections': avg_rejections_overall,
            'strategies_tested': len(successful_results)
        }
        
    def update_leaderboard_ranks(self):
        """Update strategy ranks from API leaderboard"""
        try:
            response = requests.get(f"{self.api_base_url}/leaderboard/rejections")
            response.raise_for_status()
            leaderboard = response.json()
            
            self.registry.update_leaderboard_ranks(leaderboard)
            self.last_leaderboard_update = datetime.now()
            
        except requests.exceptions.RequestException as e:
            logger.warning(f"Could not fetch leaderboard: {e}")
            
    def add_new_strategy_file(self, strategy_code: str, filename: str, 
                             category: str = "experimental") -> bool:
        """
        Add a new strategy from code string
        
        Args:
            strategy_code: Python code containing strategy class
            filename: Name for the strategy file
            category: Category to place strategy in
            
        Returns:
            True if successful
        """
        category_dir = Path("strategies") / category
        category_dir.mkdir(parents=True, exist_ok=True)
        
        strategy_file = category_dir / f"{filename}.py"
        
        try:
            with open(strategy_file, 'w') as f:
                f.write(strategy_code)
                
            logger.info(f"Added new strategy file: {strategy_file}")
            
            # Force refresh to pick up new strategy
            self.refresh_strategies(force=True)
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to add strategy file: {e}")
            return False
            
    def promote_strategy(self, strategy_name: str) -> bool:
        """Promote a high-performing strategy to core"""
        return self.registry.promote_strategy(strategy_name, "core")
        
    def get_status(self) -> Dict:
        """Get current status of strategy management"""
        summary = self.registry.get_summary()
        
        status = {
            'last_discovery': self.last_discovery.isoformat() if self.last_discovery else None,
            'last_leaderboard_update': self.last_leaderboard_update.isoformat() if self.last_leaderboard_update else None,
            'registry_summary': summary,
            'config': self.registry.config,
            'api_status': self._check_api_status()
        }
        
        return status
        
    def _check_api_status(self) -> str:
        """Check if API is accessible"""
        try:
            response = requests.get(f"{self.api_base_url}/leaderboard", timeout=5)
            return "online" if response.status_code == 200 else "error"
        except:
            return "offline"