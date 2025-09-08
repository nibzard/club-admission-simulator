"""
Modular Club Admission Strategy Client
Uses the new strategy management system with auto-discovery and retirement
"""

import requests
import statistics
import logging
import argparse
from typing import Optional, List
from rich.console import Console
from rich.table import Table
import json
from pathlib import Path

from strategy_manager import StrategyManager
from strategies.base import AdmissionStrategy

logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger(__name__)

console = Console()


def play_game(strategy: AdmissionStrategy, strategy_manager: StrategyManager, debug: bool = False) -> Optional[dict]:
    """Plays a single game using a given strategy and returns the final result."""
    try:
        response = requests.post(f"{strategy_manager.api_base_url}/game", 
                                json={"strategy_name": strategy.metadata.name}, timeout=10)
        response.raise_for_status()
        game_data = response.json()
        game_id = game_data["game_id"]
    except requests.RequestException as e:
        logger.error(f"Failed to create game: {e}")
        return None

    strategy.initialize_game()
    decisions_made = 0

    try:
        while True:
            # Get next candidate
            try:
                response = requests.get(f"{strategy_manager.api_base_url}/game/{game_id}/candidate", timeout=10)
                if response.status_code == 404:
                    break  # Game over
                response.raise_for_status()
                
                candidate_data = response.json()
                candidate = candidate_data["candidate"]
                stats = candidate_data["stats"]
                
            except requests.RequestException as e:
                logger.error(f"Failed to get candidate: {e}")
                break
            
            # Make decision
            admit = strategy.make_decision(candidate, stats)
            decisions_made += 1

            if debug and decisions_made <= 5:
                console.print(f"  Decision {decisions_made}: Person({candidate}) -> {'ADMIT' if admit else 'REJECT'}")

            # Submit decision
            try:
                response = requests.post(f"{strategy_manager.api_base_url}/game/{game_id}/decision",
                                       json={"admit": admit}, timeout=10)
                response.raise_for_status()
            except requests.RequestException as e:
                logger.error(f"Failed to submit decision: {e}")
                break
        
        # Get final results
        response = requests.get(f"{strategy_manager.api_base_url}/game/{game_id}/status", timeout=10)
        response.raise_for_status()
        final_stats = response.json()
        
        # Update strategy performance
        game_result = {
            'completed': True,
            'quotas_met': (final_stats['young'] >= 600 and final_stats['well_dressed'] >= 600),
            'rejected': final_stats['rejected'],
            'efficiency': final_stats['efficiency']
        }
        strategy.finalize_game(game_result)
        
        return {
            'game_id': game_id,
            'strategy': strategy.metadata.name,
            'young': final_stats['young'],
            'well_dressed': final_stats['well_dressed'], 
            'admitted': final_stats['admitted'],
            'rejected': final_stats['rejected'],
            'efficiency': final_stats['efficiency'],
            'quotas_met': game_result['quotas_met']
        }
        
    except requests.RequestException as e:
        logger.error(f"Game error: {e}")
        return None


def run_strategy_comparison(games_per_strategy: int = 1, strategy_filter: Optional[List[str]] = None,
                          debug: bool = False, quiet: bool = False) -> dict:
    """Run comparison of all active strategies"""
    
    strategy_manager = StrategyManager()
    
    if not quiet:
        console.print(f"\n[bold blue]Strategy Management System Status[/bold blue]")
        status = strategy_manager.get_status()
        console.print(f"API Status: {status['api_status']}")
        console.print(f"Active Strategies: {status['registry_summary']['active']}")
        console.print(f"Total Strategies: {status['registry_summary']['total']}")
        console.print()
    
    # Use StrategyManager to run games
    results = strategy_manager.run_strategy_games(games_per_strategy, strategy_filter)
    
    if not quiet:
        display_results(results, games_per_strategy)
        
        if results['retired_strategies']:
            console.print(f"\n[bold red]Retired Strategies:[/bold red] {', '.join(results['retired_strategies'])}")
    
    return results


def display_results(results: dict, games_per_strategy: int):
    """Display results in a formatted table"""
    
    strategy_results = results['results']
    successful_results = {name: data for name, data in strategy_results.items() 
                         if data['games_completed'] > 0}
    
    if not successful_results:
        console.print("[bold red]No successful games completed![/bold red]")
        return
    
    # Find best game overall
    best_game = None
    best_rejection_count = float('inf')
    
    for strategy_name, data in successful_results.items():
        if 'results' in data:
            for game_result in data['results']:
                if game_result['rejected'] < best_rejection_count:
                    best_rejection_count = game_result['rejected']
                    best_game = {**game_result, 'strategy': strategy_name}
    
    if best_game:
        console.print(f"\n[bold green]Best Game Overall:[/bold green]")
        console.print(f"Strategy: {best_game['strategy']}")
        console.print(f"Young: {best_game['young']}/600")
        console.print(f"Well-dressed: {best_game['well_dressed']}/600") 
        console.print(f"Admitted: {best_game['admitted']}/1000")
        console.print(f"Rejected: {best_game['rejected']}")
        console.print(f"Efficiency: {best_game['efficiency']:.4f}")
    
    # Create performance table
    table = Table(title=f"Strategy Performance Comparison (Averages over {games_per_strategy} Games)")
    table.add_column("Strategy", style="cyan", no_wrap=True)
    table.add_column("Games", justify="center")
    table.add_column("Avg. Efficiency", justify="right")
    table.add_column("Avg. Rejections", justify="right")
    table.add_column("Avg. Young", justify="right")
    table.add_column("Avg. Well-dressed", justify="right")
    table.add_column("Met Quotas?", justify="center")
    
    # Sort by average rejections (lower is better)
    sorted_strategies = sorted(successful_results.items(), key=lambda x: x[1]['avg_rejections'])
    
    for strategy_name, data in sorted_strategies:
        quotas_met = "Yes" if data['games_successful'] > 0 else "No"
        quota_color = "green" if data['games_successful'] > 0 else "red"
        
        # Calculate averages from individual game results
        young_avg = sum(r.get('young', 0) for r in data.get('results', [])) / max(1, len(data.get('results', [])))
        wd_avg = sum(r.get('well_dressed', 0) for r in data.get('results', [])) / max(1, len(data.get('results', [])))
        
        table.add_row(
            strategy_name[:10] + "..." if len(strategy_name) > 13 else strategy_name,
            f"{data['games_completed']}/{games_per_strategy}",
            f"{data['avg_efficiency']:.4f}",
            f"{data['avg_rejections']:.0f}",
            f"{young_avg:.0f}/600",
            f"{wd_avg:.0f}/600",
            f"[{quota_color}]{quotas_met}[/{quota_color}]"
        )
    
    console.print(table)
    
    # Display summary
    if 'summary' in results and 'best_strategy' in results['summary']:
        summary = results['summary']
        console.print(f"\n[bold]Summary:[/bold]")
        console.print(f"Best Strategy: {summary['best_strategy']['name']}")
        console.print(f"Best Avg Rejections: {summary['best_strategy']['avg_rejections']:.0f}")
        console.print(f"Total Games Played: {summary['total_games_played']}")


def main():
    parser = argparse.ArgumentParser(description='Modular Club Admission Strategy Simulator')
    parser.add_argument('--games', '-g', type=int, default=20,
                        help='Number of games per strategy (default: 20)')
    parser.add_argument('--strategy', '-s', type=str,
                        help='Run only specific strategy by name')
    parser.add_argument('--debug', action='store_true',
                        help='Show first 5 decisions per game')
    parser.add_argument('--quiet', '-q', action='store_true',
                        help='Suppress individual game output')
    parser.add_argument('--list-strategies', action='store_true',
                        help='List all available strategies')
    parser.add_argument('--status', action='store_true',
                        help='Show strategy management system status')
    parser.add_argument('--refresh', action='store_true',
                        help='Force refresh strategy discovery')
    
    args = parser.parse_args()
    
    strategy_manager = StrategyManager()
    
    if args.refresh:
        strategy_manager.refresh_strategies(force=True)
        console.print("[green]Strategy discovery refreshed[/green]")
    
    if args.status:
        status = strategy_manager.get_status()
        console.print(json.dumps(status, indent=2, default=str))
        return
    
    if args.list_strategies:
        active_strategies = strategy_manager.get_active_strategies()
        console.print(f"\n[bold]Available Active Strategies ({len(active_strategies)}):[/bold]")
        
        for strategy in active_strategies:
            console.print(f"- {strategy.metadata.name} v{strategy.metadata.version} ({strategy.metadata.category})")
            console.print(f"  {strategy.metadata.description}")
            if strategy.performance.total_games > 0:
                console.print(f"  Performance: {strategy.performance.avg_rejections:.0f} avg rejections, "
                             f"{strategy.performance.total_games} games")
        return
    
    # Run the strategy comparison
    strategy_filter = [args.strategy] if args.strategy else None
    
    results = run_strategy_comparison(
        games_per_strategy=args.games,
        strategy_filter=strategy_filter,
        debug=args.debug,
        quiet=args.quiet
    )
    
    # Save performance data
    strategy_manager.registry.save_performance()


if __name__ == "__main__":
    main()