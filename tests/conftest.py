import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMP = ROOT / "custom_components" / "dewarmte_stooklijn"
sys.path.insert(0, str(COMP))
sys.path.insert(0, str(COMP / "dashboard"))
