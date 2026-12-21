"""Entry point: `python app.py` then open http://127.0.0.1:5000"""
import os
from pathlib import Path


def load_dotenv(path: Path) -> None:
    """Minimal .env reader (KEY=value lines). Never overrides variables already set."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        value = value.strip().strip('"').strip("'")
        if key and value and key not in os.environ:
            os.environ[key] = value


load_dotenv(Path(__file__).resolve().parent / ".env")

from splitwise_analytics.web import create_app  # noqa: E402  (after .env so config sees it)

app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"SplitwiseAnalytics running at http://127.0.0.1:{port}")
    app.run(host="127.0.0.1", port=port, debug=os.environ.get("FLASK_DEBUG") == "1")
