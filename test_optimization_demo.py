#!/usr/bin/env python3
"""
Quick demo of the parameter optimization framework
Tests optimization without needing the full server setup
"""

import sys
import random
from typing import Dict, Any
from strategies.experimental.rbcr_improved import RBCRImproved
from strategies.meta.parameter_optimization import (
    OptimizationEngine,
    ParameterStorage,
    RandomSearchOptimizer
)


def simulate_game_performance(strategy_instance, num_simulations: int = 3) -> float:
    """
    Simulate strategy performance without needing full server.
    Returns average rejection count estimate.
    """
    total_score = 0
    
    for _ in range(num_simulations):
        # Simulate random game conditions
        rejections = 0
        admits = 0
        young_admitted = 0
        well_dressed_admitted = 0
        
        # Initialize strategy
        strategy_instance.initialize_game()
        
        # Simulate candidates until we reach 1000 admits or run out of capacity
        processed = 0
        target_capacity = 1000
        
        while admits < target_capacity and processed < 2500:  # Max candidates
            processed += 1
            
            # Generate random candidate
            young = random.random() < 0.323
            well_dressed = random.random() < 0.323
            
            attributes = {
                "young": young,
                "well_dressed": well_dressed
            }
            
            # Current game stats
            young_needed = max(0, 600 - young_admitted)
            wd_needed = max(0, 600 - well_dressed_admitted)
            
            stats = {
                "admitted": admits,
                "target_capacity": target_capacity,
                "quotas": {
                    "young": {"needed": young_needed},
                    "well_dressed": {"needed": wd_needed}
                }
            }
            
            # Make decision
            decision = strategy_instance.make_decision(attributes, stats)
            
            if decision and admits < target_capacity:
                admits += 1
                if young:
                    young_admitted += 1
                if well_dressed:
                    well_dressed_admitted += 1
            else:
                rejections += 1
        
        # Finalize strategy
        final_stats = {
            "completed": admits == target_capacity,
            "quotas_met": young_admitted >= 600 and well_dressed_admitted >= 600,
            "rejected": rejections,
            "efficiency": admits / processed if processed > 0 else 0
        }
        strategy_instance.finalize_game(final_stats)
        
        total_score += rejections
    
    return total_score / num_simulations


def main():
    print("🚀 Parameter Optimization Framework Demo")
    print("=" * 50)
    
    # Test 1: Show current default performance
    print("\n📊 Testing default RBCRImproved performance...")
    default_strategy = RBCRImproved()
    default_score = simulate_game_performance(default_strategy, 3)
    print(f"Default parameters score: {default_score:.1f} rejections")
    print(f"Default parameters: progress_multiplier={default_strategy.progress_multiplier}, "
          f"shortage_penalty_mult={default_strategy.shortage_penalty_mult}")
    
    # Test 2: Manual parameter optimization
    print("\n🔧 Running parameter optimization...")
    
    def evaluation_function(strategy_instance) -> float:
        return simulate_game_performance(strategy_instance, 2)  # Fewer sims for speed
    
    optimizer = OptimizationEngine()
    
    try:
        result = optimizer.optimize_strategy(
            strategy_class=RBCRImproved,
            parameter_definitions=RBCRImproved().get_tunable_parameters(),
            evaluation_function=evaluation_function,
            optimizer_type="random",
            max_evaluations=10,  # Small number for demo
            target_score=None
        )
        
        print(f"\n✅ Optimization Complete!")
        print(f"Best score: {result.best_score:.1f} rejections")
        print(f"Improvement: {default_score - result.best_score:.1f} fewer rejections")
        print(f"Best parameters: {result.best_params}")
        print(f"Total evaluations: {result.total_evaluations}")
        
    except Exception as e:
        print(f"❌ Optimization failed: {e}")
        return
    
    # Test 3: Show parameter persistence
    print("\n💾 Testing parameter persistence...")
    
    # Create new strategy instance - should auto-load optimized params
    optimized_strategy = RBCRImproved()
    print(f"New strategy auto-loaded parameters:")
    print(f"  progress_multiplier: {optimized_strategy.progress_multiplier}")
    print(f"  shortage_penalty_mult: {optimized_strategy.shortage_penalty_mult}")
    
    # Test performance with optimized parameters
    optimized_score = simulate_game_performance(optimized_strategy, 3)
    print(f"Optimized strategy score: {optimized_score:.1f} rejections")
    
    print(f"\n📈 Summary:")
    print(f"  Default score: {default_score:.1f} rejections")
    print(f"  Optimized score: {optimized_score:.1f} rejections") 
    print(f"  Improvement: {default_score - optimized_score:.1f} fewer rejections")
    print(f"  Parameters automatically saved and loaded! 🎯")


if __name__ == "__main__":
    main()