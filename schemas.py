import pandas as pd
from pydantic import BaseModel, Field, field_validator, ConfigDict
from datetime import datetime, date
from typing import Any, Optional, List

# --- HELPERS ---

def multi_format_date(v: Any) -> Optional[date]:
    """Parses various date formats from legacy CSV systems."""
    if v is None or (isinstance(v, str) and v.lower() in ("null", "nan", "")):
        return None
    
    if isinstance(v, float) and pd.isna(v):
        return None

    if isinstance(v, str):
        # Support both ISO and common Dutch/European formats
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y"):
            try:
                return datetime.strptime(v, fmt).date()
            except ValueError:
                continue
    elif isinstance(v, (datetime, date)):
        return v.date() if hasattr(v, 'date') else v
    return v

# --- INPUT MODELS (CSV Ingestion) ---

class RawPriceRecord(BaseModel):
    """Maps to prices.csv columns."""
    article_id: int = Field(..., alias="ArtikelNummer")
    start_date: date = Field(..., alias="IngangsDatumPrijs")
    end_date: Optional[date] = Field(None, alias="EindDatumPrijs")
    price: float = Field(..., alias="Prijs")

    @field_validator("start_date", "end_date", mode="before")
    @classmethod
    def parse_dates(cls, v: Any):
        return multi_format_date(v)

class RawPromoRecord(BaseModel):
    """Maps to promos.csv columns."""
    article_id: int = Field(..., alias="ArtikelNummer")
    start_date: date = Field(..., alias="StartDatumPromotie")
    end_date: Optional[date] = Field(None, alias="EindDatumPromotie")
    promo_price: float = Field(..., alias="VoorPrijs")
    status: int = Field(..., alias="Status")

    @field_validator("start_date", "end_date", mode="before")
    @classmethod
    def parse_dates(cls, v: Any):
        return multi_format_date(v)

# --- OUTPUT MODELS (API Response) ---

class PriceInterval(BaseModel):
    start_date: str = Field(..., alias="from")
    end_date: Optional[str] = Field(None, alias="to")

    @field_validator("end_date", mode="before")
    @classmethod
    def handle_null_as_active(cls, v: Any):
        """Displays None as 'Active' in the API output for better UX."""
        if v is None:
            return "Active"
        return str(v)

    model_config = ConfigDict(populate_by_name=True, from_attributes=True)

class LowestPriceResponse(BaseModel):
    article_id: int
    lowest_price: float
    price_type: str
    valid_interval: PriceInterval
    lookback_days: int
    source: str = "live_calculation"
