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
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
