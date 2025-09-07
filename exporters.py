"""
Parquet export pipeline for club admission simulator ML training data.
Exports old decision records from SQLite to compressed Parquet files.
"""
import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Any

from archival_config import (
    ARCHIVE_DIR, BATCH_SIZE, RETENTION_DAYS, COMPRESSION_LEVEL, make_archive_path
)

logger = logging.getLogger(__name__)

# These imports will be available after pip install completes
try:
    import pyarrow as pa
    import pyarrow.parquet as pq
    PARQUET_AVAILABLE = True
except ImportError:
    logger.warning("PyArrow not available - Parquet export disabled")
    PARQUET_AVAILABLE = False

try:
    import zstandard as zstd
    ZSTD_AVAILABLE = True
except ImportError:
    logger.warning("Zstandard not available - falling back to default compression")
    ZSTD_AVAILABLE = False


async def export_old_decisions(database_url: str = "sqlite:///./club_admission.db") -> Dict[str, Any]:
    """
    Export old game decisions from SQLite to Parquet format.
    
    Returns:
        Dict with export statistics: rows_exported, files_created, bytes_saved
    """
    if not PARQUET_AVAILABLE:
        logger.error("Cannot export: PyArrow not installed")
        return {"error": "PyArrow not available"}
    
    from sqlalchemy import create_engine, text
    
    # Calculate cutoff date
    cutoff = datetime.utcnow() - timedelta(days=RETENTION_DAYS)
    logger.info(f"Exporting decisions older than {cutoff}")
    
    # Connect to database
    engine = create_engine(database_url.replace("sqlite:///", "sqlite:///./"))
    
    stats = {"rows_exported": 0, "files_created": 0, "bytes_saved": 0}
    
    try:
        with engine.connect() as conn:
            # Query old decisions
            query = text("""
                SELECT id, game_id, sequence_number, person_attributes, 
                       decision, game_state_before, game_state_after, timestamp
                FROM game_decisions 
                WHERE timestamp < :cutoff 
                ORDER BY timestamp
                LIMIT :batch_size
            """)
            
            result = conn.execute(query, {"cutoff": cutoff, "batch_size": BATCH_SIZE})
            rows = result.fetchall()
            
            if not rows:
                logger.info("No old decisions to export")
                return stats
            
            logger.info(f"Found {len(rows)} decisions to export")
            
            # Convert to columnar format for better compression
            decision_data = {
                "id": [],
                "game_id": [],
                "sequence_number": [],
                "decision": [],
                "timestamp": [],
                # Person attributes (normalized)
                "person_young": [],
                "person_well_dressed": [],
                # Game state before (key metrics only)
                "admitted_count_before": [],
                "rejected_count_before": [],
                "remaining_capacity_before": [],
                "young_needed_before": [],
                "well_dressed_needed_before": [],
                # Game state after (key metrics only)  
                "admitted_count_after": [],
                "rejected_count_after": [],
                "remaining_capacity_after": [],
                "young_needed_after": [],
                "well_dressed_needed_after": [],
            }
            
            # Process each row
            for row in rows:
                decision_data["id"].append(row[0])
                decision_data["game_id"].append(row[1]) 
                decision_data["sequence_number"].append(row[2])
                decision_data["decision"].append(row[4])
                decision_data["timestamp"].append(row[7])
                
                # Parse person attributes
                person_attrs = json.loads(row[3])
                decision_data["person_young"].append(person_attrs.get("young", False))
                decision_data["person_well_dressed"].append(person_attrs.get("well_dressed", False))
                
                # Parse game state before
                state_before = json.loads(row[5])
                decision_data["admitted_count_before"].append(state_before.get("admitted_count", 0))
                decision_data["rejected_count_before"].append(state_before.get("rejected_count", 0))
                decision_data["remaining_capacity_before"].append(state_before.get("remaining_capacity", 0))
                
                quotas_before = state_before.get("quotas", {})
                decision_data["young_needed_before"].append(quotas_before.get("young", {}).get("needed", 0))
                decision_data["well_dressed_needed_before"].append(quotas_before.get("well_dressed", {}).get("needed", 0))
                
                # Parse game state after
                state_after = json.loads(row[6])
                decision_data["admitted_count_after"].append(state_after.get("admitted_count", 0))
                decision_data["rejected_count_after"].append(state_after.get("rejected_count", 0))
                decision_data["remaining_capacity_after"].append(state_after.get("remaining_capacity", 0))
                
                quotas_after = state_after.get("quotas", {})
                decision_data["young_needed_after"].append(quotas_after.get("young", {}).get("needed", 0))
                decision_data["well_dressed_needed_after"].append(quotas_after.get("well_dressed", {}).get("needed", 0))
            
            # Create PyArrow table with optimal types
            table = pa.table({
                "id": pa.array(decision_data["id"], pa.int64()),
                "game_id": pa.array(decision_data["game_id"], pa.string()),
                "sequence_number": pa.array(decision_data["sequence_number"], pa.int32()),
                "decision": pa.array(decision_data["decision"], pa.string()),
                "timestamp": pa.array([datetime.fromisoformat(ts) for ts in decision_data["timestamp"]], pa.timestamp("us")),
                # Person attributes as booleans
                "person_young": pa.array(decision_data["person_young"], pa.bool_()),
                "person_well_dressed": pa.array(decision_data["person_well_dressed"], pa.bool_()),
                # Game states as int32 (sufficient for our ranges)
                "admitted_count_before": pa.array(decision_data["admitted_count_before"], pa.int32()),
                "rejected_count_before": pa.array(decision_data["rejected_count_before"], pa.int32()),
                "remaining_capacity_before": pa.array(decision_data["remaining_capacity_before"], pa.int32()),
                "young_needed_before": pa.array(decision_data["young_needed_before"], pa.int32()),
                "well_dressed_needed_before": pa.array(decision_data["well_dressed_needed_before"], pa.int32()),
                "admitted_count_after": pa.array(decision_data["admitted_count_after"], pa.int32()),
                "rejected_count_after": pa.array(decision_data["rejected_count_after"], pa.int32()),
                "remaining_capacity_after": pa.array(decision_data["remaining_capacity_after"], pa.int32()),
                "young_needed_after": pa.array(decision_data["young_needed_after"], pa.int32()),
                "well_dressed_needed_after": pa.array(decision_data["well_dressed_needed_after"], pa.int32()),
            })
            
            # Generate output path
            first_timestamp = decision_data["timestamp"][0]
            out_path = make_archive_path(first_timestamp)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Write to Parquet with compression
            compression = "zstd" if ZSTD_AVAILABLE else "snappy"
            pq.write_table(
                table,
                out_path,
                compression=compression,
                compression_level=COMPRESSION_LEVEL if compression == "zstd" else None,
                use_dictionary=True,  # Great for string columns
                write_statistics=True,  # Enable predicate pushdown
            )
            
            file_size = out_path.stat().st_size
            logger.info(f"Exported {len(rows)} decisions to {out_path} ({file_size:,} bytes)")
            
            # Delete exported rows from SQLite
            delete_query = text("DELETE FROM game_decisions WHERE id IN :ids")
            conn.execute(delete_query, {"ids": tuple(row[0] for row in rows)})
            conn.commit()
            
            stats = {
                "rows_exported": len(rows),
                "files_created": 1,
                "bytes_saved": file_size,
                "archive_path": str(out_path)
            }
            
            logger.info(f"Export complete: {stats}")
            return stats
            
    except Exception as e:
        logger.error(f"Export failed: {e}", exc_info=True)
        return {"error": str(e)}


def get_archive_stats() -> Dict[str, Any]:
    """Get statistics about archived data"""
    if not ARCHIVE_DIR.exists():
        return {"total_files": 0, "total_size_bytes": 0}
    
    files = list(ARCHIVE_DIR.rglob("*.parquet"))
    total_size = sum(f.stat().st_size for f in files)
    
    return {
        "total_files": len(files),
        "total_size_bytes": total_size,
        "total_size_mb": round(total_size / 1024 / 1024, 2),
        "oldest_file": min((f.stat().st_mtime for f in files), default=None),
        "newest_file": max((f.stat().st_mtime for f in files), default=None),
    }