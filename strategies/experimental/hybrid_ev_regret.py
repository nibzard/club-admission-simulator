from strategies.base import AdmissionStrategy, StrategyMetadata
from typing import Dict, Any
import math


class HybridEVRegret(AdmissionStrategy):
    """Hybrid EV-Regret strategy using binomial approximation with variance awareness and correlation adjustment."""

    def _get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="HybridEVRegret",
            version="1.0.0",
            author="Crush",
            description="Hybrid EV-Regret model: Compute EV of admit/reject using binomial approximation for future attributes (variance-aware, correlation cov=0.183). Regret minimization with phases and adaptive probabilities.",
            category="experimental",
            min_performance_rank=5,
            tags=["hybrid", "ev-regret", "advanced", "correlation"]
        )

    def initialize_game(self, game_config=None):
        super().initialize_game(game_config)
        self.p_young = 0.5
        self.p_wd = 0.5
        self.cov = 0.183
        self.total_seen = 0
        self.seen_young = 0
        self.seen_wd = 0
        self.seen_duals = 0
        self.initial_quota = 600

    def _expected_rejects(self, rem_y: int, rem_w: int, remaining: int) -> float:
        if remaining <= 0:
            return max(rem_y, rem_w) * 10.0
        if rem_y <= 0 and rem_w <= 0:
            return 0.0

        mu_y = remaining * self.p_young
        sigma_y = math.sqrt(remaining * self.p_young * (1 - self.p_young))
        cons_y = max(0, mu_y - sigma_y)
        shortage_y = max(0, rem_y - cons_y)
        add_y = shortage_y / self.p_young if self.p_young > 0 else 0

        mu_w = remaining * self.p_wd
        sigma_w = math.sqrt(remaining * self.p_wd * (1 - self.p_wd))
        cons_w = max(0, mu_w - sigma_w)
        shortage_w = max(0, rem_w - cons_w)
        add_w = shortage_w / self.p_wd if self.p_wd > 0 else 0

        base = max(add_y, add_w)
        rho = self.cov / (math.sqrt(self.p_young * (1 - self.p_young)) * math.sqrt(self.p_wd * (1 - self.p_wd))) if (self.p_young * (1 - self.p_young) * self.p_wd * (1 - self.p_wd)) > 0 else 0
        corr_adjust = base * (self.cov / 0.25)
        return base + corr_adjust

    def make_decision(self, attributes: Dict[str, Any], stats: Dict[str, Any]) -> bool:
        w = 1 if attributes.get("well_dressed", False) else 0
        y = 1 if attributes.get("young", False) else 0

        self.total_seen += 1
        self.seen_young += y
        self.seen_wd += w
        self.seen_duals += 1 if w + y == 2 else 0

        self.current_game_stats["total_seen"] = self.total_seen
        self.current_game_stats["seen_young"] = self.seen_young
        self.current_game_stats["seen_wd"] = self.seen_wd
        self.current_game_stats["seen_duals"] = self.seen_duals

        if self.total_seen > 10:
            self.p_young = self.seen_young / self.total_seen
            self.p_wd = self.seen_wd / self.total_seen
            empirical_both = self.seen_duals / self.total_seen
            self.cov = max(0, empirical_both - self.p_young * self.p_wd)

        admitted = stats["admitted"]
        target_capacity = stats["target_capacity"]
        progress = admitted / target_capacity if target_capacity > 0 else 0
        remaining_capacity = target_capacity - admitted
        rem_w = stats["quotas"]["well_dressed"]["needed"]
        rem_y = stats["quotas"]["young"]["needed"]

        if remaining_capacity <= 0:
            return False
            
        # CRITICAL: After quotas are met, fill venue to full capacity
        if rem_w == 0 and rem_y == 0:
            return True

        if (w + y) == 0:
            return False

        if max(rem_w - w, rem_y - y) > remaining_capacity - 1:
            return False

        if w + y == 2:
            return True

        progress_penalty = 1 + progress * 2

        rem_y_ad = max(0, rem_y - y)
        rem_w_ad = max(0, rem_w - w)
        remaining_ad = max(0, remaining_capacity - 1)
        ev_admit = self._expected_rejects(rem_y_ad, rem_w_ad, remaining_ad)

        ev_reject = 1 + self._expected_rejects(rem_y, rem_w, remaining_capacity)

        regret = abs(ev_admit - ev_reject) * progress_penalty

        if progress < 0.15:
            imbalance = abs(rem_y - rem_w) / (rem_y + rem_w + 1e-9)
            helps_imbalance = (y == 1 and rem_y > rem_w) or (w == 1 and rem_w > rem_w)
            return imbalance > 0.4 and helps_imbalance

        elif progress < 0.85:
            delta = ev_reject - ev_admit
            return ev_admit < ev_reject and (delta * progress_penalty > 0.5)

        else:
            admitted_y = self.initial_quota - rem_y
            admitted_w = self.initial_quota - rem_w
            projected_y = admitted_y + remaining_capacity * self.p_young
            projected_w = admitted_w + remaining_capacity * self.p_wd

            lag_y = max(0, self.initial_quota - projected_y) / self.initial_quota
            lag_w = max(0, self.initial_quota - projected_w) / self.initial_quota

            boost = 1.0
            if y == 1 and lag_y > 0.2:
                boost *= 0.7
            if w == 1 and lag_w > 0.2:
                boost *= 0.7

            ev_admit_boosted = ev_admit * boost

            projected_quota_y = projected_y / self.initial_quota
            projected_quota_w = projected_w / self.initial_quota

            if projected_quota_y < 0.95 or projected_quota_w < 0.95:
                return ev_admit_boosted < ev_reject
            else:
                return ev_admit_boosted < ev_reject
