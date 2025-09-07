import requests
import statistics
import logging
import argparse
from typing import Optional
from rich.console import Console
from rich.table import Table
from strategies import AdmissionStrategy, ForwardLookingGreedy, NaiveGreedy, PrioritizeBoth, AdaptiveThreshold, UrgencyBased, Conservative, OptimalThreshold, ProbabilisticOptimal, GreedyOptimal, SmartAdaptive, UltraOptimal, HyperOptimal, PhaseAdaptiveRBCR, RBCR, RBCRImproved, OptimalOnline
from config import API_URL, Config

logging.basicConfig(level=logging.WARNING)  # Reduced default logging
logger = logging.getLogger(__name__)

def play_game(scenario_id: int, strategy: AdmissionStrategy, debug: bool = False) -> Optional[dict]:
    """Plays a single game using a given strategy and returns the final result."""
    try:
        response = requests.post(f"{API_URL}/game", json={"scenario_id": scenario_id, "strategy_name": strategy.name}, timeout=10)
        response.raise_for_status()
        game_id = response.json()["game_id"]
    except requests.RequestException as e:
        logger.error(f"Failed to create game: {e}")
        return None

    try:
        response = requests.get(f"{API_URL}/game/{game_id}", timeout=10)
        response.raise_for_status()
        game_state = response.json()
    except requests.RequestException as e:
        logger.error(f"Failed to get game state: {e}")
        return None

    stats = {
        "admitted": 0,
        "target_capacity": game_state["target_capacity"],
        "quotas": {
            attr: {"needed": data["needed"]}
            for attr, data in game_state["constraints"].items()
        }
    }
    
    decisions_made = 0
    young_admitted = 0
    well_dressed_admitted = 0

    while stats["admitted"] < stats["target_capacity"]:
        try:
            response = requests.post(f"{API_URL}/game/{game_id}/person", timeout=10)
            response.raise_for_status()
            attributes = response.json().get("attributes", {})
        except requests.RequestException as e:
            logger.error(f"Failed to get person: {e}")
            break
        
        admit = strategy.make_decision(attributes, stats)
        decisions_made += 1

        if debug and decisions_made <= 5:  # Show first 5 decisions for debugging
            print(f"  Decision {decisions_made}: Person({attributes}) -> {'ADMIT' if admit else 'REJECT'}")

        try:
            response = requests.post(
                f"{API_URL}/game/{game_id}/decision",
                json={"admit": admit, "attributes": attributes},
                timeout=10
            )
            response.raise_for_status()
        except requests.RequestException as e:
            logger.error(f"Failed to submit decision: {e}")
            break

        if admit:
            stats["admitted"] += 1
            if attributes.get("well_dressed"): 
                stats["quotas"]["well_dressed"]["needed"] -= 1
                well_dressed_admitted += 1
            if attributes.get("young"): 
                stats["quotas"]["young"]["needed"] -= 1
                young_admitted += 1
    
    if debug:
        print(f"  Final local counts - Young: {young_admitted}, Well-dressed: {well_dressed_admitted}")
    
    try:
        response = requests.get(f"{API_URL}/leaderboard", timeout=10)
        response.raise_for_status()
        for result in response.json():
            if result["game_id"] == game_id:
                return result
    except requests.RequestException:
        pass
    return None

def main():
    parser = argparse.ArgumentParser(description='Club Admission Strategy Simulator')
    parser.add_argument('--games', '-g', type=int, default=Config.DEFAULT_GAMES_PER_STRATEGY,
                        help=f'Number of games per strategy (default: {Config.DEFAULT_GAMES_PER_STRATEGY})')
    parser.add_argument('--strategy', '-s', type=str, choices=[
        'NaiveGreedy', 'PrioritizeBoth', 'ForwardLookingGreedy', 
        'AdaptiveThreshold', 'UrgencyBased', 'Conservative', 
        'OptimalThreshold', 'ProbabilisticOptimal', 'GreedyOptimal', 'SmartAdaptive',
        'UltraOptimal', 'HyperOptimal',
        'PhaseAdaptiveRBCR': PhaseAdaptiveRBCR, 'PhaseAdaptiveRBCR', 'RBCR', 'RBCRImproved', 'OptimalOnline', 'all'
    ], default='all', help='Run only a specific strategy (default: all)')
    parser.add_argument('--scenario', type=int, default=1,
                        help='Scenario ID to use (default: 1)')
    parser.add_argument('--debug', action='store_true',
                        help='Show debug information during game play')
    parser.add_argument('--quiet', '-q', action='store_true',
                        help='Suppress individual game output, show only summary')
    
    args = parser.parse_args()
    console = Console()
    
    # Strategy mapping
    strategy_classes = {
        'NaiveGreedy': NaiveGreedy,
        'PrioritizeBoth': PrioritizeBoth,
        'ForwardLookingGreedy': ForwardLookingGreedy,
        'AdaptiveThreshold': AdaptiveThreshold,
        'UrgencyBased': UrgencyBased,
        'Conservative': Conservative,
        'OptimalThreshold': OptimalThreshold,
        'ProbabilisticOptimal': ProbabilisticOptimal,
        'GreedyOptimal': GreedyOptimal,
        'SmartAdaptive': SmartAdaptive,
        'UltraOptimal': UltraOptimal,
        'HyperOptimal': HyperOptimal,
        '': ,
        'PhaseAdaptiveRBCR': PhaseAdaptiveRBCR,
        'RBCR': RBCR,
        'RBCRImproved': RBCRImproved,
        'OptimalOnline': OptimalOnline,
    }
    
    if args.strategy == 'all':
        strategies_to_test = [cls() for cls in strategy_classes.values()]
    else:
        strategies_to_test = [strategy_classes[args.strategy]()]

    overall_results = []
    all_games = []

    for strategy in strategies_to_test:
        if not args.quiet:
            console.print(f"[bold underline]Testing Strategy: {strategy.name}[/bold underline]")
        strategy_results = []
        for i in range(1, args.games + 1):
            if not args.quiet:
                console.print(f"  Running game {i}/{args.games} for {strategy.name}...")
            
            result = play_game(scenario_id=args.scenario, strategy=strategy, debug=args.debug)
            if result:
                strategy_results.append(result)
                all_games.append({**result, 'strategy': strategy.name})
                
                if not args.quiet:
                    # Display individual game results
                    young_count = result['final_counts'].get('young', 0)
                    wd_count = result['final_counts'].get('well_dressed', 0)
                    admitted = result['admitted_count']
                    rejected = result['rejected_count']
                    efficiency = result['efficiency']
                    
                    console.print(f"    Game {i}: Young: {young_count}/600, Well-dressed: {wd_count}/600, "
                                f"Admitted: {admitted}/1000, Rejected: {rejected}, Efficiency: {efficiency:.4f}")
            elif not args.quiet:
                console.print(f"    [red]Game {i} failed[/red]")
        
        if not strategy_results:
            console.print(f"[red]No games completed for strategy {strategy.name}.[/red]")
            continue

        avg_efficiency = statistics.mean(r['efficiency'] for r in strategy_results)
        avg_rejections = statistics.mean(r['rejected_count'] for r in strategy_results)
        
        # Check if quotas were met on average
        avg_young = statistics.mean(r['final_counts'].get('young', 0) for r in strategy_results)
        avg_wd = statistics.mean(r['final_counts'].get('well_dressed', 0) for r in strategy_results)
        quotas_met = avg_young >= 600 and avg_wd >= 600

        overall_results.append({
            "strategy": strategy.name,
            "avg_efficiency": avg_efficiency,
            "avg_rejections": avg_rejections,
            "avg_young": avg_young,
            "avg_well_dressed": avg_wd,
            "quotas_met": "Yes" if quotas_met else "No",
            "games_completed": len(strategy_results),
        })

    # Display final summary table
    table_title = f"Strategy Performance Comparison (Averages over {args.games} Games)"
    summary_table = Table(title=table_title)
    summary_table.add_column("Strategy", style="cyan")
    summary_table.add_column("Games", style="white")
    summary_table.add_column("Avg. Efficiency", style="magenta")
    summary_table.add_column("Avg. Rejections", style="green")
    summary_table.add_column("Avg. Young", style="blue")
    summary_table.add_column("Avg. Well-dressed", style="blue")
    summary_table.add_column("Met Quotas?", style="yellow")

    overall_results.sort(key=lambda x: x['avg_efficiency'], reverse=True)

    for res in overall_results:
        summary_table.add_row(
            res['strategy'],
            f"{res['games_completed']}/{args.games}",
            f"{res['avg_efficiency']:.4f}",
            f"{res['avg_rejections']:.0f}",
            f"{res['avg_young']:.0f}/600",
            f"{res['avg_well_dressed']:.0f}/600",
            res['quotas_met']
        )
    
    # Find and display best game
    if all_games:
        best_game = max(all_games, key=lambda x: x['efficiency'])
        console.print("\n")
        console.print("[bold green]Best Game Overall:[/bold green]")
        console.print(f"Strategy: {best_game['strategy']}")
        console.print(f"Young: {best_game['final_counts'].get('young', 0)}/600")
        console.print(f"Well-dressed: {best_game['final_counts'].get('well_dressed', 0)}/600")
        console.print(f"Admitted: {best_game['admitted_count']}/1000")
        console.print(f"Rejected: {best_game['rejected_count']}")
        console.print(f"Efficiency: {best_game['efficiency']:.4f}")
    
    console.print("\n\n")
    console.print(summary_table)

if __name__ == "__main__":
    main()
