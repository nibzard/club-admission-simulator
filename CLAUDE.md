# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 🚨 CRITICAL SUCCESS METRIC 🚨

**SUCCESS = LOWER REJECTION COUNT, NOT HIGHER**

The primary goal is to MINIMIZE rejections while meeting quotas. Lower rejection numbers indicate better performance:
- Best performance: ~1060 rejections 
- Worse performance: 1200+ rejections
- Efficiency is secondary - rejection minimization is the key objective

## Project Overview

This is a Club Admission Simulator that implements and compares different online algorithms for a 2-dimensional covering problem. The system simulates a club entrance scenario where you must admit 1,000 people while meeting minimum quotas for "young" (600) and "well-dressed" (600) attributes while minimizing rejections.

## Architecture

The codebase consists of three main components:

1. **FastAPI Server (main.py)**: Manages game state, generates candidates based on statistical scenarios, provides REST API endpoints, and includes SQLite database persistence for ML training data
2. **Strategy Client (client.py)**: Command-line application that acts as the decision-making bouncer, communicates with the server, and runs comparative analysis
3. **Strategy Implementations (strategies.py)**: Contains admission algorithm classes implementing different decision-making approaches

## Development Commands

### Environment Setup
```bash
# Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### Running the Application
```bash
# Start the FastAPI server
uvicorn main:app --host 127.0.0.1 --port 8000

# Run client simulation (in separate terminal)
python client.py

# Run specific strategy
python client.py --strategy ForwardLookingGreedy

# Run with custom parameters
python client.py --games 50 --debug --quiet
```

### Development Workflow
- Server must be running before executing client
- Use the **modular strategy system** for all development
- Add new strategies to `strategies/experimental/` directory
- System automatically discovers and tests all strategies

### Modular Client Commands
```bash
# List all available strategies
python client.py --list-strategies

# Quick test (1 game per strategy)
python client.py --games 1

# Full simulation (20 games per strategy - default)
python client.py

# Test specific strategy  
python client.py --strategy AdaptiveThreshold --games 5

# System status and performance analytics
python client.py --status

# Debug mode (show first 5 decisions)
python client.py --debug --games 1

# Force refresh strategy discovery
python client.py --refresh
```

## Key Configuration

- **API endpoint**: `http://127.0.0.1:8000` (configurable in config.py)
- **Target capacity**: 1,000 people per game
- **Quotas**: 600 young, 600 well-dressed
- **Default games per strategy**: 20

## Modular Strategy System

### Architecture
```
strategies/
├── base.py              # Abstract base class with metadata system
├── core/                # Protected high-performers  
│   ├── adaptive_threshold.py      # ~1103 rejections
│   ├── forward_looking_greedy.py  # Original proven strategy
│   └── prioritize_both.py         # Solid performer
├── experimental/        # Auto-discovered new strategies
│   ├── rbcr_improved.py          # BEST: ~1077 rejections
│   ├── optimal_online.py         # Theoretical optimal
│   └── naive_greedy.py           # Baseline
└── retired/             # Auto-retired poor performers
```

### Strategy Development
1. **Copy template**: `cp strategy_template.py strategies/experimental/my_strategy.py`
2. **Implement logic**: Modify `make_decision()` method
3. **Auto-discovery**: System finds and includes your strategy automatically
4. **Performance tracking**: Analytics and retirement handled automatically

### Key Features
- **🔍 Auto-Discovery**: No client modification needed for new strategies
- **📊 Performance Tracking**: Persistent analytics with retirement management
- **🗂️ Category Management**: Core/experimental/retired organization  
- **⚙️ Zero-Touch Deployment**: Add strategies and run immediately

## Database System (database.py)

**SQLite Database with three tables:**
- **`games`**: Basic game metadata and configuration
- **`game_results`**: Final results for leaderboard analysis  
- **`game_decisions`**: Every decision made for ML training (IMPORTANT for LSTM/Transformer models)

**Key Features:**
- **Strategy tracking**: Each game records which strategy was used
- **ML training data**: Complete decision sequence with before/after game states
- **Persistence**: Data survives server restarts
- **Analytics endpoints**: Strategy performance analysis

**New API Endpoints:**
- `GET /leaderboard/database` - Persistent leaderboard by efficiency
- `GET /leaderboard/rejections` - Leaderboard by rejection count (PRIMARY METRIC)
- `GET /analytics/strategy/{name}` - Strategy performance stats
- `GET /training-data/game/{id}` - ML training data export

## Data Models

The system uses Pydantic models for type safety:
- **Person**: Candidate with boolean attributes
- **Game**: Current game state with constraints and counts
- **GameResult**: Final game outcome with efficiency metrics
- **Scenario**: Statistical parameters for candidate generation
- **GameDecisionCreate/Response**: ML training data structures
- **GameResultCreate/Response**: Database persistence models