import sys
from pathlib import Path

# Add quran-backend to sys.path so `app.*` imports resolve in Vercel's serverless runtime
BACKEND_DIR = Path(__file__).resolve().parent.parent / "quran-backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402, F401
