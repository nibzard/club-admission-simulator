
from abc import ABC, abstractmethod
from config import Config

class AdmissionStrategy(ABC):
    """Abstract base class for all admission strategies."""
    def __init__(self):
        self.name = self.__class__.__name__

    @abstractmethod
    def make_decision(self, attributes: dict, stats: dict) -> bool:
        """
        Decides whether to admit a person.

        Args:
            attributes: A dictionary of the person's attributes (e.g., {'young': True, 'well_dressed': False}).
            stats: A dictionary of the current game state.

        Returns:
            True to admit, False to reject.
        """
        pass

class ForwardLookingGreedy(AdmissionStrategy):
    """The original strategy. Admits if quotas can still be met after admission."""
    def make_decision(self, attributes: dict, stats: dict) -> bool:
        w = 1 if attributes.get("well_dressed") else 0
        y = 1 if attributes.get("young") else 0
        
        if (w + y) == 0:
            return False

        rem_w = stats["quotas"]["well_dressed"]["needed"]
        rem_y = stats["quotas"]["young"]["needed"]
        
        # Check if admitting this person makes it impossible to fill the largest remaining quota
        return max(rem_w - w, rem_y - y) <= (stats["target_capacity"] - (stats["admitted"] + 1))

class NaiveGreedy(AdmissionStrategy):
    """Admits anyone with at least one desired attribute."""
    def make_decision(self, attributes: dict, stats: dict) -> bool:
        return any(attributes.values())

class PrioritizeBoth(AdmissionStrategy):
    """Always admits people with both attributes, otherwise admits anyone with at least one."""
    def make_decision(self, attributes: dict, stats: dict) -> bool:
        w = 1 if attributes.get("well_dressed") else 0
        y = 1 if attributes.get("young") else 0

        if (w + y) >= 2:
            return True
        return (w + y) >= 1

class AdaptiveThreshold(AdmissionStrategy):
    """Uses a lenient strategy early on, then switches to a strict one."""
    def __init__(self, threshold=Config.ADAPTIVE_THRESHOLD):
        super().__init__()
        self.threshold = threshold
        self.strict_strategy = ForwardLookingGreedy()
        self.lenient_strategy = PrioritizeBoth()

    def make_decision(self, attributes: dict, stats: dict) -> bool:
        if (stats["admitted"] / stats["target_capacity"]) < self.threshold:
            return self.lenient_strategy.make_decision(attributes, stats)
        else:
            return self.strict_strategy.make_decision(attributes, stats)

class UrgencyBased(AdmissionStrategy):
    """Prioritizes the attribute that is more 'in-demand'."""
    def make_decision(self, attributes: dict, stats: dict) -> bool:
        w = 1 if attributes.get("well_dressed") else 0
        y = 1 if attributes.get("young") else 0

        if (w + y) == 0:
            return False
        if (w + y) == 2:
            return True # Always admit the best candidates

        rem_w = stats["quotas"]["well_dressed"]["needed"]
        rem_y = stats["quotas"]["young"]["needed"]
        remaining_capacity = stats["target_capacity"] - stats["admitted"]

        if remaining_capacity <= 0: return False

        urgency_w = rem_w / remaining_capacity
        urgency_y = rem_y / remaining_capacity

        # Admit if the person satisfies the more urgent need
        if urgency_w > urgency_y and w:
            return True
        if urgency_y > urgency_w and y:
            return True
        if urgency_w == urgency_y and (w or y):
            return True
            
        return False

class Conservative(AdmissionStrategy):
    """Only admits people with both attributes, unless a quota is critical."""
    def make_decision(self, attributes: dict, stats: dict) -> bool:
        w = 1 if attributes.get("well_dressed") else 0
        y = 1 if attributes.get("young") else 0

        if (w + y) >= 2:
            return True

        rem_w = stats["quotas"]["well_dressed"]["needed"]
        rem_y = stats["quotas"]["young"]["needed"]
        remaining_capacity = stats["target_capacity"] - stats["admitted"]
        
        # Critical phase: admit if needed for a specific quota
        if rem_w >= remaining_capacity and w:
            return True
        if rem_y >= remaining_capacity and y:
            return True

        return False

class OptimalThreshold(AdmissionStrategy):
    """Dynamically calculates optimal admission thresholds to minimize rejections."""
    def make_decision(self, attributes: dict, stats: dict) -> bool:
        w = 1 if attributes.get("well_dressed") else 0
        y = 1 if attributes.get("young") else 0
        
        if (w + y) == 0:
            return False
        
        rem_w = stats["quotas"]["well_dressed"]["needed"]
        rem_y = stats["quotas"]["young"]["needed"]
        remaining_capacity = stats["target_capacity"] - stats["admitted"]
        
        if remaining_capacity <= 0:
            return False
            
        # Always admit dual-attribute candidates
        if (w + y) == 2:
            return True
            
        # Calculate expected value of admitting vs rejecting
        # Based on scenario probabilities: 18.3% both, 14% young_only, 14% wd_only, 53.7% neither
        prob_both = 0.183
        prob_young_only = 0.323 - 0.183  # 14%
        prob_wd_only = 0.323 - 0.183     # 14%
        
        # Expected remaining candidates with this attribute
        if w and not y:  # well-dressed only
            expected_wd_remaining = (prob_both + prob_wd_only) * remaining_capacity
            if expected_wd_remaining < rem_w:
                return True
        elif y and not w:  # young only
            expected_young_remaining = (prob_both + prob_young_only) * remaining_capacity
            if expected_young_remaining < rem_y:
                return True
                
        # Conservative fallback: ensure we can still meet quotas
        return max(rem_w - w, rem_y - y) <= remaining_capacity - 1

class ProbabilisticOptimal(AdmissionStrategy):
    """Uses statistical expectations to make optimal admission decisions."""
    def make_decision(self, attributes: dict, stats: dict) -> bool:
        w = 1 if attributes.get("well_dressed") else 0
        y = 1 if attributes.get("young") else 0
        
        if (w + y) == 0:
            return False
            
        rem_w = stats["quotas"]["well_dressed"]["needed"]
        rem_y = stats["quotas"]["young"]["needed"]
        remaining_capacity = stats["target_capacity"] - stats["admitted"]
        
        if remaining_capacity <= 0:
            return False
        
        # Always admit if both quotas satisfied
        if (w + y) == 2:
            return True
            
        # Scenario probabilities from config
        p_both = 0.183
        p_young = 0.323 - 0.183  # young only
        p_wd = 0.323 - 0.183     # well-dressed only
        
        # Expected candidates of each type in remaining capacity
        expected_both = p_both * remaining_capacity
        expected_young_only = p_young * remaining_capacity
        expected_wd_only = p_wd * remaining_capacity
        
        # Expected total attributes from remaining candidates
        expected_young_total = expected_both + expected_young_only
        expected_wd_total = expected_both + expected_wd_only
        
        # Admit if we expect insufficient candidates to meet quotas
        if w and expected_wd_total < rem_w:
            return True
        if y and expected_young_total < rem_y:
            return True
            
        # Only admit if we have buffer room
        quota_buffer = remaining_capacity - max(rem_w, rem_y)
        return quota_buffer > remaining_capacity * 0.1  # 10% buffer

class GreedyOptimal(AdmissionStrategy):
    """Greedily admits to minimize expected rejections."""
    def make_decision(self, attributes: dict, stats: dict) -> bool:
        w = 1 if attributes.get("well_dressed") else 0
        y = 1 if attributes.get("young") else 0
        
        if (w + y) == 0:
            return False
            
        rem_w = stats["quotas"]["well_dressed"]["needed"]
        rem_y = stats["quotas"]["young"]["needed"]
        remaining_capacity = stats["target_capacity"] - stats["admitted"]
        
        if remaining_capacity <= 0:
            return False
            
        # Always admit dual-attribute (most valuable)
        if (w + y) == 2:
            return True
            
        # If we're in danger of not meeting quotas, be more aggressive
        safety_margin = remaining_capacity * 0.2
        
        if rem_w > safety_margin and w:
            return True
        if rem_y > safety_margin and y:
            return True
            
        # Otherwise be conservative - only admit if we have plenty of room
        min_quota_remaining = min(rem_w, rem_y)
        return min_quota_remaining < remaining_capacity * 0.3

class SmartAdaptive(AdmissionStrategy):
    """Multi-phase strategy that adapts based on quota progress."""
    def make_decision(self, attributes: dict, stats: dict) -> bool:
        w = 1 if attributes.get("well_dressed") else 0
        y = 1 if attributes.get("young") else 0
        
        if (w + y) == 0:
            return False
            
        rem_w = stats["quotas"]["well_dressed"]["needed"]
        rem_y = stats["quotas"]["young"]["needed"]
        remaining_capacity = stats["target_capacity"] - stats["admitted"]
        admitted = stats["admitted"]
        target = stats["target_capacity"]
        
        if remaining_capacity <= 0:
            return False
            
        # Always admit dual-attribute
        if (w + y) == 2:
            return True
            
        fill_ratio = admitted / target
        
        # Phase 1: Early game - be selective, prioritize dual attributes
        if fill_ratio < 0.3:
            return False  # Only dual-attribute candidates
            
        # Phase 2: Mid game - calculated risk
        elif fill_ratio < 0.7:
            # Admit if this attribute is lagging behind expected pace
            expected_w_by_now = 600 * fill_ratio
            expected_y_by_now = 600 * fill_ratio
            actual_w = 600 - rem_w
            actual_y = 600 - rem_y
            
            if w and actual_w < expected_w_by_now * 0.8:
                return True
            if y and actual_y < expected_y_by_now * 0.8:
                return True
            return False
            
        # Phase 3: Late game - ensure quota completion
        else:
            # Be aggressive if quota is at risk
            if rem_w > remaining_capacity * 0.8 and w:
                return True
            if rem_y > remaining_capacity * 0.8 and y:
                return True
            return max(rem_w - w, rem_y - y) <= remaining_capacity - 1

class UltraOptimal(AdmissionStrategy):
    """Ultra-aggressive strategy combining best aspects of top performers."""
    def make_decision(self, attributes: dict, stats: dict) -> bool:
        w = 1 if attributes.get("well_dressed") else 0
        y = 1 if attributes.get("young") else 0
        
        if (w + y) == 0:
            return False
            
        rem_w = stats["quotas"]["well_dressed"]["needed"]
        rem_y = stats["quotas"]["young"]["needed"]
        remaining_capacity = stats["target_capacity"] - stats["admitted"]
        
        if remaining_capacity <= 0:
            return False
            
        # Always admit dual-attribute (maximizes attribute density)
        if (w + y) == 2:
            return True
            
        # Key insight: Be more aggressive early to reduce overall rejections
        admitted = stats["admitted"]
        fill_ratio = admitted / stats["target_capacity"]
        
        # Ultra-aggressive early phase - minimize future difficult decisions  
        if fill_ratio < 0.5:
            # Admit single-attribute candidates aggressively when we have buffer
            safety_buffer = remaining_capacity - max(rem_w, rem_y)
            if safety_buffer > remaining_capacity * 0.15:  # 15% buffer
                return True
                
        # Mid-game: strategic decisions based on statistical expectations
        elif fill_ratio < 0.8:
            # Expected remaining candidates with attributes (scenario probabilities)
            expected_dual = 0.183 * remaining_capacity
            expected_single = 0.14 * remaining_capacity  # each attribute alone
            
            if w and not y:
                expected_wd_future = expected_dual + expected_single
                if expected_wd_future < rem_w * 1.1:  # 10% safety margin
                    return True
            elif y and not w:
                expected_y_future = expected_dual + expected_single  
                if expected_y_future < rem_y * 1.1:
                    return True
                    
        # End-game: ensure quota completion
        else:
            critical_threshold = remaining_capacity * 0.9
            if rem_w > critical_threshold and w:
                return True
            if rem_y > critical_threshold and y:
                return True
                
        # Final fallback: conservative check
        return max(rem_w - w, rem_y - y) <= remaining_capacity - 2  # Extra safety

class HyperOptimal(AdmissionStrategy):
    """Hyper-tuned strategy targeting sub-1000 rejections.""" 
    def make_decision(self, attributes: dict, stats: dict) -> bool:
        w = 1 if attributes.get("well_dressed") else 0
        y = 1 if attributes.get("young") else 0
        
        if (w + y) == 0:
            return False
            
        rem_w = stats["quotas"]["well_dressed"]["needed"]
        rem_y = stats["quotas"]["young"]["needed"]
        remaining_capacity = stats["target_capacity"] - stats["admitted"]
        
        if remaining_capacity <= 0:
            return False
            
        # Always prioritize dual-attribute candidates
        if (w + y) == 2:
            return True
            
        admitted = stats["admitted"]
        
        # Dynamic threshold based on current quota fulfillment
        young_filled = 600 - rem_y
        wd_filled = 600 - rem_w
        quota_progress = min(young_filled / 600, wd_filled / 600)
        
        # Adaptive aggressiveness based on quota progress
        if quota_progress < 0.4:  # Early: very selective
            return False
        elif quota_progress < 0.6:  # Mid-early: calculated risks
            # Only admit if this attribute is significantly behind
            if w and wd_filled < young_filled * 0.85:
                return True
            if y and young_filled < wd_filled * 0.85:
                return True
        elif quota_progress < 0.85:  # Mid-late: more aggressive
            # Statistical expectation with higher confidence
            prob_future_with_attr = 0.323 * remaining_capacity
            if w and prob_future_with_attr < rem_w * 1.05:
                return True 
            if y and prob_future_with_attr < rem_y * 1.05:
                return True
        else:  # End-game: ensure completion
            if rem_w >= remaining_capacity * 0.85 and w:
                return True
            if rem_y >= remaining_capacity * 0.85 and y:
                return True
                
        return False

class RBCR(AdmissionStrategy):
    """Rejection-Based Cost Reduction algorithm - minimizes rejections through cost-benefit analysis."""
    def __init__(self):
        super().__init__()
        self.rejection_history = []
        self.admission_history = []
        
    def make_decision(self, attributes: dict, stats: dict) -> bool:
        w = 1 if attributes.get("well_dressed") else 0
        y = 1 if attributes.get("young") else 0
        
        if (w + y) == 0:
            self.rejection_history.append(0)  # No cost for rejecting non-attributed
            return False
            
        rem_w = stats["quotas"]["well_dressed"]["needed"]
        rem_y = stats["quotas"]["young"]["needed"]
        remaining_capacity = stats["target_capacity"] - stats["admitted"]
        
        if remaining_capacity <= 0:
            return False
            
        # Always admit dual-attribute (maximum value, zero rejection cost)
        if (w + y) == 2:
            self.admission_history.append((w, y))
            return True
            
        # RBCR Core Algorithm: Calculate rejection cost vs admission risk
        
        # 1. Calculate immediate rejection cost
        current_progress = stats["admitted"] / stats["target_capacity"]
        urgency_multiplier = min(2.0, 1.0 + current_progress)  # Increases as we fill up
        
        rejection_cost = (w + y) * urgency_multiplier
        
        # 2. Calculate future opportunity cost of admitting now (reduced to be less conservative)
        expected_future_candidates = remaining_capacity - 1
        prob_better_candidate = 0.183  # Probability of dual-attribute candidate
        
        # Reduced opportunity cost to encourage more admissions
        future_opportunity_cost = prob_better_candidate * expected_future_candidates * 0.2
        
        # 3. Calculate quota risk if we reject (more aggressive penalty)
        prob_single_attr = 0.14  # Probability of getting this specific attribute
        expected_future_with_attr = prob_single_attr * expected_future_candidates + (0.183 * expected_future_candidates)
        
        quota_risk_w = max(0, rem_w - expected_future_with_attr) if w else 0
        quota_risk_y = max(0, rem_y - expected_future_with_attr) if y else 0
        quota_risk_penalty = (quota_risk_w + quota_risk_y) * 15  # Higher penalty for quota failure
        
        # 4. RBCR Decision: Admit if rejection cost + quota risk > future opportunity cost
        total_rejection_cost = rejection_cost + quota_risk_penalty
        
        if total_rejection_cost > future_opportunity_cost:
            self.admission_history.append((w, y))
            return True
        else:
            self.rejection_history.append(w + y)
            return False

class RBCRImproved(AdmissionStrategy):
    """Improved RBCR - optimized rejection cost calculation."""
    def make_decision(self, attributes: dict, stats: dict) -> bool:
        w = 1 if attributes.get("well_dressed") else 0
        y = 1 if attributes.get("young") else 0
        
        if (w + y) == 0:
            return False
            
        rem_w = stats["quotas"]["well_dressed"]["needed"]
        rem_y = stats["quotas"]["young"]["needed"]
        remaining_capacity = stats["target_capacity"] - stats["admitted"]
        
        if remaining_capacity <= 0:
            return False
            
        # Always admit dual-attribute
        if (w + y) == 2:
            return True
            
        # Simplified RBCR: Focus on core rejection minimization
        admitted = stats["admitted"]
        progress = admitted / stats["target_capacity"]
        
        # Dynamic rejection cost that increases as we progress
        base_rejection_cost = w + y
        progress_multiplier = 1.0 + (progress * 1.5)  # 1.0 to 2.5 multiplier
        rejection_cost = base_rejection_cost * progress_multiplier
        
        # Expected future supply of this attribute type
        prob_this_attr = 0.323  # Total probability for each attribute
        future_supply = prob_this_attr * remaining_capacity
        
        # Shortage penalty if we don't have enough future supply
        shortage_w = max(0, rem_w - future_supply) if w else 0
        shortage_y = max(0, rem_y - future_supply) if y else 0
        shortage_penalty = (shortage_w + shortage_y) * 8
        
        # Admission threshold decreases as we get closer to end
        admission_threshold = 2.0 - (progress * 1.2)  # 2.0 down to 0.8
        
        total_cost = rejection_cost + shortage_penalty
        
        return total_cost > admission_threshold

class OptimalOnline(AdmissionStrategy):
    """Theoretically optimal online algorithm for 2D covering - minimizes worst-case rejections."""
    def make_decision(self, attributes: dict, stats: dict) -> bool:
        w = 1 if attributes.get("well_dressed") else 0
        y = 1 if attributes.get("young") else 0
        
        # Value of this person (0, 1, or 2 attributes)
        v = w + y
        
        if v == 0:
            return False  # No value, always reject
            
        # Remaining quota needs
        rem_w = stats["quotas"]["well_dressed"]["needed"]
        rem_y = stats["quotas"]["young"]["needed"]
        k = rem_w + rem_y  # Total remaining quota needs
        
        # Remaining capacity after this admission
        remaining_capacity_after = stats["target_capacity"] - stats["admitted"] - 1
        
        # Optimal condition: admit iff v >= 1 and k - v <= remaining_capacity_after
        return v >= 1 and (k - v) <= remaining_capacity_after

class PredictiveThresholdRBCR(AdmissionStrategy):
    """Advanced RBCR with predictive thresholds, quota balancing, and dynamic adaptation."""
    def make_decision(self, attributes: dict, stats: dict) -> bool:
        w = 1 if attributes.get("well_dressed") else 0
        y = 1 if attributes.get("young") else 0
        
        if (w + y) == 0:
            return False
        
        rem_w = stats["quotas"]["well_dressed"]["needed"]
        rem_y = stats["quotas"]["young"]["needed"]
        remaining_capacity = stats["target_capacity"] - stats["admitted"]
        
        if remaining_capacity <= 0:
            return False
        
        # Always admit dual-attribute (highest value)
        if (w + y) == 2:
            return True
        
        admitted = stats["admitted"]
        progress = admitted / stats["target_capacity"]
        
        # Phase-based adaptation with tighter early selection, aggressive late
        if progress < 0.2:  # Very early: Extremely selective
            if (w + y) == 1:
                return False  # Only dual until 20% capacity
            return True
        elif progress < 0.4:  # Early: Conservative expansion
            threshold = 1.6
            shortage_factor = 5
        elif progress < 0.7:  # Mid: Balanced optimization
            threshold = 1.1
            shortage_factor = 9
        else:  # Late: Ensure completion
            threshold = 0.7
            shortage_factor = 12
        
        # Enhanced quota balance: prioritize lagging attribute
        quota_imbalance = abs(rem_w - rem_y) / max(rem_w, rem_y + 1)
        balance_bonus = 0.2 if quota_imbalance > 0.3 else 0  # Bonus for balancing
        
        # Improved probability modeling with correlation awareness
        p_both = 0.183
        p_single = 0.14  # each single attribute
        p_attr = p_both + p_single  # 0.323 per attribute
        
        # Adjust for phase: more conservative early estimates
        adjustment = 1.0 + (0.2 * progress)  # Gradually less conservative
        expected_attr = p_attr * remaining_capacity * adjustment
        
        # Shortage calculation with balance consideration
        shortage_w = max(0, rem_w - expected_attr) if w else 0
        shortage_y = max(0, rem_y - expected_attr) if y else 0
        shortage_penalty = (shortage_w * (1 + balance_bonus if rem_w > rem_y else 0.8) + 
                           shortage_y * (1 + balance_bonus if rem_y > rem_w else 0.8)) * shortage_factor
        
        # Rejection cost with progress and value weighting
        value_weight = 1.5 if (w + y) == 1 and progress > 0.5 else 1.0  # Higher cost for singles late
        rejection_cost = (w + y) * (1.2 + progress * 1.4) * value_weight
        
        total_score = rejection_cost + shortage_penalty
        adjusted_threshold = threshold - (balance_bonus * 0.3)
        
        # Final decision with safety margin
        decision = total_score > adjusted_threshold
        
        # Safety check: ensure quotas can still be met
        if decision:
            projected_rem_w = rem_w - w
            projected_rem_y = rem_y - y
            if max(projected_rem_w, projected_rem_y) > remaining_capacity - 1:
                decision = False
        
        return decision
