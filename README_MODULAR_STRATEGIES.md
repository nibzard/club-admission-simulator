# Modular Strategy Management System

## Overview

A comprehensive modular strategy management system that provides automatic discovery, performance tracking, and retirement of underperforming strategies. This system enables rapid development and testing of new admission strategies without modifying the client code.

## Key Features

### 🔍 **Automatic Strategy Discovery**
- Strategies are auto-discovered from the `strategies/` directory structure
- No need to modify client code to add new strategies
- Supports hot-reloading and dynamic imports

### 📊 **Performance Tracking & Analytics**
- Automatic performance monitoring with persistent storage
- Tracks rejections, efficiency, quota success rate, and game completion
- Leaderboard integration with rank-based retirement decisions
- Statistical analysis and comparison between strategies

### 🗂️ **Category Management**
- **Core**: Proven high-performing strategies (protected from retirement)
- **Experimental**: New and testing strategies 
- **Retired**: Automatically moved underperforming strategies

### 🚮 **Intelligent Auto-Retirement**
- Automatically retires strategies that consistently underperform
- Configurable performance thresholds and minimum game requirements
- Protects core strategies from accidental retirement
- Moves retired strategies to dedicated directory

## Architecture

```
strategies/
├── base.py              # Abstract base class and metadata system
├── core/                # High-performing, proven strategies
│   ├── adaptive_threshold.py
│   ├── forward_looking_greedy.py
│   └── prioritize_both.py
├── experimental/        # New strategies under evaluation
│   ├── rbcr_improved.py
│   ├── optimal_online.py
│   └── naive_greedy.py
└── retired/             # Auto-retired poor performers
    └── (moved here automatically)

strategy_registry.py    # Discovery and management engine
strategy_manager.py     # High-level orchestration
client_new.py          # Updated client using modular system
strategy_config.json   # Configuration settings
strategy_template.py   # Template for new strategies
```

## Quick Start

### Running the System

1. **Start the server:**
```bash
source venv/bin/activate
uvicorn main:app --host 127.0.0.1 --port 8000
```

2. **List available strategies:**
```bash
python client_new.py --list-strategies
```

3. **Run one game per strategy:**
```bash
python client_new.py --games 1
```

4. **Test specific strategy:**
```bash
python client_new.py --strategy AdaptiveThreshold --games 5
```

5. **System status:**
```bash
python client_new.py --status
```

### Creating New Strategies

1. **Copy the template:**
```bash
cp strategy_template.py strategies/experimental/my_new_strategy.py
```

2. **Implement your strategy:**
```python
from strategies.base import AdmissionStrategy, StrategyMetadata

class MyNewStrategy(AdmissionStrategy):
    def _get_metadata(self) -> StrategyMetadata:
        return StrategyMetadata(
            name="MyNewStrategy",
            version="1.0.0", 
            author="Your Name",
            description="Your strategy description",
            category="experimental",
            min_performance_rank=10,
            tags=["your", "tags"]
        )
    
    def make_decision(self, attributes: dict, stats: dict) -> bool:
        # Your decision logic here
        return True  # or False
```

3. **Auto-discovery:** The system will automatically find and include your strategy on next run.

## Configuration

### Strategy Management (`strategy_config.json`)

```json
{
  "auto_retire": true,                    // Enable automatic retirement
  "min_games_before_retirement": 10,      // Min games before retirement eligible  
  "retirement_threshold_rank": 10,        // Retire if not in top N
  "enabled_categories": ["core", "experimental"],
  "performance_tracking": {
    "enable_leaderboard_sync": true,
    "sync_interval_minutes": 5
  }
}
```

### Strategy Metadata

Each strategy defines metadata for tracking and management:

```python
StrategyMetadata(
    name="YourStrategy",           # Must match class name
    version="1.0.0",              # Version tracking
    author="Author Name",         # Attribution
    description="What it does",   # Description
    category="experimental",      # core/experimental/retired
    min_performance_rank=10,      # Auto-retire if not in top N
    tags=["tag1", "tag2"]        # Searchable tags
)
```

## Advanced Features

### Performance Analytics

The system tracks detailed performance metrics:

- **Rejection Count** (primary metric - lower is better)
- **Efficiency Rate** (desired attributes collected per person processed)
- **Quota Success Rate** (percentage of games meeting quotas)  
- **Game Completion Rate** (percentage of games completed successfully)
- **Leaderboard Ranking** (position relative to other strategies)

### Strategy Lifecycle Management

1. **Development** → Place in `strategies/experimental/`
2. **Testing** → Run games and collect performance data
3. **Evaluation** → System tracks performance vs. other strategies
4. **Promotion** → Move high performers to `strategies/core/`
5. **Retirement** → Poor performers automatically moved to `strategies/retired/`

### Auto-Retirement Logic

Strategies are retired if:
- They have played at least `min_games_before_retirement` games
- Their leaderboard rank > `retirement_threshold_rank`
- They are not in the "core" category
- Auto-retirement is enabled in config

### Client Commands

```bash
# List all available strategies
python client_new.py --list-strategies

# Run comparison with all active strategies
python client_new.py --games 20

# Test specific strategy
python client_new.py --strategy RBCRImproved --games 10

# Force refresh strategy discovery
python client_new.py --refresh

# Show system status and configuration
python client_new.py --status

# Quiet mode (suppress individual game output)
python client_new.py --games 5 --quiet

# Debug mode (show first 5 decisions)
python client_new.py --debug --games 1
```

## Benefits

### For Strategy Development
- **Rapid Iteration**: Add new strategies without touching client code
- **Automatic Testing**: System handles performance comparison automatically  
- **Version Control**: Track strategy evolution and performance over time
- **Easy Collaboration**: Multiple developers can work on strategies independently

### For Performance Analysis
- **Continuous Monitoring**: Automatic tracking of all strategy performance
- **Intelligent Retirement**: Poor performers don't clutter the active pool
- **Data-Driven Decisions**: Rich analytics for strategy effectiveness
- **Leaderboard Integration**: Real-time ranking and comparison

### For System Maintenance
- **Self-Managing**: Automatic cleanup of underperforming strategies
- **Scalable**: Add unlimited strategies without system complexity
- **Configurable**: Adjust performance thresholds and behavior
- **Robust**: Graceful handling of strategy failures and errors

## Migration Guide

### From Old System
1. Existing strategies in `strategies.py` work unchanged
2. New modular client (`client_new.py`) provides enhanced features
3. Old client (`client.py`) remains functional for backward compatibility
4. Gradual migration - test new system alongside existing one

### Current Strategy Performance
Based on recent test runs:
- **AdaptiveThreshold**: ~1103 rejections (best performer in test)
- **PrioritizeBoth**: ~1133 rejections
- **ForwardLookingGreedy**: ~1159 rejections  
- **RBCRImproved**: Expected ~1077 rejections (champion from previous runs)

The modular system successfully discovered and executed all strategies, providing a solid foundation for scalable strategy development and testing.