
# Club Admission Simulator

This project simulates and analyzes different on-line algorithms (strategies) for solving a 2-dimensional covering problem, framed as a club admission scenario. The goal is to admit 1,000 people while satisfying minimum quotas for certain attributes (e.g., "young" and "well-dressed") and minimizing the number of rejections.

## 🚀 New Modular Strategy System

The system now features a **fully modular strategy management architecture** that enables rapid development and testing of admission strategies:

### Key Features
- **🔍 Auto-Discovery**: Strategies automatically discovered from directory structure
- **📊 Performance Tracking**: Persistent analytics with intelligent retirement of poor performers  
- **🗂️ Category Management**: Core/experimental/retired organization
- **⚙️ Zero-Touch Deployment**: Add new strategies without modifying client code
- **🚮 Smart Cleanup**: Automatic retirement of underperforming strategies
- **🤖 OpenAI Integration**: Programmatic OpenAI JSON specification generator for function calling

## Core Components

1.  **FastAPI Server (`main.py`)**:
    *   Manages game state and simulates the queue of people trying to enter the club.
    *   Generates candidates based on predefined statistical scenarios (e.g., "Friday Night").
    *   Provides API endpoints to create games, request candidates, and record admission decisions.
    *   **SQLite Database Persistence**: Stores game results, strategy performance, and detailed decision logs for ML training.
    *   **OpenAPI/Swagger Documentation**: Interactive API documentation at `/docs`.

2.  **Modular Strategy Client (`client.py`)**:
    *   Advanced command-line application with auto-discovery capabilities.
    *   Communicates with the FastAPI server to play the admission game.
    *   **Automatic strategy detection** from `strategies/` directory structure.
    *   Runs simulations with **intelligent performance tracking and retirement**.
    *   Provides comparative analysis and rich analytics of strategy performance.

3.  **Modular Strategy System (`strategies/`)**:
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
    ```

## Strategy Categories

The modular system organizes strategies into three categories:

### Core Strategies (Protected from Retirement)
*   **`AdaptiveThreshold`**: Dynamic threshold adjustment based on game progress - consistently strong performer
*   **`ForwardLookingGreedy`**: Original proven strategy - mathematically safe quota fulfillment
*   **`PrioritizeBoth`**: Reliable dual-attribute prioritization strategy

### Experimental Strategies (Under Evaluation)
*   **`RBCRImproved`**: **Rejection-Based Cost Reduction** - Top performing strategy (avg. ~1077 rejections)
*   **`DualDeficitController`**: Advanced control-theory strategy with PI controller and feasibility oracle
*   **`NaiveGreedy`**: Baseline strategy - admits anyone with desired attributes
*   **`UrgencyBased`**: Prioritizes most in-demand attributes based on remaining quotas
*   **`Conservative`**: Only admits dual-attribute candidates unless quotas are critical

### Retired Strategies (Poor Performers)
*   **`OptimalOnline`**: Moved to retired due to implementation issues (0 admits, 2000+ rejections)

### Auto-Retirement System
Poor performing strategies are automatically moved to `strategies/retired/` based on:
- Minimum games played threshold
- Leaderboard ranking performance
- Configurable performance criteria

## 🤖 OpenAI Function Specification Generator

The system includes a powerful utility (`openai_spec_generator.py`) that automatically generates OpenAI function calling JSON specifications from Python code:

### Features
- **Type Inference**: Automatically extracts types from Python type hints and docstrings
- **Documentation Parsing**: Extracts parameter descriptions from Google/Numpy style docstrings  
- **Complex Types**: Handles Optional, Union, List, Dict, and other complex type annotations
- **Class Methods**: Generate specs for individual functions or entire class method sets
- **JSON Export**: Save specifications directly to JSON files for OpenAI API usage

### Usage Examples

```python
from openai_spec_generator import OpenAISpecGenerator

generator = OpenAISpecGenerator()

# Generate spec for individual functions
def process_user(name: str, age: int, active: bool = True) -> dict:
    """Process user information and return formatted data.
    
    Args:
        name: The user's full name
        age: The user's age in years  
        active: Whether the user account is active
    """
    return {"name": name, "age": age, "active": active}

spec = generator.generate_from_functions([process_user])

# Generate specs for class methods
class UserManager:
    def create_user(self, username: str, email: str) -> str:
        """Create a new user account."""
        return f"user_{username}"

specs = generator.generate_from_class(UserManager) 

# Save to JSON file
generator.save_specs(specs, "openai_functions.json")
```

### Generated Output
```json
{
  "name": "process_user",
  "description": "Process user information and return formatted data.",
  "parameters": {
    "type": "object",
    "properties": {
      "name": {"type": "string", "description": "The user's full name"},
      "age": {"type": "integer", "description": "The user's age in years"},
      "active": {"type": "boolean", "description": "Whether the user account is active"}
    },
    "required": ["name", "age"]
  }
}
```

## How to Run

### 1. Setup

First, create a Python virtual environment and install the required dependencies.

```bash
# Create the virtual environment
python3 -m venv venv

# Activate the environment
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
# Or manually: pip install fastapi uvicorn python-multipart requests rich pydantic sqlalchemy aiosqlite python-dateutil docstring_parser
```

### 2. Start the Server

Run the FastAPI server from the project's root directory.

```bash
uvicorn main:app --host 127.0.0.1 --port 8000
```

The server will now be running and ready to accept requests.

### 3. Run the Modular Client System

The new modular client provides enhanced functionality with automatic strategy discovery:

```bash
# List all available strategies
python client.py --list-strategies

# Run one game per strategy (quick test)
python client.py --games 1

# Full simulation (20 games per strategy)  
python client.py

# Test specific strategy
python client.py --strategy AdaptiveThreshold --games 5

# System status and configuration
python client.py --status

# Force refresh strategy discovery
python client.py --refresh

# Generate OpenAI function specs
python openai_spec_generator.py
```

### 4. Adding New Strategies

Creating new strategies is now effortless:

```bash
# 1. Copy the template
cp strategy_template.py strategies/experimental/my_new_strategy.py

# 2. Edit the strategy file and implement your logic

# 3. Run - system automatically discovers and includes your strategy
python client.py --games 1
```

**No client code modification needed!** The system handles discovery, testing, performance tracking, and retirement automatically.

### 5. Access API Documentation

The server provides interactive API documentation via Swagger UI:

```bash
# Open in browser
http://localhost:8000/docs
```

## Database Features

The system now includes persistent SQLite database storage:

### Database Tables
- **`games`**: Basic game information and metadata
- **`game_results`**: Final results for leaderboard analysis  
- **`game_decisions`**: Every decision made during gameplay for ML training

### New API Endpoints
- `GET /leaderboard/database` - Persistent leaderboard sorted by efficiency
- `GET /leaderboard/rejections` - Leaderboard sorted by rejection count (primary metric)
- `GET /analytics/strategy/{strategy_name}` - Comprehensive strategy performance analytics
- `GET /training-data/game/{game_id}` - Export ML training data for specific games

### ML Training Data
Each decision is logged with:
- Person attributes (young, well_dressed, etc.)
- Decision made (admit/reject)
- Game state before and after decision
- Sequence number and timestamp
- Complete quota and capacity information

## Parquet Archival System

### 🚨 Database Scaling Solution
To address database size concerns at scale, the system includes an **automated Parquet archival pipeline**:

**Problem:** SQLite database grows to ~2.3MB per game (22.5GB for 10,000 games)  
**Solution:** Export old ML training data to compressed Parquet format

### Features
- **10-20x compression**: Parquet with Zstd compression dramatically reduces storage
- **Columnar format**: Optimized for ML model training and analytics
- **Automated scheduling**: Exports old data daily (every 24 hours)
- **Zero downtime**: Export runs in background without affecting gameplay
- **Graceful fallback**: System works without archival dependencies

### Archival Pipeline
```bash
# Enable archival (optional dependencies)
pip install pyarrow==15.0.1 apscheduler==3.10.4 zstandard==0.21.0

# Server automatically (daily at startup + 24h intervals):
# 1. Exports decisions older than 7 days to data/archive/YYYY/MM/DD/
# 2. Compresses JSON data into columnar Parquet format  
# 3. Deletes exported records from SQLite
# 4. Maintains live database at manageable size
```

### Archival API Endpoints
- `GET /archive/stats` - View archival statistics
- `POST /archive/export` - Manually trigger export
- `GET /archive/{year}/{month}/{day}/{filename}` - Download archived files

### Directory Structure
```
project-root/
├── data/archive/          # Parquet archive storage
│   └── 2025/01/15/       # Date-organized folders
│       └── decisions-143052.parquet
├── club_admission.db     # Live SQLite (stays small)
└── exporters.py          # Archive pipeline logic
```

## Interpreting the Results

After the simulation completes, the client will output a table comparing the performance of each strategy.

*   **Avg. Efficiency**: A measure of how many desired attributes were collected per person processed (admitted + rejected). Higher is better.
*   **Avg. Rejections**: The average number of people rejected per game. Lower is better.
*   **Met Quotas?**: Indicates if the strategy successfully met the minimum quotas (e.g., 600 young, 600 well-dressed) on average.

This table allows you to easily compare the trade-offs of each strategy—for example, some strategies might have low rejections but fail to meet quotas, while others might be highly efficient but very selective.

## 🔧 Recent Updates

### Latest Improvements
- **✅ Fixed API Compatibility**: Resolved endpoint mismatches between modular client and server
- **✅ Enhanced Type Safety**: Added proper type annotations to strategy implementations  
- **✅ OpenAI Integration**: Added comprehensive function calling specification generator
- **✅ Strategy Retirement**: Automatically retired underperforming OptimalOnline strategy
- **✅ Robust Error Handling**: Improved fallback logic in strategy implementations

### Current System Status
- **🟢 API Server**: Running and fully operational
- **🟢 Modular Client**: Successfully executing games with 9 active strategies
- **🟢 Strategy Discovery**: Auto-discovery working correctly  
- **🟢 Performance Tracking**: Persistent analytics and leaderboard integration
- **🟢 Auto-Retirement**: Smart cleanup of poor performers enabled
- **🟢 OpenAI Specs**: Function calling JSON generation working

### Performance Leaders
Current top-performing strategies by rejection minimization:
1. **RBCRImproved** - ~1077 avg rejections (Best Overall)
2. **AdaptiveThreshold** - Consistent core performer
3. **DualDeficitController** - Advanced control theory approach
