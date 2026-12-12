"""Run the RenalGuard AI API with ``python -m renalguard``."""
from __future__ import annotations

import uvicorn

from .config import get_settings


def main() -> None:
    settings = get_settings()
    settings.ensure_dirs()
    uvicorn.run("renalguard.api.app:app", host="127.0.0.1", port=8000, reload=False)


if __name__ == "__main__":
    main()
