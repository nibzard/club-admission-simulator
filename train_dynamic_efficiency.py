#!/usr/bin/env python3
"""
Optimal Training Script for DynamicEfficiencyTracker Strategy
Runs continuous learning with periodic evaluation and parameter tuning
"""

import requests
import json
import time
import os
import sys
from datetime import datetime
from typing import Dict, List

# Add strategies directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from strategies.experimental.dynamic_efficiency_tracker import DynamicEfficiencyTracker

API_BASE = "http://127.0.0.1:8000"
STRATEGY = "DynamicEfficiencyTracker"
PARAMS_FILE = "strategies/meta/dynamic_efficiency_params.json"
TRAINING_LOG = "training_log.json"

class DynamicEfficiencyTrainer:
    def __init__(self):
        self.training_history = []
        self.best_performance = float('inf')
        self.best_params = None
        self.strategy = DynamicEfficiencyTracker()
        self.load_training_history()
    
    def load_training_history(self):
        """Load previous training history if exists."""
        if os.path.exists(TRAINING_LOG):
            with open(TRAINING_LOG, 'r') as f:
                data = json.load(f)
                self.training_history = data.get('history', [])
                self.best_performance = data.get('best_performance', float('inf'))
                self.best_params = data.get('best_params', None)
                
                # Find actual best from history if available
                if self.training_history:
                    actual_best = min(game['rejections'] for game in self.training_history)
                    if actual_best < self.best_performance:
                        self.best_performance = actual_best
                        print(f"Found better score in history: {actual_best} rejections")
    
    def save_training_history(self):
        """Save training progress."""
        with open(TRAINING_LOG, 'w') as f:
            json.dump({
                'history': self.training_history[-1000:],  # Keep last 1000 games
                'best_performance': self.best_performance,
                'best_params': self.best_params,
                'last_updated': datetime.now().isoformat()
            }, f, indent=2)
    
    def run_game(self, game_num: int) -> Dict:
        """Run a single game and return results."""
        # Create game
        response = requests.post(f"{API_BASE}/game", 
                                json={"strategy_name": STRATEGY})
        game_data = response.json()
        game_id = game_data["game_id"]
        
        # Initialize strategy for new game
        self.strategy.initialize_game()
        
        # Track game state locally
        admitted_count = 0
        rejected_count = 0
        young_admitted = 0
        well_dressed_admitted = 0
        both_admitted = 0
        neither_admitted = 0
        
        while admitted_count < 1000:  # Game target
            # Get next person
            try:
                response = requests.post(f"{API_BASE}/game/{game_id}/person")
                if response.status_code == 400:
                    # Game over
                    break
                response.raise_for_status()
                person_data = response.json()
            except Exception as e:
                print(f"\nError getting person: {e}")
                break
            
            # The API returns person directly as attributes
            candidate = person_data.get("attributes", person_data)
            
            # Create stats object for strategy (matching expected format)
            stats = {
                'admitted': admitted_count,
                'rejected': rejected_count,
                'young_admitted': young_admitted,
                'well_dressed_admitted': well_dressed_admitted,
                'both_admitted': both_admitted,
                'neither_admitted': neither_admitted,
                'target_capacity': 1000,
                'quotas': {
                    'young': {
                        'needed': max(0, 600 - young_admitted),
                        'collected': young_admitted
                    },
                    'well_dressed': {
                        'needed': max(0, 600 - well_dressed_admitted),
                        'collected': well_dressed_admitted
                    }
                }
            }
            
            # Make decision using strategy
            admit = self.strategy.make_decision(candidate, stats)
            
            # Update local tracking
            if admit:
                admitted_count += 1
                if candidate.get('young', False):
                    young_admitted += 1
                if candidate.get('well_dressed', False):
                    well_dressed_admitted += 1
                if candidate.get('young', False) and candidate.get('well_dressed', False):
                    both_admitted += 1
                elif not candidate.get('young', False) and not candidate.get('well_dressed', False):
                    neither_admitted += 1
            else:
                rejected_count += 1
                
            # Check if we hit rejection limit (2000) - game would end
            if rejected_count >= 2000:
                print(f"\nGame ended due to rejection limit: {rejected_count} rejections")
                break
            
            # Submit decision with attributes for tracking
            response = requests.post(f"{API_BASE}/game/{game_id}/decision",
                                    json={"admit": admit, "attributes": candidate})
            if response.status_code == 400:
                # Game ended
                break
            decision_data = response.json()
        
        # Use our local tracking for final results (more reliable)
        people_processed = admitted_count + rejected_count
        total_desired = young_admitted + well_dressed_admitted
        efficiency = total_desired / people_processed if people_processed > 0 else 0
        
        return {
            'game_num': game_num,
            'rejections': rejected_count,
            'admitted': admitted_count,
            'efficiency': efficiency,
            'young_admitted': young_admitted,
            'well_dressed_admitted': well_dressed_admitted,
            'timestamp': datetime.now().isoformat()
        }
    
    def evaluate_performance(self, results: List[Dict]) -> Dict:
        """Calculate performance metrics from recent games."""
        if not results:
            return {}
        
        avg_rejections = sum(r['rejections'] for r in results) / len(results)
        avg_efficiency = sum(r.get('efficiency', 0) for r in results) / len(results)
        quota_success_rate = sum(1 for r in results 
                                if r['young_admitted'] >= 600 
                                and r['well_dressed_admitted'] >= 600) / len(results)
        
        return {
            'avg_rejections': avg_rejections,
            'avg_efficiency': avg_efficiency,
            'quota_success_rate': quota_success_rate,
            'games_evaluated': len(results)
        }
    
    def extract_current_params(self) -> Dict:
        """Extract current parameters from the strategy instance."""
        return {
            'young_penalty_mult': getattr(self.strategy, 'young_penalty_mult', 1.0),
            'well_dressed_penalty_mult': getattr(self.strategy, 'well_dressed_penalty_mult', 1.0),
            'empirical_probs': getattr(self.strategy, 'empirical_probs', {'young': 0.323, 'well_dressed': 0.323, 'both': 0.183}),
            'games_played': getattr(self.strategy, 'games_played', 0),
            'learning_rate': getattr(self.strategy, 'learning_rate', 0.05),
            'target_efficiency': getattr(self.strategy, 'target_efficiency', 0.65),
            'last_updated': datetime.now().isoformat()
        }

    def save_best_params(self, current_params: Dict):
        """Save the best parameters to file."""
        os.makedirs(os.path.dirname(PARAMS_FILE), exist_ok=True)
        with open(PARAMS_FILE, 'w') as f:
            json.dump(current_params, f, indent=2)
        print(f"✓ Best parameters saved to {PARAMS_FILE}")
    
    def adjust_hyperparameters(self, performance: Dict, batch_results: List[Dict] = None):
        """Adjust training hyperparameters based on performance."""
        # Get current strategy parameters
        current_params = self.extract_current_params()
        
        # Check if this batch contains a new best individual game
        best_game_in_batch = None
        if batch_results:
            best_game_in_batch = min(batch_results, key=lambda x: x['rejections'])
            best_rejection_count = best_game_in_batch['rejections']
            
            # Check if we found a new personal best
            if best_rejection_count < self.best_performance:
                self.best_performance = best_rejection_count
                self.best_params = current_params.copy()
                self.save_best_params(self.best_params)
                print(f"🎉 NEW BEST: {self.best_performance} rejections (Game {best_game_in_batch['game_num']})")
                return
        
        # Also check average performance for stability
        if performance['avg_rejections'] < self.best_performance:
            self.best_performance = performance['avg_rejections']
            self.best_params = current_params.copy() 
            self.save_best_params(self.best_params)
            print(f"🎉 NEW BEST AVG: {self.best_performance:.1f} rejections")
        
        # Adaptive learning rate based on progress
        current_games = current_params.get('games_played', 0)
        if current_games > 0 and current_games % 50 == 0:
            new_lr = max(0.01, 0.05 * (0.95 ** (current_games // 50)))
            self.strategy.learning_rate = new_lr
            print(f"📉 Learning rate adjusted to {new_lr:.4f}")
    
    def train(self, num_epochs: int = 10, games_per_epoch: int = 20):
        """
        Run training loop with periodic evaluation.
        
        Args:
            num_epochs: Number of training epochs
            games_per_epoch: Games to run per epoch before evaluation
        """
        print(f"Starting training for {STRATEGY}")
        print(f"Running {num_epochs} epochs with {games_per_epoch} games each")
        print(f"Total games: {num_epochs * games_per_epoch}")
        
        for epoch in range(num_epochs):
            print(f"\n--- Epoch {epoch + 1}/{num_epochs} ---")
            epoch_results = []
            
            # Run games for this epoch
            for game_num in range(games_per_epoch):
                total_game_num = epoch * games_per_epoch + game_num + 1
                print(f"Running game {game_num + 1}/{games_per_epoch} (Total: {total_game_num})", end='\r')
                
                result = self.run_game(total_game_num)
                epoch_results.append(result)
                self.training_history.append(result)
                
                # Brief pause to not overwhelm the server
                time.sleep(0.1)
            
            # Evaluate epoch performance
            performance = self.evaluate_performance(epoch_results)
            print(f"\nEpoch {epoch + 1} Performance:")
            print(f"  Avg Rejections: {performance['avg_rejections']:.1f}")
            print(f"  Avg Efficiency: {performance['avg_efficiency']:.3f}")
            print(f"  Quota Success Rate: {performance['quota_success_rate']:.1%}")
            
            # Adjust hyperparameters based on performance
            self.adjust_hyperparameters(performance)
            
            # Save progress
            self.save_training_history()
            
            # Early stopping if perfect performance
            if performance['avg_rejections'] < 1070 and performance['quota_success_rate'] == 1.0:
                print(f"\nExcellent performance achieved! Stopping early.")
                break
        
        print(f"\n--- Training Complete ---")
        if self.best_performance == float('inf'):
            print(f"No training completed successfully")
        else:
            print(f"🏆 Best Performance: {self.best_performance} rejections")
            if self.best_params:
                print(f"✅ Best parameters saved to {PARAMS_FILE}")
            else:
                print(f"⚠️  No parameters were saved")
    
    def continuous_train(self, target_games: int = 1000):
        """
        Continuous training mode that runs until target performance or game count.
        
        Args:
            target_games: Total number of games to run
        """
        print(f"Starting continuous training for {target_games} games")
        if self.best_performance == float('inf'):
            print(f"Current best: No previous training data")
        else:
            print(f"Current best: {self.best_performance} rejections")
        
        batch_size = min(10, target_games)
        num_batches = (target_games + batch_size - 1) // batch_size  # Ceiling division
        
        for batch in range(num_batches):
            batch_results = []
            print(f"\nBatch {batch + 1}/{num_batches}")
            
            # Calculate actual games in this batch (handle last batch)
            games_in_batch = min(batch_size, target_games - batch * batch_size)
            
            for i in range(games_in_batch):
                game_num = batch * batch_size + i + 1
                print(f"Game {game_num}/{target_games}", end='\r')
                
                result = self.run_game(game_num)
                batch_results.append(result)
                self.training_history.append(result)
                time.sleep(0.05)  # Small delay
            
            # Evaluate batch
            performance = self.evaluate_performance(batch_results)
            best_in_batch = min(r['rejections'] for r in batch_results)
            print(f"\nBatch Performance: {performance['avg_rejections']:.1f} avg, {best_in_batch} best")
            
            # Rolling average of last 50 games
            if len(self.training_history) >= 50:
                recent_perf = self.evaluate_performance(self.training_history[-50:])
                recent_best = min(r['rejections'] for r in self.training_history[-50:])
                print(f"Last 50 games: {recent_perf['avg_rejections']:.1f} avg, {recent_best} best")
            
            self.adjust_hyperparameters(performance, batch_results)
            self.save_training_history()
            
            # Stop if excellent individual game performance achieved  
            if self.best_performance < 900:  # Individual game target
                print(f"\n🏆 EXCELLENT PERFORMANCE ACHIEVED!")
                print(f"Best individual game: {self.best_performance} rejections")
                break
            elif performance['avg_rejections'] < 1000:  # Average target
                print(f"\n🎯 GOOD AVERAGE PERFORMANCE ACHIEVED!")
                print(f"Batch average: {performance['avg_rejections']:.1f} rejections")
                break


def main():
    """Main training entry point."""
    import argparse
    parser = argparse.ArgumentParser(description='Train DynamicEfficiencyTracker Strategy')
    parser.add_argument('--mode', choices=['epoch', 'continuous'], default='epoch',
                       help='Training mode: epoch-based or continuous')
    parser.add_argument('--epochs', type=int, default=10,
                       help='Number of epochs for epoch mode')
    parser.add_argument('--games-per-epoch', type=int, default=20,
                       help='Games per epoch in epoch mode')
    parser.add_argument('--target-games', type=int, default=1000,
                       help='Total games for continuous mode')
    parser.add_argument('--reset', action='store_true',
                       help='Reset learned parameters before training')
    
    args = parser.parse_args()
    
    # Check if server is running
    try:
        response = requests.get(f"{API_BASE}/leaderboard")
        if response.status_code != 200:
            print("Error: Server not responding properly")
            return
    except requests.exceptions.ConnectionError:
        print("Error: Cannot connect to server at", API_BASE)
        print("Please start the server with: uvicorn main:app --host 127.0.0.1 --port 8000")
        return
    
    # Reset parameters if requested
    if args.reset and os.path.exists(PARAMS_FILE):
        os.remove(PARAMS_FILE)
        print("Reset learned parameters")
    
    # Create trainer and run training
    trainer = DynamicEfficiencyTrainer()
    
    if args.mode == 'epoch':
        trainer.train(num_epochs=args.epochs, games_per_epoch=args.games_per_epoch)
    else:
        trainer.continuous_train(target_games=args.target_games)
    
    print(f"\n🎯 TRAINING SUMMARY:")
    if trainer.best_performance == float('inf'):
        print(f"❌ No successful games completed")  
    else:
        print(f"🏆 Best Performance: {trainer.best_performance} rejections")
        print(f"📊 Total Games Played: {len(trainer.training_history)}")
        if trainer.best_params:
            print(f"✅ Best parameters saved to: {PARAMS_FILE}")
        else:
            print(f"⚠️  No parameters saved")
    print(f"📝 Training history saved to: {TRAINING_LOG}")


if __name__ == "__main__":
    main()