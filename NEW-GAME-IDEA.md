# NEW-GAME-IDEA.md: Browser Fingerprint Evasion Game Specification

## Overview

This specification outlines a new game built on the existing Club Admission Simulator codebase, repurposed for browser fingerprint evasion. The game simulates website defenses (e.g., CAPTCHA triggers) and challenges players (hackers, developers, security researchers) to develop optimal strategies for selecting fingerprints that minimize CAPTCHA activations while meeting "diversity" quotas to avoid detection patterns.

**Core Objective**: Minimize CAPTCHA triggers ("rejections") across multiple "sessions" (games) by sequentially selecting fingerprints from a stream of generated candidates. Strategies must balance evasion (using diverse fingerprints) with stealth (avoiding patterns that trigger defenses).

**Target Audience**: Security enthusiasts, ML researchers, web devs interested in privacy/anonymity tools. Goal: Viral engagement via leaderboards, community contributions, and real-world data collection for CAPTCHA evasion/detection improvements.

**Key Metrics**:
- **Primary**: Average CAPTCHA triggers per session (lower is better; target ~1000 for 1000 "visits").
- **Secondary**: Success rate (quotas met without ban), efficiency (fingerprint diversity score).
- **Tertiary**: Computational cost (for fair comparisons).

**Viral Hooks**:
- Climb global leaderboard with submitted strategies.
- Community challenges, prizes, open-source datasets.
- Tie to real-world impact: Collected data trains better evasion tools or detectors.

## Game Mechanics

### Mapping from Original Codebase
- **Candidates**: Generated browser fingerprints (e.g., User-Agent, screen resolution, timezone, fonts, WebGL, canvas hash). Each has boolean traits like "common UA" (true/false), "diverse res" (true/false).
- **Quotas**: Minimum diversity requirements to avoid detection (e.g., 600 "common" traits, 600 "diverse" traits over 1000 visits). Failing quotas triggers "ban" (game failure).
- **Admission**: Using a fingerprint for a "visit" without triggering CAPTCHA.
- **Rejection**: Triggering CAPTCHA (increases metric; too many leads to ban simulation).
- **Sessions (Games)**: One session = 1000 sequential visits. Stream of ~2000-3000 candidate fingerprints; strategy decides accept/reject each.
- **Scenarios**: Mock website defenses with statistical parameters (e.g., "High-Entropy Site" with p_common=0.4, p_diverse=0.3, trigger_threshold=0.2 for pattern detection).

### Rules
1. **Sequential Online Decision**: Strategy sees one candidate at a time (attributes, current stats). Decide accept/reject immediately—no look-ahead.
2. **Trigger Probability**: Simulated based on recent fingerprint patterns (e.g., if last 5 UAs are identical, trigger prob += 0.1). Diversity quotas enforce balance.
3. **Game End**: After 1000 visits or ban (if triggers > threshold or quotas unmet).
4. **Scoring**:
   - Rejections = Total CAPTCHAs triggered.
   - Success = Quotas met and visits completed.
   - Efficiency = Diversity score (e.g., Shannon entropy of used fingerprints) / triggers.
5. **Multiple Runs**: Default 20 sessions per strategy for average score. Scenarios rotate (e.g., 5 easy, 10 medium, 5 hard).

### Difficulty Levels (Scenarios)
- **Easy (Tutorial)**: High p_common=0.6, low trigger sensitivity.
- **Medium (Standard)**: p_common=0.4, moderate correlation (cov=0.15).
- **Hard (Expert)**: Low p_common=0.3, high adversarial noise (e.g., honeypot traits).
- **Custom**: User-defined params via JSON.

## Architecture & Reuse

### Core Reuse
- **Modular Strategies**: Extend `strategies/` with new category "evasion". Copy `strategy_template.py` for new strategies. Auto-discovery via `strategy_manager.py`.
- **Server (main.py)**: Adapt FastAPI endpoints:
  - `/start_session`: Init game with scenario.
  - `/get_candidate`: Stream next fingerprint.
  - `/decide`: Submit accept/reject, get updated stats + trigger simulation.
  - `/end_session`: Final score.
- **Client (client.py)**: CLI for local testing: `python client.py --mode evasion --strategy MyEvasion --sessions 20`.
- **Database (database.py)**: Extend tables:
  - `evasion_games`: Session metadata, scenario, scores.
  - `evasion_decisions`: Per-decision data (fingerprint, decision, trigger, stats) for ML training.
  - `evasion_leaderboard`: Aggregated strategy rankings.
- **Generators**: New module `fingerprint_generator.py` using libraries like `fingerprintjs` mocks or random distributions (e.g., real UA list from datasets).

### New Components
- **Trigger Simulator**: Probabilistic model in `defense_sim.py`: Track recent fingerprint history (e.g., rolling window of 10), compute similarity scores (e.g., Jaccard on traits), trigger if > threshold or low entropy.
- **Diversity Calculator**: In `metrics.py`: Entropy-based score for quota compliance.
- **Scenario Config**: JSON files in `scenarios/` (e.g., `high_entropy.json` with probs, thresholds).
- **Submission System**: Web dashboard (new FastAPI routes) for uploading strategies (validate Python syntax, test locally), auto-PR to GitHub.

### Tech Stack
- Reuse: FastAPI, SQLite, Pydantic models (adapt Person→Fingerprint, Game→Session).
- New: `faker` for realistic fingerprints, `scipy` for stats/simulations.
- Deployment: Docker for easy local setup; GitHub Actions for auto-testing submissions.

## Strategy Development

### Ease of Entry
1. **Template**: Provide `strategies/evasion/template.py` with skeleton:
   ```python
   from strategies.base import AdmissionStrategy, StrategyMetadata  # Reuse base

   class MyEvasion(AdmissionStrategy):
       def make_decision(self, fingerprint: dict, stats: dict) -> bool:
           # Logic: e.g., if diverse and needed, accept
           common = fingerprint['common_ua']
           diverse = fingerprint['diverse_res']
           rem_common = stats['quotas']['common']['needed']
           # etc.
           return common or diverse  # Example
   ```
2. **Tutorials**:
   - README with step-by-step: Setup, implement naive strategy, test locally.
   - Video guides: "Build Your First Evasion Strategy in 5 Min."
   - Jupyter notebooks for prototyping.
3. **Local Simulator**: `python simulator.py --strategy MyEvasion --scenario medium --runs 5` for quick feedback.
4. **Validation**: Pre-submit checks for syntax, quota compliance, no infinite loops.

### Advanced Features
- **Phased Strategies**: Early: Explore diverse fingerprints; Late: Exploit safe patterns.
- **ML Integration**: Strategies can use lightweight models (e.g., scikit-learn) for prediction.
- **Hybrid**: Combine rule-based with RL (e.g., via gym env wrapper).

## Leaderboard & Virality

### Leaderboard Mechanics
- **Hosted**: GitHub repo with auto-updating README table (via Actions: test top strategies hourly, rank by avg rejections).
- **Categories**: Overall, Per-Scenario, Newcomers (first 10 subs), Computational (low-CPU).
- **Live Updates**: Webhook to Discord/Slack for new highs; API for embedding in sites.
- **Climbing Desire**:
  - **Badges**: "Top 10 Evasion Master," "Scenario Conqueror."
  - **Prizes**: Monthly swag (stickers, books), credits for CAPTCHA-solving services, shoutouts in newsletters.
  - **Challenges**: Weekly "Beat the Bot" (vs. baseline AI), 24h sprints with multipliers.

### Promotion Strategy
- **Channels**: Post on HN, Reddit (r/privacy, r/MachineLearning, r/webdev), Twitter/X (hashtags #FingerprintEvasion #CTF), Discord servers (security/ML communities).
- **Viral Loops**: Shareable links to "Your Score vs. Leaderboard"; referral bonuses (extra runs for inviting friends).
- **Events**: Livestream strategy battles, hackathons (e.g., "Evasion Jam" with prizes).
- **Monetization Tie-in**: Free play; premium for advanced scenarios/data exports.

### Engagement Metrics
- Track: Submissions/week, unique contributors, social shares.
- Feedback: In-game tips, community forum for strategy discussions.

## Data Collection & Impact

### Ethical Collection
- **Consent**: Opt-in checkbox: "Share anonymized data for open-source ML datasets."
- **Anonymization**: Strip user IDs; aggregate fingerprints (no real IPs/UAs).
- **Storage**: Extend DB with `evasion_data` table; export as public datasets (CSV/JSON) on GitHub.

### Uses
1. **Evasion Improvement**: Train RL agents or heuristics on decision logs to create better tools (e.g., Tor browser plugins).
2. **CAPTCHA Detection**: Use trigger data to model defense weaknesses; contribute to anti-CAPTCHA research.
3. **Research Datasets**: Release "Fingerprint Evasion Corpus" with 1M+ decisions; credit top contributors.
4. **Feedback Loop**: Use collected data to evolve scenarios (e.g., patch exploits found by top strategies).

### Privacy & Compliance
- GDPR-compliant: No personal data; open-source transparency.
- License: MIT for strategies/data; encourage attribution.

## Implementation Plan (High-Level)

### Phase 1: Core Adaptation (1-2 weeks)
- Adapt models/generators for fingerprints.
- Implement trigger simulator and scenarios.
- Update client/server for evasion mode.

### Phase 2: Strategy & Testing (1 week)
- Add evasion templates/tutorials.
- Local simulator + basic leaderboard script.

### Phase 3: Virality Launch (1 week)
- GitHub setup with Actions for testing/submissions.
- Promotion materials + initial community outreach.

### Phase 4: Data & Iteration (Ongoing)
- Add consent/logging.
- Monitor engagement; release datasets quarterly.

**Risks**: Legal (simulate only, no real sites); Balance (ensure fair, non-trivial); Scalability (limit runs per sub).

**Success Criteria**: 100+ strategies in 3 months; 10k+ dataset downloads; media coverage on privacy tools.

This spec provides a complete blueprint. Next steps: Prototype core mappings without full rewrite.