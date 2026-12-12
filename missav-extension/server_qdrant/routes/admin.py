from db import get_qdrant_client
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from qdrant_client import QdrantClient
from schemas import MigrationRequest
from services.jav_video_service import JavVideoService

router = APIRouter(prefix="/admin", tags=["Admin"])


@router.post("/migrate")
async def trigger_migration(
    request: MigrationRequest,
    background_tasks: BackgroundTasks,
    client: QdrantClient = Depends(get_qdrant_client),
):
    service = JavVideoService(client)

    def run_migration(codes):
        try:
            service.migrate_videos(codes)
        except Exception as e:
            print(f"Migration failed: {e}")

    # Run migration in background to avoid blocking the API
    background_tasks.add_task(run_migration, request.codes)

    return {"status": "accepted", "message": "Migration started in background"}


@router.post("/create-collection")
async def create_collection(
    recreate: bool = False, client: QdrantClient = Depends(get_qdrant_client)
):
    service = JavVideoService(client)
    try:
        service.create_collection(recreate=recreate)
        return {
            "status": "success",
            "message": f"Collection {'recreated' if recreate else 'created'}",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
