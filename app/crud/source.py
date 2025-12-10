from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import List, Optional

from app.models import NewsSource
from app.schemas import NewsSourceCreate

async def create_news_source(db: AsyncSession, source: NewsSourceCreate):
    db_source = NewsSource(**source.model_dump())
    db.add(db_source)
    await db.commit()
    await db.refresh(db_source)
    return db_source

async def get_news_sources(db: AsyncSession, skip: int = 0, limit: int = 100) -> List[NewsSource]:
    result = await db.execute(
        select(NewsSource)
        .offset(skip)
        .limit(limit)
        .order_by(NewsSource.name)
    )
    return result.scalars().all()

async def get_news_source(db: AsyncSession, source_id: int) -> Optional[NewsSource]:
    result = await db.execute(
        select(NewsSource).where(NewsSource.id == source_id)
    )
    return result.scalar_one_or_none()