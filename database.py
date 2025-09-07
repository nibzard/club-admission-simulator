"""
Database models and connection management for Club Admission Simulator.
Provides persistent storage for games, results, and detailed decision logs for ML training.
"""

import json
import uuid
from datetime import datetime
from typing import List, Dict, Any, Optional

from sqlalchemy import create_engine, Column, String, Integer, Float, DateTime, Text, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import relationship, selectinload
from sqlalchemy.dialects.sqlite import JSON
from pydantic import BaseModel

# Database setup
DATABASE_URL = "sqlite+aiosqlite:///./club_admission.db"
engine = create_async_engine(DATABASE_URL, echo=False)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

Base = declarative_base()

# SQLAlchemy Models
class GameDB(Base):
    __tablename__ = "games"
    
    id = Column(String, primary_key=True)
    scenario_id = Column(Integer, nullable=False)
    strategy_name = Column(String, nullable=True)  # Track which strategy is playing
    admitted_count = Column(Integer, default=0)
    rejected_count = Column(Integer, default=0)
    target_capacity = Column(Integer, nullable=False)
    max_rejections = Column(Integer, nullable=False)
    constraints_data = Column(Text)  # JSON string of quota constraints
    decision_sequence = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    decisions = relationship("GameDecisionDB", back_populates="game", cascade="all, delete-orphan")
    result = relationship("GameResultDB", back_populates="game", uselist=False, cascade="all, delete-orphan")

class GameResultDB(Base):
    __tablename__ = "game_results"
    
    id = Column(String, primary_key=True)  # Same as game_id
    game_id = Column(String, ForeignKey("games.id"), nullable=False, unique=True)
    scenario_name = Column(String, nullable=False)
    strategy_name = Column(String, nullable=False)
    admitted_count = Column(Integer, nullable=False)
    rejected_count = Column(Integer, nullable=False)
    efficiency = Column(Float, nullable=False)
    final_counts = Column(Text)  # JSON: {"young": 650, "well_dressed": 680}
    created_at = Column(DateTime, default=datetime.utcnow)
    duration_seconds = Column(Float, nullable=True)
    
    # Relationships
    game = relationship("GameDB", back_populates="result")

class GameDecisionDB(Base):
    __tablename__ = "game_decisions"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    game_id = Column(String, ForeignKey("games.id"), nullable=False)
    sequence_number = Column(Integer, nullable=False)  # Decision order: 1, 2, 3...
    person_attributes = Column(Text, nullable=False)  # JSON: {"young": true, "well_dressed": false}
    decision = Column(String, nullable=False)  # "admit" or "reject"
    game_state_before = Column(Text, nullable=False)  # JSON: quotas, counts before decision
    game_state_after = Column(Text, nullable=False)   # JSON: quotas, counts after decision
    timestamp = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    game = relationship("GameDB", back_populates="decisions")

# Pydantic models for API integration
class GameDecisionCreate(BaseModel):
    game_id: str
    sequence_number: int
    person_attributes: Dict[str, bool]
    decision: str
    game_state_before: Dict[str, Any]
    game_state_after: Dict[str, Any]

class GameDecisionResponse(BaseModel):
    id: int
    game_id: str
    sequence_number: int
    person_attributes: Dict[str, bool]
    decision: str
    game_state_before: Dict[str, Any]
    game_state_after: Dict[str, Any]
    timestamp: datetime
    
    class Config:
        from_attributes = True

class GameResultCreate(BaseModel):
    id: str
    game_id: str
    scenario_name: str
    strategy_name: str
    admitted_count: int
    rejected_count: int
    efficiency: float
    final_counts: Dict[str, int]
    duration_seconds: Optional[float] = None

class GameResultResponse(BaseModel):
    id: str
    game_id: str
    scenario_name: str
    strategy_name: str
    admitted_count: int
    rejected_count: int
    efficiency: float
    final_counts: Dict[str, int]
    created_at: datetime
    duration_seconds: Optional[float] = None
    
    class Config:
        from_attributes = True

# Database utility functions
async def init_database():
    """Initialize database tables"""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

async def get_db():
    """Get database session"""
    async with async_session() as session:
        yield session

async def save_game_decision(session: AsyncSession, decision_data: GameDecisionCreate):
    """Save a decision to the database for ML training data"""
    db_decision = GameDecisionDB(
        game_id=decision_data.game_id,
        sequence_number=decision_data.sequence_number,
        person_attributes=json.dumps(decision_data.person_attributes),
        decision=decision_data.decision,
        game_state_before=json.dumps(decision_data.game_state_before),
        game_state_after=json.dumps(decision_data.game_state_after)
    )
    session.add(db_decision)
    await session.commit()
    return db_decision

async def save_game_result(session: AsyncSession, result_data: GameResultCreate):
    """Save completed game result to leaderboard"""
    db_result = GameResultDB(
        id=result_data.id,
        game_id=result_data.game_id,
        scenario_name=result_data.scenario_name,
        strategy_name=result_data.strategy_name,
        admitted_count=result_data.admitted_count,
        rejected_count=result_data.rejected_count,
        efficiency=result_data.efficiency,
        final_counts=json.dumps(result_data.final_counts),
        duration_seconds=result_data.duration_seconds
    )
    session.add(db_result)
    await session.commit()
    return db_result

async def get_leaderboard(session: AsyncSession, limit: int = 100) -> List[GameResultDB]:
    """Get leaderboard sorted by efficiency (for backwards compatibility)"""
    from sqlalchemy import select, desc
    
    stmt = select(GameResultDB).order_by(desc(GameResultDB.efficiency)).limit(limit)
    result = await session.execute(stmt)
    return result.scalars().all()

async def get_strategy_leaderboard(session: AsyncSession, limit: int = 100) -> List[GameResultDB]:
    """Get leaderboard sorted by rejection count (our primary metric)"""
    from sqlalchemy import select, asc
    
    stmt = select(GameResultDB).order_by(asc(GameResultDB.rejected_count)).limit(limit)
    result = await session.execute(stmt)
    return result.scalars().all()

async def get_game_training_data(session: AsyncSession, game_id: str) -> List[GameDecisionDB]:
    """Get all decisions for a game for ML training"""
    from sqlalchemy import select
    
    stmt = select(GameDecisionDB).where(GameDecisionDB.game_id == game_id).order_by(GameDecisionDB.sequence_number)
    result = await session.execute(stmt)
    return result.scalars().all()

async def get_strategy_performance(session: AsyncSession, strategy_name: str) -> Dict[str, Any]:
    """Get comprehensive performance stats for a strategy"""
    from sqlalchemy import select, func
    
    stmt = select(
        func.count(GameResultDB.id).label('total_games'),
        func.avg(GameResultDB.rejected_count).label('avg_rejections'),
        func.min(GameResultDB.rejected_count).label('best_rejections'),
        func.avg(GameResultDB.efficiency).label('avg_efficiency'),
        func.avg(GameResultDB.admitted_count).label('avg_admitted')
    ).where(GameResultDB.strategy_name == strategy_name)
    
    result = await session.execute(stmt)
    stats = result.first()
    
    return {
        'strategy_name': strategy_name,
        'total_games': stats.total_games or 0,
        'avg_rejections': float(stats.avg_rejections or 0),
        'best_rejections': int(stats.best_rejections or 0),
        'avg_efficiency': float(stats.avg_efficiency or 0),
        'avg_admitted': float(stats.avg_admitted or 0)
    }