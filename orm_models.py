from sqlalchemy import Column, Integer, Float, Date, String, Index
from database import Base

class PriceRecord(Base):
    __tablename__ = "prices"

    id = Column(Integer, primary_key=True, index=True)
    article_id = Column(Integer, index=True)
    price = Column(Float)
    start_date = Column(Date)
    end_date = Column(Date)
    price_type = Column(String) # 'regular' or 'promotion'

    # Lead Engineer Move: Composite index for the lookback query
    __table_args__ = (
        Index('ix_article_lookup', 'article_id', 'price', 'start_date', 'end_date'),
    )