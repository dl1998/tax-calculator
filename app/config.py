"""Application configuration."""
from pathlib import Path

# Storage path for JSON file
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
TRANSACTIONS_FILE = DATA_DIR / "transactions.json"

# Ensure data directory exists
DATA_DIR.mkdir(parents=True, exist_ok=True)
