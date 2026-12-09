"""Repository paths and global constants shared by every pipeline step."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
RAW = DATA / "raw"
PROCESSED = DATA / "processed"
REGISTRY = DATA / "datasets.json"
RESULTS = ROOT / "results"
REPORTS = ROOT / "reports"
ARTIFACTS = ROOT / "artifacts"
CHECKPOINTS = ARTIFACTS / "checkpoints"
BUNDLE = ARTIFACTS / "bundle"
PREDICTIONS = ARTIFACTS / "predictions"

SEED = 0
VERSION = "2026.12.0"
MEAN = [0.485, 0.456, 0.406]
STD = [0.229, 0.224, 0.225]
