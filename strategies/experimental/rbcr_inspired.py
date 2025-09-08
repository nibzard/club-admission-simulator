from strategies.base import AdmissionStrategy, StrategyMetadata
from typing import Dict, Any
import math
import json
import os


class RBCRInspired(AdmissionStrategy):
    """Re-solving Bid-Price with Confidence Reserves (RBCR) inspired strategy."""

    def _get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="RBCRInspired",
            version="1.0.0",
            author="Crush",
            description="RBCR-inspired: Recompute dual-like urgency weights every 50 arrivals. Always accept duals; accept singles reducing larger urgency. Small filler for acceptance rate floor with feasibility check.",
            category="experimental",
            min_performance_rank=5,
            tags=["rbcr", "dual-urgency", "feasibility", "pi-controller"]
        )

    def __init__(self):
        super().__init__()
        self.since_resolve = 0
        self.lambda_y = 0.0
        self.lambda_w = 0.0
        self.acc_int_err = 0.0
        self.duals_path = 'strategies/meta/rbcr_duals.json'
        self.duals = self._load_duals()
        self.resolve_every = 50
        self.rate_floor_early = 0.575
        self.rate_floor_mid = 0.56
        self.rate_floor_late = 0.545
        self.rate_cut_early = 0.40
        self.rate_cut_mid = 0.70
        self.filler_base = 0.02
        self.filler_max = 0.14
        self.pi_kp = 0.9
        self.pi_ki = 0.12
        self.oracle_delta = 0.012
        self.dual_eta = 0.05
        self.dual_decay = 0.995

    def _load_duals(self):
        try:
            if os.path.exists(self.duals_path):
                with open(self.duals_path, 'r') as f:
                    return json.load(f)
        except Exception:
            pass
        return {}

    def _recompute_duals(self, stats: Dict[str, Any]):
        # Assume scenario is fixed or use default
        key = "default_scenario"
        p_y = 0.5  # Default or from stats if available
        p_w = 0.5
        req_y = 600
        req_w = 600
        cy = req_y - stats["quotas"]["young"]["needed"]
        cw = req_w - stats["quotas"]["well_dressed"]["needed"]
        dy = max(0, req_y - cy)
        dw = max(0, req_w - cw)
        s = max(1, stats["target_capacity"] - stats["admitted"])
        qy = max(1e-6, p_y)
        qw = max(1e-6, p_w)
        lam_y0 = float(self.duals.get(key, {}).get('lambda_y', 0.0))
        lam_w0 = float(self.duals.get(key, {}).get('lambda_w', 0.0))
        self.lambda_y = max(lam_y0, min(10.0, dy / (s * qy)))
        self.lambda_w = max(lam_w0, min(10.0, dw / (s * qw)))
        self.since_resolve = 0

    def _feasible_after(self, stats: Dict[str, Any], accept_y: bool, accept_w: bool) -> bool:
        rem_y = stats["quotas"]["young"]["needed"]
        rem_w = stats["quotas"]["well_dressed"]["needed"]
        cy = 600 - rem_y + (1 if accept_y else 0)
        cw = 600 - rem_w + (1 if accept_w else 0)
        dy = max(0, 600 - cy)
        dw = max(0, 600 - cw)
        s = max(0, stats["target_capacity"] - (stats["admitted"] + 1))
        if dy == 0 and dw == 0:
            return True
        if s <= 0:
            return False
        p_y = 0.5
        p_w = 0.5
        return (self._binom_tail_ge(s, p_y, dy) and self._binom_tail_ge(s, p_w, dw))

    def _binom_tail_ge(self, n: int, p: float, k: int) -> bool:
        if k <= 0:
            return True
        if n <= 0:
            return False
        mu = n * p
        var = n * p * (1 - p)
        if var < 1e-6:
            return k <= mu
        sigma = math.sqrt(var)
        z = (k - 0.5 - mu) / sigma
        tail = 0.5 * (1 - math.erf(z / math.sqrt(2)))
        return tail <= self.oracle_delta

    def make_decision(self, attributes: dict, stats: dict) -> bool:
        y = 1 if attributes.get("young", False) else 0
        w = 1 if attributes.get("well_dressed", False) else 0

        if y + w == 0:
            # Filler logic
            total_dec = max(1, stats["admitted"] + stats["rejected"] if "rejected" in stats else stats["admitted"])
            acc_rate = stats["admitted"] / total_dec
            cr = stats["admitted"] / stats["target_capacity"]
            floor_r = self.rate_floor_early if cr < self.rate_cut_early else (self.rate_floor_mid if cr < self.rate_cut_mid else self.rate_floor_late)
            err = floor_r - acc_rate
            self.acc_int_err = max(-0.5, min(0.5, self.acc_int_err + err))
            p = self.filler_base + self.pi_kp * err + self.pi_ki * self.acc_int_err
            p = max(0.0, min(self.filler_max, p))
            if p <= 0.0:
                return False
            progress = stats["admitted"] / stats["target_capacity"]
            min_prog = progress  # Simplified
            if err > 0.0 or min_prog < 0.90 or self._feasible_after(stats, False, False):
                return random.random() < p
            return False

        self.since_resolve += 1
        if self.since_resolve >= self.resolve_every:
            self._recompute_duals(stats)

        remaining_capacity = stats["target_capacity"] - stats["admitted"]
        if remaining_capacity <= 0:
            return False

        rem_y = stats["quotas"]["young"]["needed"]
        rem_w = stats["quotas"]["well_dressed"]["needed"]
        
        # CRITICAL: After quotas are met, fill venue to full capacity
        if rem_w == 0 and rem_y == 0:
            return True

        if y + w == 2:
            return True
        shortage_y = max(0, rem_y)
        shortage_w = max(0, rem_w)

        is_y = y == 1
        is_w = w == 1

        if is_y and shortage_y > 0:
            return True
        if is_w and shortage_w > 0:
            return True

        if is_y and (self.lambda_y >= self.lambda_w):
            return True
        if is_w and (self.lambda_w > self.lambda_y):
            return True

        if err > 0.0 or self._feasible_after(stats, is_y, is_w):  # err from filler logic, reuse
            return random.random() < 0.35
        return False

    def finalize_game(self, final_stats: Dict[str, Any]):
        super().finalize_game(final_stats)
        try:
            key = "default_scenario"
            ca_y = 600 - final_stats.get("quotas", {}).get("young", {}).get("needed", 0)
            ca_w = 600 - final_stats.get("quotas", {}).get("well_dressed", {}).get("needed", 0)
            err_y = max(0, 600 - ca_y)
            err_w = max(0, 600 - ca_w)
            prev = self.duals.get(key, {'lambda_y': 0.0, 'lambda_w': 0.0, 'eta': self.dual_eta})
            lam_y = max(0.0, float(prev['lambda_y']) + prev.get('eta', self.dual_eta) * err_y / 600.0)
            lam_w = max(0.0, float(prev['lambda_w']) + prev.get('eta', self.dual_eta) * err_w / 600.0)
            new_eta = max(0.001, prev.get('eta', self.dual_eta) * self.dual_decay)
            self.duals[key] = {'lambda_y': lam_y, 'lambda_w': lam_w, 'eta': new_eta}
            os.makedirs(os.path.dirname(self.duals_path), exist_ok=True)
            with open(self.duals_path, 'w') as f:
                json.dump(self.duals, f, indent=2)
        except Exception:
            pass
