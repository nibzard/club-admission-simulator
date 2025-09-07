"""
Configuration for Parquet archival pipeline
"""
from pathlib import Path

# Archive configuration
ARCHIVE_DIR = Path(__file__).parent / "data" / "archive"
BATCH_SIZE = 1000          # rows per export batch
RETENTION_DAYS = 7         # keep raw data in SQLite this long
COMPRESSION_LEVEL = 10     # Zstd compression level (1-22, 10 is good balance)

# Export schedule  
EXPORT_INTERVAL_HOURS = 24   # how often to run export (daily archival)
MISFIRE_GRACE_TIME = 3600    # seconds to allow for late execution (1 hour)

# File naming
def make_archive_path(timestamp_str: str) -> Path:
    """Generate archive file path based on timestamp"""
    from datetime import datetime
    t = datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
    return ARCHIVE_DIR / f"{t:%Y/%m/%d}/decisions-{t:%H%M%S}.parquet"