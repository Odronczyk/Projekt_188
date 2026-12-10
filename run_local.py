"""Run using an ordinary venv or an optional task-local dependency directory."""
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
if (root / '.deps').exists():
    sys.path.insert(0, str(root / '.deps'))
if __name__ == '__main__':
    import uvicorn
    uvicorn.run('app.main:app', host='127.0.0.1', port=8188, access_log=False)
