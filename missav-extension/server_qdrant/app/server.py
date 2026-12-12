from app.routes import facets, search
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware


def create_app() -> FastAPI:
    app = FastAPI(
        title="MissAV Qdrant API", description="API for JAV Videos Qdrant Collection"
    )

    # Add CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # Allows all origins
        allow_credentials=True,
        allow_methods=["*"],  # Allows all methods
        allow_headers=["*"],  # Allows all headers
    )

    app.include_router(search.router)
    app.include_router(facets.router)

    @app.get("/")
    def read_root():
        return {"message": "Welcome to MissAV Qdrant API"}

    return app


app = create_app()
