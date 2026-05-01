from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
DXF_DIR = BASE_DIR / "dxf"
DATA_DIR = BASE_DIR / "data"
ARTIFACTS_DIR = DATA_DIR / "jobs"
DB_PATH = DATA_DIR / "sheetmetal.db"
LEGACY_PARTS_FILE = BASE_DIR / "parts.yaml"
PART_CLEARANCE_MM = 5.0
EDGE_CLEARANCE_MM = 10.0
ROTATION_STEP_DEG = 15
