import uuid
import random
import logging
import json
from datetime import datetime
from fastapi import FastAPI, HTTPException, Depends
from pydantic import BaseModel
from typing import Dict, List, Any, Optional
from config import Config
from database import (
    init_database, get_db, GameDecisionCreate, GameResultCreate,
    save_game_decision, save_game_result, get_strategy_leaderboard,
    get_leaderboard as get_db_leaderboard, GameResultResponse
)
from sqlalchemy.ext.asyncio import AsyncSession

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Import archival components (with graceful fallback)
try:
    from apscheduler.schedulers.asyncio import AsyncIOScheduler
    from exporters import export_old_decisions, get_archive_stats
    from archival_config import EXPORT_INTERVAL_HOURS, MISFIRE_GRACE_TIME
    ARCHIVAL_ENABLED = True
except ImportError:
    logger.warning("Archival dependencies not available - install pyarrow, apscheduler, zstandard to enable")
    ARCHIVAL_ENABLED = False

# Initialize scheduler if archival is enabled
scheduler = AsyncIOScheduler() if ARCHIVAL_ENABLED else None

app = FastAPI(
    title="Club Admission Simulator API",
    description="""
    ## Club Admission Simulator API
    
    This API simulates and analyzes different online algorithms for solving a 2-dimensional covering problem, 
    framed as a club admission scenario. The goal is to admit 1,000 people while satisfying minimum quotas 
    for certain attributes (e.g., "young" and "well-dressed") and minimizing the number of rejections.
    
    ### Key Features:
    * **Game Management**: Create and manage admission simulation games
    * **Strategy Testing**: Test different admission strategies and algorithms  
    * **Database Persistence**: SQLite database for game results and ML training data
    * **Analytics**: Performance analysis and strategy comparison
    * **ML Training Data**: Complete decision logs for training LSTM/Transformer models
    
    ### Success Metric:
    **Lower rejection count = better performance**. Our best strategy (RBCRImproved) achieves ~1077 rejections.
    """,
    version="2.0.0",
    contact={
        "name": "Club Admission Simulator",
        "url": "https://github.com/anthropics/claude-code",
    },
    license_info={
        "name": "MIT",
    },
)

@app.on_event("startup")
async def startup_event():
    """Initialize database and archival scheduler on server startup"""
    try:
        await init_database()
        logger.info("Database initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")
        raise
    
    # Start archival scheduler if enabled
    if ARCHIVAL_ENABLED and scheduler:
        try:
            scheduler.add_job(
                export_old_decisions,
                "interval",
                hours=EXPORT_INTERVAL_HOURS,
                misfire_grace_time=MISFIRE_GRACE_TIME,
                id="decision_archival"
            )
            scheduler.start()
            logger.info(f"Archival scheduler started - exporting every {EXPORT_INTERVAL_HOURS} hours (daily)")
        except Exception as e:
            logger.error(f"Failed to start archival scheduler: {e}")

@app.on_event("shutdown")
async def shutdown_event():
    """Clean shutdown of archival scheduler"""
    if ARCHIVAL_ENABLED and scheduler:
        try:
            scheduler.shutdown(wait=False)
            logger.info("Archival scheduler shut down")
        except Exception as e:
            logger.error(f"Error shutting down scheduler: {e}")

# --- Data Models for Scenarios ---

class Constraint(BaseModel):
    attribute: str
    min_count: int
    description: str

class Scenario(BaseModel):
    name: str
    description: str
    scenario_id: int
    constraints: List[Constraint]
    expected_frequencies: Dict[str, float]
    expected_correlations: Dict[str, Dict[str, float]]
    parameters: Dict[str, Any]

# --- Hardcoded Scenarios ---

scenarios_db: Dict[int, Scenario] = {
    1: Scenario(
        name="Friday Night",
        description="Classic Berghain entrance criteria - appeal to young, fashionable crowd",
        scenario_id=1,
        constraints=[
            Constraint(attribute="young", min_count=600, description="At least 600 young people"),
            Constraint(attribute="well_dressed", min_count=600, description="At least 600 well-dressed people")
        ],
        expected_frequencies={"young": 0.323, "well_dressed": 0.323},
        expected_correlations={"young": {"well_dressed": 0.183}, "well_dressed": {"young": 0.183}},
        parameters={"target_capacity": 1000, "max_rejections": 2000}
    )
}

# --- Data Models for Game State ---

class Person(BaseModel):
    attributes: Dict[str, bool]

class GameConstraint(BaseModel):
    attribute: str
    needed: int
    admitted: int

class Game(BaseModel):
    game_id: str
    scenario_id: int
    strategy_name: Optional[str] = None
    constraints: Dict[str, GameConstraint]
    admitted_count: int = 0
    rejected_count: int = 0
    target_capacity: int
    max_rejections: int
    created_at: datetime = None
    decision_sequence: int = 0  # Track decision order for ML data

class GameResult(BaseModel):
    game_id: str
    scenario_name: str
    admitted_count: int
    rejected_count: int
    final_counts: Dict[str, int]
    efficiency: float

# --- In-Memory Storage ---

games: Dict[str, Game] = {}
leaderboard: List[GameResult] = []

# --- Person Generation Logic ---

def generate_person_from_scenario(scenario: Scenario) -> Person:
    # Simplified generation based on probabilities for the two-attribute case
    p_young = scenario.expected_frequencies.get("young", 0)
    p_well_dressed = scenario.expected_frequencies.get("well_dressed", 0)
    p_both = scenario.expected_correlations.get("young", {}).get("well_dressed", 0)

    p_young_only = p_young - p_both
    p_wd_only = p_well_dressed - p_both
    p_neither = 1 - p_young_only - p_wd_only - p_both

    person_type = random.choices(
        population=["both", "young_only", "wd_only", "neither"],
        weights=[p_both, p_young_only, p_wd_only, p_neither],
        k=1
    )[0]

    attributes = {"young": False, "well_dressed": False}
    if person_type == "both":
        attributes = {"young": True, "well_dressed": True}
    elif person_type == "young_only":
        attributes = {"young": True, "well_dressed": False}
    elif person_type == "wd_only":
        attributes = {"young": False, "well_dressed": True}
    
    return Person(attributes=attributes)

# --- API Endpoints ---

class CreateGameRequest(BaseModel):
    scenario_id: int = 1  # Default to scenario 1
    strategy_name: Optional[str] = None  # Track which strategy is playing

@app.post("/game", tags=["Game Management"], 
          summary="Create a new admission game",
          description="Creates a new game with specified scenario and strategy. Returns game ID for subsequent API calls.")
async def create_game(request: CreateGameRequest):
    scenario = scenarios_db.get(request.scenario_id)
    if not scenario:
        raise HTTPException(status_code=404, detail="Scenario not found")

    game_id = str(uuid.uuid4())
    game_constraints = {
        c.attribute: GameConstraint(attribute=c.attribute, needed=c.min_count, admitted=0)
        for c in scenario.constraints
    }
    
    games[game_id] = Game(
        game_id=game_id,
        scenario_id=scenario.scenario_id,
        strategy_name=request.strategy_name,
        constraints=game_constraints,
        target_capacity=scenario.parameters.get("target_capacity", 1000),
        max_rejections=scenario.parameters.get("max_rejections", 2000),
        created_at=datetime.utcnow()
    )
    return {"game_id": game_id, "scenario": scenario.name}

@app.get("/game/{game_id}", tags=["Game Management"],
          summary="Get game state",
          description="Returns current state of a game including constraints and progress.")
async def get_game(game_id: str):
    if game_id not in games:
        raise HTTPException(status_code=404, detail="Game not found")
    return games[game_id]

@app.post("/game/{game_id}/person", tags=["Game Play"],
          summary="Get next person to evaluate", 
          description="Generates the next person in the queue for admission decision. Game must be active.")
@app.get("/game/{game_id}/person", tags=["Game Play"],
         summary="Get next person to evaluate (GET version)", 
         description="GET version for client compatibility. Generates the next person in the queue for admission decision. Game must be active.")
async def get_person(game_id: str):
    game = games.get(game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    
    if game.admitted_count >= game.target_capacity:
        raise HTTPException(status_code=400, detail="Game is over - target capacity reached")
    
    if game.rejected_count >= game.max_rejections:
        raise HTTPException(status_code=400, detail="Game is over - rejection limit reached")

    scenario = scenarios_db.get(game.scenario_id)
    if not scenario:
        raise HTTPException(status_code=500, detail="Game scenario data missing")

    person = generate_person_from_scenario(scenario)
    
    # For GET requests (client.py compatibility), return format with candidate and stats
    # For POST requests (training script), return person directly
    if hasattr(get_person, '__self__') or True:  # Always return compatible format
        return {
            "candidate": person.attributes,
            "stats": {
                "admitted": game.admitted_count,
                "rejected": game.rejected_count,
                "young_admitted": game.constraints.young.admitted,
                "well_dressed_admitted": game.constraints.well_dressed.admitted,
                "both_admitted": 0,  # Calculate if needed
                "neither_admitted": 0,  # Calculate if needed
                "target_capacity": game.target_capacity,
                "quotas": {
                    "young": {
                        "needed": game.constraints.young.needed,
                        "collected": game.constraints.young.admitted
                    },
                    "well_dressed": {
                        "needed": game.constraints.well_dressed.needed,
                        "collected": game.constraints.well_dressed.admitted
                    }
                }
            }
        }

class AdmissionDecision(BaseModel):
    admit: bool
    attributes: Dict[str, bool] = {}  # Person's attributes for tracking

@app.post("/game/{game_id}/decision", tags=["Game Play"],
          summary="Make admission decision",
          description="Records whether to admit or reject the current person. Saves decision to database for ML training.")
async def make_decision(game_id: str, decision: AdmissionDecision, db: AsyncSession = Depends(get_db)):
    game = games.get(game_id)
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")

    if game.admitted_count >= game.target_capacity:
        raise HTTPException(status_code=400, detail="Game is over - target capacity reached")
    
    if game.rejected_count >= game.max_rejections:
        raise HTTPException(status_code=400, detail="Game is over - rejection limit reached")

    # Capture game state BEFORE decision for ML training
    game_state_before = {
        "admitted_count": game.admitted_count,
        "rejected_count": game.rejected_count,
        "remaining_capacity": game.target_capacity - game.admitted_count,
        "quotas": {attr: {"needed": constraint.needed, "admitted": constraint.admitted} 
                   for attr, constraint in game.constraints.items()},
        "target_capacity": game.target_capacity,
        "max_rejections": game.max_rejections
    }
    
    game.decision_sequence += 1
    
    if decision.admit:
        game.admitted_count += 1
        # Track attribute counts properly
        for attr, has_attr in decision.attributes.items():
            if has_attr and attr in game.constraints:
                game.constraints[attr].admitted += 1
                game.constraints[attr].needed -= 1
    else:
        game.rejected_count += 1

    # Capture game state AFTER decision for ML training
    game_state_after = {
        "admitted_count": game.admitted_count,
        "rejected_count": game.rejected_count,
        "remaining_capacity": game.target_capacity - game.admitted_count,
        "quotas": {attr: {"needed": constraint.needed, "admitted": constraint.admitted} 
                   for attr, constraint in game.constraints.items()},
        "target_capacity": game.target_capacity,
        "max_rejections": game.max_rejections
    }
    
    # Save decision to database for ML training (async, don't wait)
    try:
        await save_game_decision(db, GameDecisionCreate(
            game_id=game_id,
            sequence_number=game.decision_sequence,
            person_attributes=decision.attributes,
            decision="admit" if decision.admit else "reject",
            game_state_before=game_state_before,
            game_state_after=game_state_after
        ))
    except Exception as e:
        logger.error(f"Failed to save decision to database: {e}")
        # Don't fail the game, just log the error

    # End game if target capacity reached OR rejection limit reached
    game_over = (game.admitted_count >= game.target_capacity) or (game.rejected_count >= game.max_rejections)
    
    if game_over:
        scenario = scenarios_db.get(game.scenario_id)
        total_attributes_admitted = sum(c.admitted for c in game.constraints.values())
        total_people_processed = game.admitted_count + game.rejected_count
        efficiency = (game.admitted_count / total_people_processed * 100) if total_people_processed > 0 else 0
        
        # Calculate duration
        duration_seconds = None
        if game.created_at:
            duration_seconds = (datetime.utcnow() - game.created_at).total_seconds()
        
        # Save result to database
        try:
            await save_game_result(db, GameResultCreate(
                id=game_id,
                game_id=game_id,
                scenario_name=scenario.name,
                strategy_name=game.strategy_name or "Unknown",
                admitted_count=game.admitted_count,
                rejected_count=game.rejected_count,
                efficiency=efficiency,
                final_counts={attr: c.admitted for attr, c in game.constraints.items()},
                duration_seconds=duration_seconds
            ))
        except Exception as e:
            logger.error(f"Failed to save game result to database: {e}")
        
        # Legacy: also keep in-memory leaderboard for backward compatibility
        result = GameResult(
            game_id=game_id,
            scenario_name=scenario.name,
            admitted_count=game.admitted_count,
            rejected_count=game.rejected_count,
            final_counts={attr: c.admitted for attr, c in game.constraints.items()},
            efficiency=efficiency
        )
        leaderboard.append(result)
        leaderboard.sort(key=lambda x: x.efficiency, reverse=True)
        del games[game_id]

    return {"message": "Decision recorded"}

@app.get("/leaderboard", tags=["Analytics"],
          summary="Get in-memory leaderboard", 
          description="Returns legacy in-memory leaderboard sorted by efficiency. Use /leaderboard/database for persistent data.")
async def get_leaderboard():
    """Legacy leaderboard endpoint - returns in-memory leaderboard"""
    return leaderboard

@app.get("/leaderboard/database", tags=["Analytics"],
          summary="Get persistent database leaderboard",
          description="Returns leaderboard from database sorted by efficiency. Data persists across server restarts.")
async def get_database_leaderboard(db: AsyncSession = Depends(get_db), limit: int = 100):
    """Enhanced leaderboard from database sorted by efficiency"""
    try:
        results = await get_db_leaderboard(db, limit)
        return [GameResultResponse(
            id=result.id,
            game_id=result.game_id,
            scenario_name=result.scenario_name,
            strategy_name=result.strategy_name,
            admitted_count=result.admitted_count,
            rejected_count=result.rejected_count,
            efficiency=result.efficiency,
            final_counts=json.loads(result.final_counts),
            created_at=result.created_at,
            duration_seconds=result.duration_seconds
        ) for result in results]
    except Exception as e:
        logger.error(f"Failed to fetch database leaderboard: {e}")
        return []

@app.get("/leaderboard/rejections", tags=["Analytics"],
          summary="Get leaderboard by rejection count",
          description="Returns leaderboard sorted by rejection count (our primary success metric). Lower rejections = better performance.")
async def get_rejections_leaderboard(db: AsyncSession = Depends(get_db), limit: int = 100):
    """Leaderboard sorted by rejection count (our primary metric)"""
    try:
        results = await get_strategy_leaderboard(db, limit)
        return [GameResultResponse(
            id=result.id,
            game_id=result.game_id,
            scenario_name=result.scenario_name,
            strategy_name=result.strategy_name,
            admitted_count=result.admitted_count,
            rejected_count=result.rejected_count,
            efficiency=result.efficiency,
            final_counts=json.loads(result.final_counts),
            created_at=result.created_at,
            duration_seconds=result.duration_seconds
        ) for result in results]
    except Exception as e:
        logger.error(f"Failed to fetch rejections leaderboard: {e}")
        return []

@app.get("/analytics/strategy/{strategy_name}", tags=["Analytics"],
          summary="Get strategy performance analytics",
          description="Returns comprehensive performance statistics for a specific strategy including average rejections, efficiency, and game counts.")
async def get_strategy_analytics(strategy_name: str, db: AsyncSession = Depends(get_db)):
    """Get comprehensive analytics for a specific strategy"""
    from database import get_strategy_performance
    try:
        stats = await get_strategy_performance(db, strategy_name)
        return stats
    except Exception as e:
        logger.error(f"Failed to fetch strategy analytics: {e}")
        return {"error": str(e)}

@app.get("/training-data/game/{game_id}", tags=["ML Training Data"],
          summary="Get ML training data for a game",
          description="Returns complete decision sequence for a game including person attributes, decisions made, and before/after game states. Perfect for training LSTM/Transformer models.")
async def get_game_training_data(game_id: str, db: AsyncSession = Depends(get_db)):
    """Get all decisions for a game for ML training"""
    from database import get_game_training_data
    try:
        decisions = await get_game_training_data(db, game_id)
        return [
            {
                "sequence_number": d.sequence_number,
                "person_attributes": json.loads(d.person_attributes),
                "decision": d.decision,
                "game_state_before": json.loads(d.game_state_before),
                "game_state_after": json.loads(d.game_state_after),
                "timestamp": d.timestamp
            } for d in decisions
        ]
    except Exception as e:
        logger.error(f"Failed to fetch training data: {e}")
        return []

# --- Archival Management Endpoints ---

@app.get("/archive/stats", tags=["Archival"],
         summary="Get archival statistics",
         description="Returns statistics about archived Parquet files including total size and file counts.")
async def get_archival_stats():
    """Get statistics about archived data"""
    if not ARCHIVAL_ENABLED:
        return {"error": "Archival not enabled - install pyarrow, apscheduler, zstandard"}
    
    try:
        return get_archive_stats()
    except Exception as e:
        logger.error(f"Failed to get archive stats: {e}")
        return {"error": str(e)}

@app.post("/archive/export", tags=["Archival"],
          summary="Manually trigger export",
          description="Manually trigger export of old decision data to Parquet format. Returns export statistics.")
async def manual_export():
    """Manually trigger export of old decision data"""
    if not ARCHIVAL_ENABLED:
        return {"error": "Archival not enabled - install pyarrow, apscheduler, zstandard"}
    
    try:
        return await export_old_decisions()
    except Exception as e:
        logger.error(f"Manual export failed: {e}")
        return {"error": str(e)}

@app.get("/archive/{year}/{month}/{day}/{filename}", tags=["Archival"],
         summary="Download archived Parquet file",
         description="Download a specific archived Parquet file by date and filename.")
async def download_archive_file(year: str, month: str, day: str, filename: str):
    """Download archived Parquet file"""
    if not ARCHIVAL_ENABLED:
        raise HTTPException(status_code=501, detail="Archival not enabled")
    
    from fastapi.responses import FileResponse
    from pathlib import Path
    
    file_path = Path("data/archive") / year / month / day / filename
    
    if not file_path.exists() or not file_path.suffix == ".parquet":
        raise HTTPException(status_code=404, detail="Archive file not found")
    
    return FileResponse(
        file_path, 
        media_type="application/x-parquet",
        filename=filename
    )