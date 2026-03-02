import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.api.app import app  

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "server:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        reload_dirs=["src"],
        log_level="info",
    )
