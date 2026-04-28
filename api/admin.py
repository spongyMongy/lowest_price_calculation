import redis.asyncio as redis
import logging
from typing import Annotated
from fastapi import APIRouter, HTTPException, Depends, status
from sqlalchemy.orm import Session

from database import get_db
from config import settings
from auth import get_current_user
from services.ingestion_service import IngestionService

router = APIRouter(prefix="/admin", tags=["Admin"])
logger = logging.getLogger(__name__)

cache = redis.Redis(
    host=settings.REDIS_HOST,
    port=settings.REDIS_PORT,
    db=0,
    decode_responses=True
)

@router.post("/seed", status_code=status.HTTP_201_CREATED)
async def trigger_seed(
    current_user: Annotated[str, Depends(get_current_user)],
    db: Session = Depends(get_db)
):
    """Triggers CSV ingestion and invalidates cache."""
    try:
        count = IngestionService.seed_db_from_csv(db, "prices.csv", "promos.csv", force=True)
        
        # Surgical Cache Invalidation
        keys = await cache.keys("lp:*")
        if keys:
            await cache.delete(*keys)
            
        return {
            "status": "success", 
            "message": f"Database seeded with {count} records and cache invalidated."
        }
    except Exception as e:
        logger.error(f"Seed failed: {e}")
        raise HTTPException(status_code=500, detail=f"Data ingestion failed: {str(e)}")
