"""
Online Strategy Client for Listen Labs Berghain Challenge API (Fixed Version)
Handles numeric attribute IDs (1=young, 2=well_dressed), error handling, and early termination.
"""

import requests
import json
import sys
import os
import argparse
import importlib
import time
from pathlib import Path
from typing import Dict, Any, Optional
from datetime import datetime

# Add project root to path for imports
sys.path.append(str(Path(__file__).parent))

from strategies.base import AdmissionStrategy as BaseStrategy

API_BASE = "https://berghain.challenges.listenlabs.ai"
PLAYER_ID = "519edc16-a19f-4ec2-98a5-5a07486d802e"
SCENARIO = 1
TARGET_CAPACITY = 1000

# Rate limiting configuration
REQUEST_DELAY = 0.2  # 200ms delay between API calls
MAX_RETRIES = 3
BASE_BACKOFF = 1.0  # Base delay for exponential backoff
MAX_CONSECUTIVE_NO_PERSON = 5  # Max times we allow no nextPerson before giving up

# Map API numeric IDs to strategy strings (adjust if different)
ATTRIBUTE_MAP = {1: "young", 2: "well_dressed"}

def discover_strategies() -> Dict[str, str]:
    """Discover all available strategies in the strategies directory."""
    strategies = {}
    strategies_dir = Path(__file__).parent / "strategies"
    
    # Search in all subdirectories
    for subdir in ["core", "experimental", "retired"]:
        subdir_path = strategies_dir / subdir
        if subdir_path.exists():
            for py_file in subdir_path.glob("*.py"):
                if py_file.stem != "__init__":
                    module_path = f"strategies.{subdir}.{py_file.stem}"
                    try:
                        module = importlib.import_module(module_path)
                        # Find strategy class
                        for attr_name in dir(module):
                            attr = getattr(module, attr_name)
                            if (isinstance(attr, type) and 
                                issubclass(attr, BaseStrategy) and 
                                attr != BaseStrategy):
                                strategies[attr_name] = module_path
                                break
                    except ImportError:
                        continue
    
    return strategies

def load_strategy(strategy_name: str) -> BaseStrategy:
    """Load a strategy by name."""
    strategies = discover_strategies()
    if strategy_name not in strategies:
        available = list(strategies.keys())
        raise ValueError(f"Strategy '{strategy_name}' not found. Available: {available}")
    
    module = importlib.import_module(strategies[strategy_name])
    for attr_name in dir(module):
        attr = getattr(module, attr_name)
        if (isinstance(attr, type) and 
            issubclass(attr, BaseStrategy) and 
            attr != BaseStrategy and
            attr_name == strategy_name):
            return attr()
    
    raise ValueError(f"Strategy class '{strategy_name}' not found in module")

def create_game() -> Optional[Dict[str, Any]]:
    url = f"{API_BASE}/new-game"
    params = {"scenario": SCENARIO, "playerId": PLAYER_ID}
    try:
        response = requests.get(url, params=params, timeout=10)
        if response.status_code == 429:
            print("Rate limit hit; waiting 60s...")
            import time; time.sleep(60)
            response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        print(f"API Response: {json.dumps(data, indent=2)}")
        return data
    except requests.RequestException as e:
        status_code = getattr(response, 'status_code', 'N/A') if 'response' in locals() else 'N/A'
        print(f"Failed to create game (status {status_code}): {e}")
        if 'response' in locals():
            print(f"Response text: {response.text}")
        return None

def decide_and_next(game_id: str, person_index: int, accept: bool, retry_count: int = 0) -> Optional[Dict[str, Any]]:
    """Make decision and get next person with exponential backoff rate limiting."""
    url = f"{API_BASE}/decide-and-next"
    params = {"gameId": game_id, "personIndex": person_index, "accept": str(accept).lower()}
    
    # Add delay between requests to avoid rate limiting
    time.sleep(REQUEST_DELAY)
    
    try:
        response = requests.get(url, params=params, timeout=10)
        
        if response.status_code == 429:
            if retry_count < MAX_RETRIES:
                # Exponential backoff: wait longer with each retry
                wait_time = BASE_BACKOFF * (2 ** retry_count)
                print(f"Rate limit hit; waiting {wait_time}s before retry {retry_count + 1}/{MAX_RETRIES}...")
                time.sleep(wait_time)
                return decide_and_next(game_id, person_index, accept, retry_count + 1)
            else:
                print(f"Rate limit exceeded maximum retries ({MAX_RETRIES})")
                return None
        
        response.raise_for_status()
        data = response.json()
        print(f"Decision API Response for index {person_index}: status={data.get('status')}, nextPerson={data.get('nextPerson') is not None}")
        return data
        
    except requests.RequestException as e:
        if retry_count < MAX_RETRIES:
            wait_time = BASE_BACKOFF * (2 ** retry_count)
            print(f"Request failed, retrying in {wait_time}s... (attempt {retry_count + 1}/{MAX_RETRIES})")
            time.sleep(wait_time)
            return decide_and_next(game_id, person_index, accept, retry_count + 1)
        else:
            print(f"Failed decide/next for index {person_index} after {MAX_RETRIES} retries (status {getattr(response, 'status_code', 'N/A')}): {e}")
            if 'response' in locals():
                print(f"Response text: {response.text}")
            return None

def map_attributes(api_attrs: Dict) -> Dict[str, bool]:
    """Map API attributes to strategy format."""
    # API already returns string attributes, just ensure proper format
    mapped = {"young": False, "well_dressed": False}
    for attr_name, value in api_attrs.items():
        if attr_name in mapped:
            mapped[attr_name] = bool(value)
    return mapped

def play_game(strategy, game_data: Dict[str, Any], debug: bool = False) -> Dict[str, Any]:
    game_id = game_data["gameId"]
    constraints = {c["attribute"]: {"needed": c["minCount"], "admitted": 0} for c in game_data["constraints"]}
    original_needed = {c["attribute"]: c["minCount"] for c in game_data["constraints"]}
    # Update stats with API frequencies if needed
    stats = {
        "quotas": constraints,
        "admitted": 0,
        "target_capacity": TARGET_CAPACITY,
        "rejected": 0
    }
    
    strategy.initialize_game()
    current_index = 0
    admitted_count = 0
    rejected_count = 0
    
    # Get first person (no decision)
    first_params = {"gameId": game_id, "personIndex": 0}
    first_response = requests.get(f"{API_BASE}/decide-and-next", params=first_params, timeout=10)
    if first_response.status_code != 200:
        print(f"Failed first person (status {first_response.status_code}): {first_response.text}")
        return {"error": "Failed to start game", "status": "failed"}
    
    data = first_response.json()
    if data["status"] != "running" or not data.get("nextPerson"):
        print(f"Unexpected first response: {json.dumps(data, indent=2)}")
        return {"error": "Invalid first person", "status": data.get("status", "unknown")}
    
    current_person = data["nextPerson"]
    print(f"Game {game_id}: Starting with person {current_person['personIndex']}, attributes {current_person['attributes']}")
    
    consecutive_no_person_count = 0
    
    while data["status"] == "running":
        # Check if we have a current person to process
        if not data.get("nextPerson"):
            consecutive_no_person_count += 1
            print(f"⚠️  No nextPerson provided in response (consecutive: {consecutive_no_person_count}/{MAX_CONSECUTIVE_NO_PERSON})")
            
            if consecutive_no_person_count >= MAX_CONSECUTIVE_NO_PERSON:
                print(f"❌ Stopping game: No nextPerson provided {MAX_CONSECUTIVE_NO_PERSON} times in a row")
                print("This likely indicates API rate limiting or game completion")
                break
            
            # Wait a bit and try to continue the loop to see if next response has a person
            time.sleep(1.0)
            continue
        
        # Reset counter since we got a person
        consecutive_no_person_count = 0
        current_person = data["nextPerson"]
        
        # Map attributes
        strategy_attrs = map_attributes(current_person["attributes"])
        
        # Make decision
        admit = strategy.make_decision(strategy_attrs, stats)
        person_index = current_person["personIndex"]
        
        # Debug output when approaching capacity or quotas met
        if admitted_count >= 930 or (stats["quotas"]["young"]["needed"] == 0 and stats["quotas"]["well_dressed"]["needed"] == 0):
            print(f"[DEBUG] Person {person_index}: attrs={strategy_attrs}, admitted={admitted_count}, "
                  f"remaining_cap={TARGET_CAPACITY - admitted_count}, young_need={stats['quotas']['young']['needed']}, "
                  f"wd_need={stats['quotas']['well_dressed']['needed']}, decision={'ADMIT' if admit else 'REJECT'}")
        
        if debug or person_index < 5:  # Always show first 5 decisions, or all if debug
            print(f"Person {person_index}: API attrs {current_person['attributes']} -> Strategy {strategy_attrs} -> {'Admit' if admit else 'Reject'}")
        elif person_index % 100 == 0:  # Show progress every 100 people
            print(f"Progress: Person {person_index}, Admitted: {admitted_count}, Rejected: {rejected_count}")
        
        # Submit decision using the API's personIndex
        next_data = decide_and_next(game_id, person_index, admit)
        if not next_data:
            print(f"❌ Game end at index {person_index}: No response from API after retries")
            break
        
        # Update stats immediately after decision
        if admit:
            admitted_count += 1
            # Update quotas based on mapped attrs
            for attr, has_attr in strategy_attrs.items():
                if has_attr and attr in stats["quotas"]:
                    stats["quotas"][attr]["admitted"] += 1
                    # Only decrement needed if still positive (don't go negative)
                    if stats["quotas"][attr]["needed"] > 0:
                        stats["quotas"][attr]["needed"] -= 1
            stats["admitted"] = admitted_count  # Use actual count
        else:
            rejected_count += 1
            stats["rejected"] = rejected_count  # Use actual count
        
        data = next_data
        
        # Check if game completed
        if data["status"] == "completed":
            print(f"✅ Game completed successfully at index {person_index}")
            print(f"Final stats: admitted={admitted_count}, rejected={rejected_count}")
            print(f"Quotas: young={stats['quotas']['young']['admitted']}/{original_needed['young']}, "
                  f"well_dressed={stats['quotas']['well_dressed']['admitted']}/{original_needed['well_dressed']}")
            print(f"API response: {json.dumps(data, indent=2)}")
            break
        
        # Log progress for debugging
        if debug or person_index % 100 == 0:
            if data.get("nextPerson"):
                next_person_index = data["nextPerson"]["personIndex"]
                print(f"Got next person {next_person_index}, attributes {data['nextPerson']['attributes']}")
            print(f"Current: admitted={admitted_count}, rejected={rejected_count}, "
                  f"young_needed={stats['quotas']['young']['needed']}, wd_needed={stats['quotas']['well_dressed']['needed']}")
    
    # Final status check
    final_status = data.get("status", "unknown")
    if final_status != "completed":
        print(f"⚠️  Game ended with status: {final_status}")
        print(f"Final: admitted={admitted_count}, rejected={rejected_count}")
        if consecutive_no_person_count >= MAX_CONSECUTIVE_NO_PERSON:
            print("Game likely ended due to API rate limiting (no nextPerson provided)")
    
    # Check if quotas met or game completed
    quotas_met = all(stats["quotas"][attr]["admitted"] >= original_needed[attr] for attr in stats["quotas"])
    final_status = data.get("status", "unknown")
    total_processed = admitted_count + rejected_count
    efficiency = (admitted_count / total_processed * 100) if total_processed > 0 else 0
    
    final_stats = {
        "completed": final_status == "completed",
        "quotas_met": quotas_met,
        "rejected": rejected_count,
        "efficiency": efficiency
    }
    strategy.finalize_game(final_stats)
    
    result = {
        "game_id": game_id,
        "admitted": admitted_count,
        "rejected": rejected_count,
        "efficiency": efficiency,
        "quotas_met": quotas_met,
        "final_status": final_status,
        "strategy_avg_rejections": strategy.performance.avg_rejections if strategy.performance.total_games > 0 else 0
    }
    print(f"Game {game_id} complete: {result}")
    return result

def parse_args():
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Online Strategy Client for Listen Labs Berghain Challenge API",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    
    parser.add_argument(
        "--strategy", "-s",
        type=str,
        default="DynamicEfficiencyTracker",
        help="Strategy to use, or 'all' to test all strategies (default: DynamicEfficiencyTracker)"
    )
    
    parser.add_argument(
        "--games", "-g",
        type=int,
        default=1,
        help="Number of games to run (default: 1)"
    )
    
    parser.add_argument(
        "--list-strategies",
        action="store_true",
        help="List all available strategies and exit"
    )
    
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable debug logging"
    )
    
    parser.add_argument(
        "--scenario",
        type=int,
        default=1,
        choices=[1, 2, 3],
        help="API scenario to use (1, 2, or 3, default: 1)"
    )
    
    parser.add_argument(
        "--request-delay",
        type=float,
        default=REQUEST_DELAY,
        help=f"Delay between API requests in seconds (default: {REQUEST_DELAY})"
    )
    
    parser.add_argument(
        "--max-retries",
        type=int,
        default=MAX_RETRIES,
        help=f"Maximum retries for failed requests (default: {MAX_RETRIES})"
    )
    
    parser.add_argument(
        "--max-no-person",
        type=int,
        default=MAX_CONSECUTIVE_NO_PERSON,
        help=f"Max consecutive 'no nextPerson' before giving up (default: {MAX_CONSECUTIVE_NO_PERSON})"
    )
    
    return parser.parse_args()

def main():
    args = parse_args()
    
    # Handle list strategies
    if args.list_strategies:
        strategies = discover_strategies()
        print("Available strategies:")
        for name in sorted(strategies.keys()):
            print(f"  - {name}")
        return
    
    # Update global configuration
    global SCENARIO, REQUEST_DELAY, MAX_RETRIES, MAX_CONSECUTIVE_NO_PERSON
    SCENARIO = args.scenario
    REQUEST_DELAY = args.request_delay
    MAX_RETRIES = args.max_retries  
    MAX_CONSECUTIVE_NO_PERSON = args.max_no_person
    
    # Show configuration
    print(f"Configuration:")
    print(f"  Request delay: {REQUEST_DELAY}s")
    print(f"  Max retries: {MAX_RETRIES}")
    print(f"  Max consecutive no-person: {MAX_CONSECUTIVE_NO_PERSON}")
    
    # Determine which strategies to run
    strategies_to_run = []
    if args.strategy.lower() == "all":
        # Run all discovered strategies
        all_strategies = discover_strategies()
        for strategy_name in sorted(all_strategies.keys()):
            try:
                strategy = load_strategy(strategy_name)
                strategies_to_run.append((strategy_name, strategy))
            except ValueError as e:
                print(f"Warning: Could not load strategy {strategy_name}: {e}")
        print(f"Running all {len(strategies_to_run)} strategies with {args.games} game(s) each")
    else:
        # Run single strategy
        try:
            strategy = load_strategy(args.strategy)
            strategies_to_run.append((args.strategy, strategy))
            print(f"Using strategy: {args.strategy}")
        except ValueError as e:
            print(f"Error: {e}")
            return
    
    # Run games for each strategy
    all_results = {}
    for strategy_name, strategy in strategies_to_run:
        print(f"\n{'='*60}")
        print(f"Testing Strategy: {strategy_name}")
        print(f"{'='*60}")
        
        results = []
        for i in range(args.games):
            print(f"\n--- Game {i+1}/{args.games} for {strategy_name} ---")
            game_data = create_game()
            if not game_data:
                print("Failed to create game, skipping...")
                continue
            
            print(f"Created game {game_data['gameId']} with constraints: {game_data['constraints']}")
            game_result = play_game(strategy, game_data, debug=args.debug)
            game_result['strategy'] = strategy_name  # Add strategy name to result
            results.append(game_result)
        
        all_results[strategy_name] = results
        
        # Per-strategy summary
        if results:
            successful = [r for r in results if r.get("final_status") == "completed" and r["quotas_met"]]
            partial = [r for r in results if r.get("final_status") == "running" or not r["quotas_met"]]
            
            if successful:
                avg_rejections = sum(r["rejected"] for r in successful) / len(successful)
                quota_success = len(successful) / len(results) * 100
                print(f"\n{strategy_name} Summary ({len(successful)} successful / {len(results)} total):")
                print(f"  Avg Rejections: {avg_rejections:.0f}")
                print(f"  Quota Success Rate: {quota_success:.1f}%")
                print(f"  Avg Efficiency: {sum(r['efficiency'] for r in results) / len(results):.3f}")
            else:
                print(f"\n{strategy_name}: No successful games. Partial: {len(partial)}")
    
    # Overall summary if running multiple strategies
    if len(strategies_to_run) > 1:
        print(f"\n{'='*60}")
        print("OVERALL SUMMARY - All Strategies")
        print(f"{'='*60}")
        
        strategy_performance = []
        for strategy_name, results in all_results.items():
            successful = [r for r in results if r.get("final_status") == "completed" and r["quotas_met"]]
            if successful:
                avg_rejections = sum(r["rejected"] for r in successful) / len(successful)
                quota_rate = len(successful) / len(results) * 100
                avg_efficiency = sum(r['efficiency'] for r in results) / len(results)
                strategy_performance.append({
                    'name': strategy_name,
                    'avg_rejections': avg_rejections,
                    'quota_rate': quota_rate,
                    'efficiency': avg_efficiency,
                    'successful_games': len(successful),
                    'total_games': len(results)
                })
        
        # Sort by average rejections (lower is better)
        strategy_performance.sort(key=lambda x: x['avg_rejections'])
        
        print("\nStrategies Ranked by Rejection Count (Lower is Better):")
        print(f"{'Rank':<5} {'Strategy':<30} {'Avg Rejections':<15} {'Success Rate':<15} {'Efficiency':<10}")
        print("-" * 85)
        for i, perf in enumerate(strategy_performance, 1):
            print(f"{i:<5} {perf['name']:<30} {perf['avg_rejections']:<15.0f} "
                  f"{perf['quota_rate']:<14.1f}% {perf['efficiency']:<10.2f}")
        
        if strategy_performance:
            print(f"\n🏆 Best Strategy: {strategy_performance[0]['name']} "
                  f"with {strategy_performance[0]['avg_rejections']:.0f} avg rejections")

if __name__ == "__main__":
    main()
