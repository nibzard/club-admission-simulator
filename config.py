"""Configuration settings for the club admission simulator."""

class Config:
    # Server settings
    API_HOST = "127.0.0.1"
    API_PORT = 8000
    
    # Simulation settings
    DEFAULT_GAMES_PER_STRATEGY = 20
    DEFAULT_TARGET_CAPACITY = 1000
    DEFAULT_MAX_REJECTIONS = 20000
    
    # Scenario settings
    DEFAULT_YOUNG_QUOTA = 600
    DEFAULT_WELL_DRESSED_QUOTA = 600
    DEFAULT_YOUNG_FREQUENCY = 0.323
    DEFAULT_WELL_DRESSED_FREQUENCY = 0.323
    DEFAULT_CORRELATION = 0.183
    
    # Strategy settings
    ADAPTIVE_THRESHOLD = 0.7

# API URL for client
API_URL = f"http://{Config.API_HOST}:{Config.API_PORT}"
