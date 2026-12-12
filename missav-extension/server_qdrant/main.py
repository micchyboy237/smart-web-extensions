import argparse

import uvicorn
from app.routes import facets, search
from fastapi import FastAPI

app = FastAPI(
    title="MissAV Qdrant API", description="API for JAV Videos Qdrant Collection"
)

app.include_router(search.router)
app.include_router(facets.router)


@app.get("/")
def read_root():
    return {"message": "Welcome to MissAV Qdrant API"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Run the FastAPI server with custom host and port."
    )
    parser.add_argument(
        "--host", type=str, default="0.0.0.0", help="Host to run the server on"
    )
    parser.add_argument(
        "--port", type=int, default=8000, help="Port to run the server on"
    )
    args = parser.parse_args()

    # Using 'main:app' string allows uvicorn to properly handle reloading
    # reload_dirs ensures that changes in the 'app' folder trigger a restart
    uvicorn.run(
        "main:app",
        host=args.host,
        port=args.port,
        reload=True,
        reload_dirs=["app", "routes"],
    )
