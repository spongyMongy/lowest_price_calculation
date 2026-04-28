import logging
import pandas as pd
from sqlalchemy.orm import Session

import orm_models
from schemas import RawPriceRecord, RawPromoRecord

logger = logging.getLogger(__name__)

class IngestionService:
    @staticmethod
    def seed_db_from_csv(db: Session, prices_path: str, promos_path: str, force: bool = False):
        """
        Ingests data from CSV files into the database with validation.
        """
        if not force and db.query(orm_models.PriceRecord).first():
            logger.info("Data already exists. Skipping seed.")
            return

        if force:
            logger.info("Clearing existing records...")
            db.query(orm_models.PriceRecord).delete()
            db.commit()

        records = []

        # 1. Process Regular Prices
        try:
            df_reg = pd.read_csv(prices_path)
            for row in df_reg.to_dict(orient="records"):
                # Skip rows where core identifiers are missing (e.g., empty rows at end of CSV)
                if pd.isna(row.get("ArtikelNummer")) or pd.isna(row.get("IngangsDatumPrijs")):
                    continue
                try:
                    p = RawPriceRecord(**row)
                    records.append(orm_models.PriceRecord(
                        article_id=p.article_id,
                        price=p.price,
                        start_date=p.start_date,
                        end_date=p.end_date,
                        price_type="regular"
                    ))
                except Exception as e:
                    logger.warning(f"Invalid price row: {e}")
        except Exception as e:
            logger.error(f"Failed to read prices CSV: {e}")

        # 2. Process Promo Prices
        try:
            df_promo = pd.read_csv(promos_path)
            for row in df_promo.to_dict(orient="records"):
                if pd.isna(row.get("ArtikelNummer")) or pd.isna(row.get("StartDatumPromotie")):
                    continue
                try:
                    p = RawPromoRecord(**row)
                    if p.status == 10:
                        records.append(orm_models.PriceRecord(
                            article_id=p.article_id,
                            price=p.promo_price,
                            start_date=p.start_date,
                            end_date=p.end_date,
                            price_type="promotion"
                        ))
                except Exception as e:
                    logger.warning(f"Invalid promo row: {e}")
        except Exception as e:
            logger.error(f"Failed to read promos CSV: {e}")

        if records:
            db.bulk_save_objects(records)
            db.commit()
            logger.info(f"Successfully seeded {len(records)} records.")
        
        return len(records)
