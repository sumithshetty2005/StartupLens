"""Development entrypoint for the StartupLens FastAPI service."""

import os

import uvicorn


def main() -> None:
    uvicorn.run(
        "src.server:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8000")),
        reload=os.getenv("RELOAD", "false").casefold() in {"1", "true", "yes"},
    )


if __name__ == "__main__":
    main()
