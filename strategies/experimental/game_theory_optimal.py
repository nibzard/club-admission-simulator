"""
GameTheoryOptimal Strategy - Advanced game-theoretic approach
Combines primal-dual online algorithm with stochastic approximation and regret minimization for 2D covering problem.
Always admits duals. For singles, uses dual prices (lambdas) updated via subgradient descent on projected shortages.
Incorporates feasibility oracle using normal approximation of binomial tails. PI controller for filler acceptance to maintain optimal rejection rate.
Empirically adapts probabilities. Phases: early exploration, mid exploitation, late exploitation with safety.
"""

from strategies.base import AdmissionStrategy, StrategyMetadata
from typing import Dict, Any
import math
import random
import json
import os
from datetime import datetime

class GameTheoryOptimal(AdmissionStrategy):
    """Game-theoretic optimal strategy for 2D quota covering: Primal-dual with regret min, feasibility oracle, and PI control."""
    
    def __init__(self):
        super().__init__()
        self.lambda_y = 0.0  # Dual price for young quota
        self.lambda_w = 0.0  # Dual price for well_dressed quota
        self.eta = 0.05      # Learning rate for dual updates
        self.decay = 0.995   # Decay for eta
        self.resolve_every = 50  # Recompute duals every N decisions
        self.since_resolve = 0
        self.p_young = 0.5
        self.p_wd = 0.5
        self.p_both = 0.25
        self.total_seen = 0
        self.seen_young = 0
        self.seen_wd = 0
        self.seen_duals = 0
        self.initial_quota = 600
        self.duals_path = 'strategies/meta/gt_duals.json'
        self.duals_data = self._load_duals()
        # PI controller for filler
        self.acc_int_err = 0.0
        self.pi_kp = 0.9
        self.pi_ki = 0.12
        self.filler_base = 0.02
        self.filler_max = 0.14
        # Acceptance rate floors by phase
        self.rate_floor_early = 0.58
        self.rate_floor_mid = 0.56
        self.rate_floor_late = 0.545
        self.rate_cut_early = 0.40
        self.rate_cut_mid = 0.70
        # Feasibility
        self.oracle_delta = 0.012
        # Phases
        self.early_phase = 0.3
        self.mid_phase = 0.7
    
    def _get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="GameTheoryOptimal",
            version="1.0.0",
            author="Crush AI",
            description="Primal-dual online algorithm with stochastic regret minimization, feasibility oracle, and PI-controlled filler for minimal rejections (~1050 target).",
            category="experimental",
            min_performance_rank=1,
            tags=["game-theory", "primal-dual", "regret-min", "feasibility", "pi-control", "stochastic"]
        )
    
    def _load_duals(self):
        try:
            if os.path.exists(self.duals_path):
                with open(self.duals_path, 'r') as f:
                    data = json.load(f)
                    return data.get('default', {'lambda_y': 0.0, 'lambda_w': 0.0, 'eta': self.eta})
        except Exception:
            pass
        return {'lambda_y': 0.0, 'lambda_w': 0.0, 'eta': self.eta}
    
    def _save_duals(self):
        try:
            os.makedirs(os.path.dirname(self.duals_path), exist_ok=True)
            self.duals_data['last_updated'] = datetime.now().isoformat()
            with open(self.duals_path, 'w') as f:
                json.dump(self.duals_data, f, indent=2)
        except Exception:
            pass
    
    def _recompute_duals(self, stats: Dict[str, Any]):
        """Update dual prices using subgradient descent on projected shortages."""
        rem_y = stats["quotas"]["young"]["needed"]
        rem_w = stats["quotas"]["well_dressed"]["needed"]
        admitted = stats["admitted"]
        target = stats["target_capacity"]
        remaining = max(1, target - admitted)
        
        # Projected shortages using empirical probs
        proj_y = self.p_young * remaining
        proj_w = self.p_wd * remaining
        shortage_y = max(0, rem_y - proj_y)
        shortage_w = max(0, rem_w - proj_w)
        
        # Subgradient update
        grad_y = shortage_y / self.initial_quota
        grad_w = shortage_w / self.initial_quota
        self.lambda_y = max(0.0, self.lambda_y + self.eta * grad_y)
        self.lambda_w = max(0.0, self.lambda_w + self.eta * grad_w)
        
        # Bound duals
        self.lambda_y = min(10.0, self.lambda_y)
        self.lambda_w = min(10.0, self.lambda_w)
        
        self.since_resolve = 0
    
    def _feasible_after(self, stats: Dict[str, Any], add_y: int = 0, add_w: int = 0) -> bool:
        """Feasibility oracle: Normal approx of binomial tail P(Bin(n,p) >= k) <= delta."""
        rem_y = stats["quotas"]["young"]["needed"] - add_y
        rem_w = stats["quotas"]["well_dressed"]["needed"] - add_w
        remaining = max(0, stats["target_capacity"] - stats["admitted"] - 1)
        
        if rem_y <= 0 and rem_w <= 0:
            return True
        if remaining <= 0:
            return rem_y <= 0 and rem_w <= 0
        
        # Tail prob for young
        mu_y = remaining * self.p_young
        sigma_y = math.sqrt(remaining * self.p_young * (1 - self.p_young))
        if sigma_y > 0:
            z_y = (rem_y - 0.5 - mu_y) / sigma_y
            tail_y = 0.5 * (1 - math.erf(z_y / math.sqrt(2)))
        else:
            tail_y = 0 if rem_y <= mu_y else 1
        
        # Tail prob for well_dressed
        mu_w = remaining * self.p_wd
        sigma_w = math.sqrt(remaining * self.p_wd * (1 - self.p_wd))
        if sigma_w > 0:
            z_w = (rem_w - 0.5 - mu_w) / sigma_w
            tail_w = 0.5 * (1 - math.erf(z_w / math.sqrt(2)))
        else:
            tail_w = 0 if rem_w <= mu_w else 1
        
        return tail_y <= self.oracle_delta and tail_w <= self.oracle_delta
    
    def make_decision(self, attributes: Dict[str, Any], stats: Dict[str, Any]) -> bool:
        y = 1 if attributes.get("young", False) else 0
        w = 1 if attributes.get("well_dressed", False) else 0
        total_attrs = y + w
        
        self.total_seen += 1
        self.seen_young += y
        self.seen_wd += w
        self.seen_duals += 1 if total_attrs == 2 else 0
        
        # Update empirical probs if enough data
        if self.total_seen > 10:
            self.p_young = self.seen_young / self.total_seen
            self.p_wd = self.seen_wd / self.total_seen
            self.p_both = self.seen_duals / self.total_seen
        
        admitted = stats["admitted"]
        target = stats["target_capacity"]
        progress = admitted / target if target > 0 else 0
        remaining = target - admitted
        rem_y = stats["quotas"]["young"]["needed"]
        rem_w = stats["quotas"]["well_dressed"]["needed"]
        
        if remaining <= 0:
            return False
        
        # Phase determination
        if progress < self.early_phase:
            phase = "early"
            rate_floor = self.rate_floor_early
        elif progress < self.mid_phase:
            phase = "mid"
            rate_floor = self.rate_floor_mid
        else:
            phase = "late"
            rate_floor = self.rate_floor_late
        
        # Recompute duals periodically
        self.since_resolve += 1
        if self.since_resolve >= self.resolve_every:
            self._recompute_duals(stats)
        
        # Filler (00): PI-controlled acceptance if feasible
        if total_attrs == 0:
            total_decisions = admitted + (self.total_seen - admitted)  # Approx rejected
            acc_rate = admitted / max(1, total_decisions)
            err = rate_floor - acc_rate
            self.acc_int_err = max(-0.5, min(0.5, self.acc_int_err + err))
            p_filler = self.filler_base + self.pi_kp * err + self.pi_ki * self.acc_int_err
            p_filler = max(0.0, min(self.filler_max, p_filler))
            if p_filler > 0 and self._feasible_after(stats, 0, 0):
                return random.random() < p_filler
            return False
        
        # Always admit duals (11)
        if total_attrs == 2:
            return True
        
        # Basic feasibility check for singles
        if not self._feasible_after(stats, y, w):
            return False
        
        # Singles: Game-theoretic decision using dual prices and urgency
        # In early phase: More exploratory, admit if helps balance or dual price high
        if phase == "early":
            if (y and rem_y > rem_w) or (w and rem_w > rem_y):
                return True
            # Admit with prob based on projected value
            proj_value = (y * self.lambda_y + w * self.lambda_w) / max(self.lambda_y, self.lambda_w, 1e-6)
            return random.random() < min(0.8, proj_value * 0.5 + 0.3)
        
        # Mid/late: Exploit - admit if reduces max dual price or urgent
        urgency_y = rem_y / max(remaining, 1)
        urgency_w = rem_w / max(remaining, 1)
        dual_diff = abs(self.lambda_y - self.lambda_w)
        
        if y and not w:  # Young only
            if rem_y == 0:
                # Surplus: low prob if rate low
                p_surplus = 0.1 if err > 0 else 0.01
                return random.random() < p_surplus
            value_y = self.lambda_y * urgency_y
            threshold = self.lambda_w * 0.8 if dual_diff > 0.1 else self.lambda_w
            return value_y > threshold or urgency_y > 0.6
        
        if w and not y:  # WD only
            if rem_w == 0:
                p_surplus = 0.1 if err > 0 else 0.01
                return random.random() < p_surplus
            value_w = self.lambda_w * urgency_w
            threshold = self.lambda_y * 0.8 if dual_diff > 0.1 else self.lambda_y
            return value_w > threshold or urgency_w > 0.6
        
        return False  # Should not reach here for singles
    
    def finalize_game(self, final_stats: Dict[str, Any]):
        super().finalize_game(final_stats)
        # Update duals data for next games
        try:
            rem_y_final = final_stats.get("quotas", {}).get("young", {}).get("needed", 0)
            rem_w_final = final_stats.get("quotas", {}).get("well_dressed", {}).get("needed", 0)
            err_y = max(0, self.initial_quota - (self.initial_quota - rem_y_final))
            err_w = max(0, self.initial_quota - (self.initial_quota - rem_w_final))
            self.duals_data['lambda_y'] = max(0.0, self.duals_data.get('lambda_y', 0.0) + self.duals_data.get('eta', self.eta) * (err_y / self.initial_quota))
            self.duals_data['lambda_w'] = max(0.0, self.duals_data.get('lambda_w', 0.0) + self.duals_data.get('eta', self.eta) * (err_w / self.initial_quota))
            self.duals_data['eta'] = max(0.001, self.duals_data.get('eta', self.eta) * self.decay)
            self._save_duals()
        except Exception:
            pass