"""Central configuration for the deals, valuation and FDD suite."""
from pathlib import Path
import os

PROJECT_ROOT = Path(__file__).resolve().parent
DATA_RAW_DIR = PROJECT_ROOT / "data" / "raw"
DATA_SEC_CACHE_DIR = PROJECT_ROOT / "data" / "sec_cache"
DATA_PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
FIGURES_DIR = PROJECT_ROOT / "outputs" / "figures"
REPORTS_DIR = PROJECT_ROOT / "outputs" / "reports"

TARGET_TICKER = "LEA"
TARGET_CIK = "0000842162"
PEER_TICKERS = ["ADNT", "APTV", "ALV", "BWA", "DAN", "VC", "GNTX"]
ALL_TICKERS = [TARGET_TICKER] + PEER_TICKERS

N_SIMULATIONS = 5000
RANDOM_SEED = 42
SEC_USER_AGENT = os.getenv("SEC_USER_AGENT", "DealsValuationFDDSuite research-portfolio@example.com")
SEC_RATE_LIMIT_SECONDS = 0.15

for directory in (DATA_RAW_DIR, DATA_SEC_CACHE_DIR, DATA_PROCESSED_DIR, FIGURES_DIR, REPORTS_DIR):
    directory.mkdir(parents=True, exist_ok=True)

PALETTE = {
    "navy": "#12324A",
    "blue": "#2F75B5",
    "teal": "#3AAFA9",
    "gold": "#D6A84B",
    "red": "#C44E52",
    "green": "#4F8A65",
    "gray": "#687780",
    "sky": "#38BDF8",
    "amber": "#F59E0B",
    "emerald": "#22C55E",
    "purple": "#A855F7",
    "light": "#EAF0F3",
}

MATPLOTLIB_STYLE = {
    "figure.dpi": 300,
    "savefig.dpi": 300,
    "font.family": "DejaVu Sans",
    "axes.titleweight": "bold",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.alpha": 0.25,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
}
