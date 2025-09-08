#!/usr/bin/env python3
"""
Universal Strategy Parameter Optimizer
Automatically optimizes tunable parameters for any strategy using the modular optimization framework
"""

import sys
import argparse
import requests
import json
import time
import importlib
import os
from typing import List, Dict, Any, Optional
from rich.console import Console
from rich.progress import track
from rich.table import Table
from rich.panel import Panel

# Import our optimization framework
from strategies.meta.parameter_optimization import (
    OptimizationEngine, 
    ParameterStorage,
    ParameterDefinition,
    OptimizationResult
)


console = Console()


class StrategyOptimizer:
    """Main class for optimizing strategy parameters."""
    
    def __init__(self, server_url: str = "http://127.0.0.1:8000"):
        self.server_url = server_url
        self.optimization_engine = OptimizationEngine()
        
    def discover_optimizable_strategies(self) -> Dict[str, Any]:
        """Find all strategies that support parameter optimization."""
        optimizable_strategies = {}
        
        # Import strategy discovery logic
        sys.path.append(os.path.dirname(os.path.abspath(__file__)))
        
        strategies_dir = "strategies"
        for category in ["core", "experimental"]:
            category_dir = os.path.join(strategies_dir, category)
            if not os.path.exists(category_dir):
                continue
                
            for filename in os.listdir(category_dir):
                if filename.endswith('.py') and not filename.startswith('__'):
                    module_name = filename[:-3]
                    try:
                        module = importlib.import_module(f"strategies.{category}.{module_name}")
                        
                        # Find strategy classes
                        for attr_name in dir(module):
                            attr = getattr(module, attr_name)
                            if (isinstance(attr, type) and 
                                hasattr(attr, '_get_metadata') and 
                                attr.__name__ != 'AdmissionStrategy'):
                                
                                # Check if strategy supports optimization
                                instance = attr()
                                if instance.supports_parameter_optimization():
                                    optimizable_strategies[attr.__name__] = {
                                        'class': attr,
                                        'module': f"strategies.{category}.{module_name}",
                                        'parameters': instance.get_tunable_parameters(),
                                        'metadata': instance.metadata
                                    }
                                    
                    except Exception as e:
                        console.print(f"[yellow]Warning: Could not import {module_name}: {e}[/yellow]")
        
        return optimizable_strategies
    
    def evaluate_strategy_performance(self, strategy_instance, num_games: int = 10) -> float:
        """
        Evaluate a strategy's performance by running multiple games.
        Returns average rejection count (lower is better).
        """
        total_rejections = 0
        successful_games = 0
        
        for game_num in range(num_games):
            try:
                # Create game
                response = requests.post(f"{self.server_url}/create-game", 
                                       json={"strategy": strategy_instance.__class__.__name__})
                if response.status_code != 200:
                    console.print(f"[red]Failed to create game: {response.text}[/red]")
                    continue
                    
                game_data = response.json()
                game_id = game_data["game_id"]
                
                # Initialize strategy for this game
                strategy_instance.initialize_game()
                
                # Play the game
                candidates_processed = 0
                while True:
                    # Get next candidate
                    response = requests.get(f"{self.server_url}/game/{game_id}/candidate")
                    if response.status_code != 200:
                        break
                        
                    candidate_data = response.json()
                    if not candidate_data["has_candidate"]:
                        break
                        
                    # Make decision using strategy
                    attributes = candidate_data["candidate"]
                    stats = candidate_data["stats"]
                    decision = strategy_instance.make_decision(attributes, stats)
                    
                    # Submit decision
                    response = requests.post(f"{self.server_url}/game/{game_id}/decision",
                                           json={"admit": decision})
                    if response.status_code != 200:
                        break
                        
                    candidates_processed += 1
                
                # Get final results
                response = requests.get(f"{self.server_url}/game/{game_id}/status")
                if response.status_code == 200:
                    final_stats = response.json()
                    if final_stats.get("completed", False):
                        strategy_instance.finalize_game(final_stats)
                        rejections = final_stats.get("rejected", 0)
                        total_rejections += rejections
                        successful_games += 1
                        
            except Exception as e:
                console.print(f"[red]Error in game {game_num}: {e}[/red]")
                continue
        
        if successful_games == 0:
            return float('inf')  # Worst possible score
            
        return total_rejections / successful_games
    
    def optimize_strategy(self, 
                         strategy_name: str,
                         optimizer_type: str = "random",
                         max_evaluations: int = 50,
                         games_per_evaluation: int = 5,
                         target_score: Optional[float] = None) -> OptimizationResult:
        """Optimize parameters for a specific strategy."""
        
        optimizable_strategies = self.discover_optimizable_strategies()
        
        if strategy_name not in optimizable_strategies:
            available = list(optimizable_strategies.keys())
            raise ValueError(f"Strategy '{strategy_name}' not found or not optimizable. Available: {available}")
        
        strategy_info = optimizable_strategies[strategy_name]
        strategy_class = strategy_info['class']
        parameters = strategy_info['parameters']
        
        console.print(f"[green]Optimizing {strategy_name}[/green]")
        console.print(f"Parameters to optimize: {[p.name for p in parameters]}")
        console.print(f"Using {optimizer_type} optimization with {max_evaluations} evaluations")
        console.print(f"Each evaluation runs {games_per_evaluation} games")
        
        def evaluation_function(strategy_instance) -> float:
            """Evaluation function for the optimization engine."""
            return self.evaluate_strategy_performance(strategy_instance, games_per_evaluation)
        
        # Run optimization
        result = self.optimization_engine.optimize_strategy(
            strategy_class=strategy_class,
            parameter_definitions=parameters,
            evaluation_function=evaluation_function,
            optimizer_type=optimizer_type,
            max_evaluations=max_evaluations,
            target_score=target_score
        )
        
        return result
    
    def show_optimization_status(self):
        """Show current optimization status and results."""
        optimizable_strategies = self.discover_optimizable_strategies()
        storage = ParameterStorage()
        
        console.print("\n[bold blue]Strategy Optimization Status[/bold blue]")
        
        table = Table()
        table.add_column("Strategy", style="green")
        table.add_column("Parameters", style="blue") 
        table.add_column("Optimized", style="yellow")
        table.add_column("Best Score", style="red")
        table.add_column("Last Updated", style="cyan")
        
        for strategy_name, info in optimizable_strategies.items():
            param_names = [p.name for p in info['parameters']]
            
            # Check if optimized
            optimization_result = storage.get_optimization_history(strategy_name)
            if optimization_result:
                optimized = "✅ Yes"
                best_score = f"{optimization_result.best_score:.1f}"
                last_updated = optimization_result.timestamp[:10]  # Date only
            else:
                optimized = "❌ No"
                best_score = "N/A"
                last_updated = "Never"
            
            table.add_row(
                strategy_name,
                ", ".join(param_names),
                optimized,
                best_score,
                last_updated
            )
        
        console.print(table)
        
        # Show non-optimizable strategies
        console.print("\n[bold yellow]Non-Optimizable Strategies[/bold yellow]")
        console.print("These strategies don't define tunable parameters:")
        
        # Find all strategies
        all_strategies = set()
        strategies_dir = "strategies"
        for category in ["core", "experimental"]:
            category_dir = os.path.join(strategies_dir, category)
            if os.path.exists(category_dir):
                for filename in os.listdir(category_dir):
                    if filename.endswith('.py') and not filename.startswith('__'):
                        module_name = filename[:-3]
                        try:
                            module = importlib.import_module(f"strategies.{category}.{module_name}")
                            for attr_name in dir(module):
                                attr = getattr(module, attr_name)
                                if (isinstance(attr, type) and 
                                    hasattr(attr, '_get_metadata') and 
                                    attr.__name__ != 'AdmissionStrategy'):
                                    all_strategies.add(attr.__name__)
                        except:
                            pass
        
        non_optimizable = all_strategies - set(optimizable_strategies.keys())
        for strategy in sorted(non_optimizable):
            console.print(f"  • {strategy}")


def main():
    parser = argparse.ArgumentParser(description="Optimize strategy parameters")
    parser.add_argument("--strategy", type=str, help="Strategy name to optimize")
    parser.add_argument("--optimizer", type=str, default="random", 
                       choices=["random", "evolutionary"],
                       help="Optimization algorithm to use")
    parser.add_argument("--max-evaluations", type=int, default=50,
                       help="Maximum number of parameter evaluations")
    parser.add_argument("--games-per-eval", type=int, default=5,
                       help="Number of games per parameter evaluation")
    parser.add_argument("--target-score", type=float, 
                       help="Stop optimization when this score is reached")
    parser.add_argument("--status", action="store_true",
                       help="Show optimization status for all strategies")
    parser.add_argument("--list", action="store_true",
                       help="List all optimizable strategies")
    
    args = parser.parse_args()
    
    optimizer = StrategyOptimizer()
    
    if args.status:
        optimizer.show_optimization_status()
        return
        
    if args.list:
        strategies = optimizer.discover_optimizable_strategies()
        console.print("\n[bold green]Optimizable Strategies:[/bold green]")
        for name, info in strategies.items():
            console.print(f"  • {name}: {len(info['parameters'])} parameters")
        return
    
    if not args.strategy:
        console.print("[red]Please specify a strategy with --strategy or use --status to see options[/red]")
        return
    
    try:
        # Check server connection
        response = requests.get(f"{optimizer.server_url}/")
        if response.status_code != 200:
            console.print(f"[red]Server not responding at {optimizer.server_url}[/red]")
            return
            
        console.print(f"[green]✅ Connected to server at {optimizer.server_url}[/green]")
        
        # Run optimization
        result = optimizer.optimize_strategy(
            strategy_name=args.strategy,
            optimizer_type=args.optimizer,
            max_evaluations=args.max_evaluations,
            games_per_evaluation=args.games_per_eval,
            target_score=args.target_score
        )
        
        # Display results
        console.print(Panel(
            f"[bold green]Optimization Complete![/bold green]\n\n"
            f"Strategy: {args.strategy}\n"
            f"Best Score: {result.best_score:.1f} rejections\n"
            f"Total Evaluations: {result.total_evaluations}\n"
            f"Optimization Time: {result.optimization_time:.1f}s\n"
            f"Best Parameters: {json.dumps(result.best_params, indent=2)}"
        ))
        
    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        return


if __name__ == "__main__":
    main()