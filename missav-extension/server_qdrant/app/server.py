from app.routes import codes, facets, search, topics, video
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware


def create_app() -> FastAPI:
    app = FastAPI(
        title="MissAV Qdrant API", description="API for JAV Videos Qdrant Collection"
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(search.router)
    app.include_router(facets.router)
    app.include_router(video.router)
    app.include_router(topics.router)
    app.include_router(codes.router)

    @app.get("/")
    def read_root():
        return {"message": "Welcome to MissAV Qdrant API"}

    return app


app = create_app()
