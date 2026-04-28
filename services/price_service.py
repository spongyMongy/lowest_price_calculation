import logging
from sqlalchemy.orm import Session
from sqlalchemy import or_
from datetime import date, timedelta
from typing import List, Optional

from orm_models import PriceRecord
from config import settings

logger = logging.getLogger(__name__)

class PriceService:
    @staticmethod
    def get_lowest_prices(db: Session, days_back: int, article_id: Optional[int] = None) -> List[PriceRecord]:
        """
        Retrieves the lowest price record for articles within the lookback window.
        """
        ref_date = date.fromisoformat(settings.REFERENCE_DATE)
        limit_date = ref_date - timedelta(days=days_back)

        # Lead Engineer Move: Use DISTINCT ON to let Postgres handle deduplication.
        # SQLite (used in tests) doesn't support DISTINCT ON, so we fallback to manual deduplication.
        is_postgres = db.bind.dialect.name == 'postgresql'
        
        query = db.query(PriceRecord).filter(
            PriceRecord.start_date <= ref_date,
            or_(
                PriceRecord.end_date >= limit_date,
                PriceRecord.end_date.is_(None)
            )
        )

        if is_postgres:
            query = query.distinct(PriceRecord.article_id)

        if article_id:
            query = query.filter(PriceRecord.article_id == article_id)

        # We order by article_id (required by DISTINCT ON), 
        # then price (ASC) to get the lowest, 
        # then start_date (DESC) as a tie-breaker.
        results = query.order_by(
            PriceRecord.article_id,
            PriceRecord.price.asc(),
            PriceRecord.start_date.desc()
        ).all()
        
        if is_postgres:
            return results
        
        # Manual deduplication for SQLite
        final_results = {}
        for r in results:
            if r.article_id not in final_results:
                final_results[r.article_id] = r
        
        return list(final_results.values())
