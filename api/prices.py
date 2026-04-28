import json
import redis.asyncio as redis
from typing import List, Annotated
from fastapi import APIRouter, HTTPException, Query, Depends, status
from sqlalchemy.orm import Session

from database import get_db
from config import settings
from auth import get_current_user
from services.price_service import PriceService
from schemas import LowestPriceResponse, PriceInterval
import orm_models

router = APIRouter(prefix="/prices", tags=["Prices"])

cache = redis.Redis(
    host=settings.REDIS_HOST,
    port=settings.REDIS_PORT,
    db=0,
    decode_responses=True
)

def _get_cache_key(aid: int, days: int) -> str:
    return f"lp:{days}:{aid}"

def _get_status_key(days: int) -> str:
    return f"lp_status:{days}"

def _map_to_response(item: orm_models.PriceRecord, days: int, source: str) -> LowestPriceResponse:
    return LowestPriceResponse(
        article_id=item.article_id,
        lowest_price=item.price,
        price_type=item.price_type,
        valid_interval=PriceInterval(
            start_date=item.start_date.isoformat(),
            end_date=item.end_date.isoformat() if item.end_date else None
        ),
        lookback_days=days,
        source=source
    )

@router.get("/lowest/{article_id}", response_model=LowestPriceResponse)
async def get_single_price(
    article_id: int,
    current_user: Annotated[str, Depends(get_current_user)],
    days: Annotated[int, Query(ge=1, le=40000)] = 30,
    db: Session = Depends(get_db)
):
    """Returns the lowest price for a specific article."""
    key = _get_cache_key(article_id, days)
    cached = await cache.get(key)
    if cached:
        data = json.loads(cached)
        data["source"] = "redis_cache"
        return LowestPriceResponse(**data)

    db_items = PriceService.get_lowest_prices(db, days, article_id=article_id)
    if not db_items:
        raise HTTPException(status_code=404, detail="No price records found.")

    res = _map_to_response(db_items[0], days, "live_calculation")
    await cache.setex(key, 3600, res.model_dump_json())
    return res

@router.get("/lowest", response_model=List[LowestPriceResponse])
async def get_all_prices(
    current_user: Annotated[str, Depends(get_current_user)],
    days: Annotated[int, Query(ge=1, le=40000)] = 30,
    db: Session = Depends(get_db)
):
    """Returns the lowest prices for all articles."""
    status_key = _get_status_key(days)
    pattern = f"lp:{days}:*"

    if await cache.exists(status_key):
        keys = await cache.keys(pattern)
        if keys:
            raw = await cache.mget(keys)
            results = []
            for v in raw:
                if v:
                    data = json.loads(v)
                    data["source"] = "redis_cache"
                    results.append(LowestPriceResponse(**data))
            return sorted(results, key=lambda x: x.article_id)

    db_items = PriceService.get_lowest_prices(db, days)
    output = []
    
    # Use explicit pipeline execution to avoid IDE confusion
    pipe = cache.pipeline()
    try:
        old_keys = await cache.keys(pattern)
        if old_keys:
            pipe.delete(*old_keys)

        for item in db_items:
            res = _map_to_response(item, days, "live_calculation")
            output.append(res)
            pipe.setex(_get_cache_key(item.article_id, days), 3600, res.model_dump_json())

        pipe.setex(status_key, 3600, "warmed")
        await pipe.execute()
    finally:
        await pipe.aclose()

    return sorted(output, key=lambda x: x.article_id)
