from fastapi import FastAPI
from routes import admin, facets, search

app = FastAPI(
    title="MissAV Qdrant API", description="API for JAV Videos Qdrant Collection"
)

# Include routers
app.include_router(search.router)
app.include_router(facets.router)
app.include_router(admin.router)


@app.get("/")
def read_root():
    return {"message": "Welcome to MissAV Qdrant API"}


if __name__ == "__main__":
    import argparse

    import uvicorn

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

    import uvicorn

    uvicorn.run(
        app,
        host=args.host,
        port=args.port,
        # reload=True,
        # reload_dirs=[
        #     "services",
        #     "routes",
        # ],
    )
