"""
DynamicEfficiencyTracker Strategy - Meta-adaptive with real-time efficiency tracking
Dynamically tunes parameters based on rolling efficiency metrics to minimize rejections
"""

import random
import math
import json
import os
from datetime import datetime
from collections import deque
from strategies.base import AdmissionStrategy, StrategyMetadata


class DynamicEfficiencyTracker(AdmissionStrategy):
    """Meta-adaptive strategy that tracks efficiency and tunes parameters dynamically."""

    def _get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="DynamicEfficiencyTracker",
            version="1.0.0",
            author="AI Research",
            description="Meta-adaptive strategy with real-time efficiency tracking and parameter tuning to beat ~1077 rejections",
            category="experimental",
            min_performance_rank=3,
            tags=["adaptive", "meta", "efficiency-tracking", "self-tuning"]
        )

    def __init__(self):
        super().__init__()
        self.efficiency_window = 50
        self.learning_rate = 0.05
        self.target_efficiency = 0.65
        self.learned_params_path = 'strategies/meta/dynamic_efficiency_params.json'
        self.learned_params = self._load_learned_params()
        self.young_penalty_mult = self.learned_params.get('young_penalty_mult', 1.0)
        self.well_dressed_penalty_mult = self.learned_params.get('well_dressed_penalty_mult', 1.0)
        self.empirical_probs = self.learned_params.get('empirical_probs', 
                                                       {'young': 0.323, 'well_dressed': 0.323, 'both': 0.183})
        self.decision_history = deque(maxlen=self.efficiency_window)
        self.total_useful = 0
        self.total_processed = 0
        self.recent_efficiency = 0.0
        self.young_efficiency = 0.0
        self.well_dressed_efficiency = 0.0
        self.games_played = self.learned_params.get('games_played', 0)

    def initialize_game(self, game_config=None):
        super().initialize_game(game_config)
        self.decision_history.clear()
        self.total_useful = 0
        self.total_processed = 0
        self.recent_efficiency = 0.0
        self.young_efficiency = 0.0
        self.well_dressed_efficiency = 0.0
        # Keep learned parameters across games for continuous learning
        # Only reset if performance degrades significantly
        if self.games_played > 0 and self.games_played % 100 == 0:
            # Periodic reset to prevent overfitting
            self.young_penalty_mult = 1.0
            self.well_dressed_penalty_mult = 1.0
            self.empirical_probs = {'young': 0.323, 'well_dressed': 0.323, 'both': 0.183}

    def _is_feasible_after_admission(self, rem_w: int, rem_y: int, remaining_cap: int, add_w: int, add_y: int) -> bool:
        """Feasibility oracle from DualDeficitController (adapted)."""
        deficit_w = max(0, rem_w - add_w)
        deficit_y = max(0, rem_y - add_y)
        remaining_after = remaining_cap - 1
        if deficit_w == 0 and deficit_y == 0:
            return True
        if remaining_after <= 0:
            return deficit_w == 0 and deficit_y == 0
        p_young = self.empirical_probs['young']
        p_well_dressed = self.empirical_probs['well_dressed']
        feasible_w = self._binomial_tail_probability(remaining_after, p_well_dressed, deficit_w)
        feasible_y = self._binomial_tail_probability(remaining_after, p_young, deficit_y)
        return feasible_w and feasible_y

    def _binomial_tail_probability(self, n: int, p: float, k: int) -> bool:
        """Normal approximation for binomial tail."""
        if k <= 0:
            return True
        if n <= 0:
            return False
        mu = n * p
        variance = n * p * (1 - p)
        if variance < 1e-6:
            return k <= mu
        sigma = math.sqrt(variance)
        z = (k - 0.5 - mu) / sigma
        tail_prob = 0.5 * (1 - math.erf(z / math.sqrt(2)))
        return tail_prob >= 0.005  # oracle_delta

    def _update_efficiencies(self, attributes: dict, stats: dict, admitted: bool):
        """Update efficiency trackers post-decision."""
        w = 1 if attributes.get("well_dressed") else 0
        y = 1 if attributes.get("young") else 0
        useful_attrs = 0
        if admitted:
            if w and stats["quotas"]["well_dressed"]["needed"] > 0:
                useful_attrs += 1
            if y and stats["quotas"]["young"]["needed"] > 0:
                useful_attrs += 1
        self.decision_history.append({'attrs': (w, y), 'admitted': admitted, 'useful': useful_attrs})
        self.total_useful += useful_attrs
        self.total_processed += 1
        self.recent_efficiency = self.total_useful / self.total_processed if self.total_processed > 0 else 0.0

        # Attribute-specific efficiencies (rolling)
        young_useful = sum(d['useful'] for d in self.decision_history if d['attrs'][1] == 1 and d['admitted'])
        young_total = sum(1 for d in self.decision_history if d['attrs'][1] == 1)
        self.young_efficiency = young_useful / young_total if young_total > 0 else 0.0

        wd_useful = sum(d['useful'] for d in self.decision_history if d['attrs'][0] == 1 and d['admitted'])
        wd_total = sum(1 for d in self.decision_history if d['attrs'][0] == 1)
        self.well_dressed_efficiency = wd_useful / wd_total if wd_total > 0 else 0.0

        # Update empirical probs every window size
        if len(self.decision_history) == self.efficiency_window:
            total_y = sum(d['attrs'][1] for d in self.decision_history)
            total_w = sum(d['attrs'][0] for d in self.decision_history)
            total_both = sum(1 for d in self.decision_history if d['attrs'] == (1,1))
            n = len(self.decision_history)
            if n > 0:
                self.empirical_probs['young'] = total_y / n
                self.empirical_probs['well_dressed'] = total_w / n
                self.empirical_probs['both'] = total_both / n

        # Tune penalties with learning
        self.young_penalty_mult += self.learning_rate * (self.target_efficiency - self.young_efficiency)
        self.young_penalty_mult = max(0.5, min(2.0, self.young_penalty_mult))
        self.well_dressed_penalty_mult += self.learning_rate * (self.target_efficiency - self.well_dressed_efficiency)
        self.well_dressed_penalty_mult = max(0.5, min(2.0, self.well_dressed_penalty_mult))

    def make_decision(self, attributes: dict, stats: dict) -> bool:
        w = 1 if attributes.get("well_dressed") else 0
        y = 1 if attributes.get("young") else 0
        total_attrs = w + y

        # Extract stats safely
        try:
            rem_w = stats["quotas"]["well_dressed"]["needed"]
            rem_y = stats["quotas"]["young"]["needed"]
            admitted = stats["admitted"]
            target_capacity = stats["target_capacity"]
            remaining_capacity = target_capacity - admitted
        except KeyError:
            return total_attrs >= 1  # Fallback

        if remaining_capacity <= 0:
            return False

        progress = admitted / target_capacity
        
        # CRITICAL: Check if we're in quota danger and need to be more aggressive
        if remaining_capacity > 0:
            young_quota_ratio = rem_y / remaining_capacity if remaining_capacity > 0 else 0
            wd_quota_ratio = rem_w / remaining_capacity if remaining_capacity > 0 else 0
            
            # If quota ratios are high (running out of chances), be very aggressive
            if young_quota_ratio > 0.5 and y:
                return True  # Must admit young people when quota at risk
            if wd_quota_ratio > 0.5 and w:
                return True  # Must admit well-dressed when quota at risk
        
        # After quotas are met, be more liberal with admissions to reach 1000
        quotas_met = rem_w == 0 and rem_y == 0
        if quotas_met:
            # Once quotas are met, admit most people to fill to capacity
            if total_attrs == 2:
                return True  # Always admit duals
            elif total_attrs == 1:
                return True  # Admit singles to fill venue
            else:
                # Admit fillers with higher probability to reach 1000
                return random.random() < 0.7  # Increased from 0.3 to 0.7
        
        # Original logic for when quotas not yet met
        if total_attrs == 0:
            # Filler: low prob if efficiency low
            return random.random() < (0.05 if self.recent_efficiency > 0.5 else 0.02)
        if total_attrs == 2:
            return True  # Always duals

        # Early game: be more aggressive about quota collection
        if progress < 0.3:
            if self.recent_efficiency < 0.55 or total_attrs >= 1:
                admit = True  # Always admit singles or better in early game
            else:
                admit = False  # Only reject fillers early
        else:
            # RBCR-inspired base cost
            base_rejection_cost = total_attrs * (1.0 + progress * 1.5)
            future_supply = remaining_capacity * self.empirical_probs.get('young' if y else 'well_dressed', 0.323)
            shortage_w = max(0, rem_w - future_supply) * self.well_dressed_penalty_mult if w else 0
            shortage_y = max(0, rem_y - future_supply) * self.young_penalty_mult if y else 0
            total_cost = base_rejection_cost + (shortage_w + shortage_y) * 8

            # Dynamic threshold
            admission_threshold = 2.0 - (progress * 1.2)

            # Boost for lagging attribute
            eff_diff = abs(self.young_efficiency - self.well_dressed_efficiency)
            if eff_diff > 0.1:
                if self.young_efficiency < self.well_dressed_efficiency and y:
                    total_cost *= 1.2
                elif self.well_dressed_efficiency < self.young_efficiency and w:
                    total_cost *= 1.2

            # Feasibility check if risk high
            feasible = True
            if progress > 0.7 and max(rem_w / remaining_capacity, rem_y / remaining_capacity) > 0.4:
                feasible = self._is_feasible_after_admission(rem_w, rem_y, remaining_capacity, w, y)

            admit = total_cost > admission_threshold and feasible

        # Update trackers
        self._update_efficiencies(attributes, stats, admit)
        return admit

    def finalize_game(self, final_stats: dict):
        super().finalize_game(final_stats)
        # Log final efficiency to performance
        if hasattr(self.performance, 'avg_efficiency'):
            self.performance.avg_efficiency = self.recent_efficiency
        
        # Save learned parameters for next game
        self.games_played += 1
        self._save_learned_params()
    
    def _load_learned_params(self):
        """Load previously learned parameters from file."""
        try:
            if os.path.exists(self.learned_params_path):
                with open(self.learned_params_path, 'r') as f:
                    params = json.load(f)
                    # Validate loaded parameters
                    if 'young_penalty_mult' in params and 'well_dressed_penalty_mult' in params:
                        return params
        except Exception as e:
            print(f"Failed to load learned parameters: {e}")
        return {}
    
    def _save_learned_params(self):
        """Save current learned parameters to file for persistence."""
        try:
            os.makedirs(os.path.dirname(self.learned_params_path), exist_ok=True)
            params = {
                'young_penalty_mult': self.young_penalty_mult,
                'well_dressed_penalty_mult': self.well_dressed_penalty_mult,
                'empirical_probs': self.empirical_probs,
                'games_played': self.games_played,
                'last_efficiency': self.recent_efficiency,
                'last_updated': datetime.now().isoformat()
            }
            with open(self.learned_params_path, 'w') as f:
                json.dump(params, f, indent=2)
        except Exception as e:
            print(f"Failed to save learned parameters: {e}")
