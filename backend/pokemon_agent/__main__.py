"""Run the backend: `python -m pokemon_agent`."""
from __future__ import annotations

import uvicorn

from .config import BACKEND_HOST, BACKEND_PORT


def main() -> None:
    uvicorn.run(
        "pokemon_agent.api:app",
        host=BACKEND_HOST,
        port=BACKEND_PORT,
        reload=False,
        log_level="info",
    )


if __name__ == "__main__":
    main()
