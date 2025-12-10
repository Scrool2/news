from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, delete, func, or_, desc
from sqlalchemy.orm import selectinload
from typing import List, Optional

from app.models import Article, ReadHistory
from app.schemas import ArticleCreate, ArticleUpdate, ArticleFilter


async def create_article(db: AsyncSession, article: ArticleCreate):
    db_article = Article(**article.model_dump())
    db.add(db_article)
    await db.commit()
    await db.refresh(db_article)
    return db_article


async def get_article(db: AsyncSession, article_id: int):
    result = await db.execute(
        select(Article)
        .options(selectinload(Article.source))
        .where(Article.id == article_id)
    )
    return result.scalar_one_or_none()


async def get_articles(
        db: AsyncSession,
        filter_params: ArticleFilter,
        user_id: Optional[int] = None
) -> List[Article]:
    query = select(Article).options(selectinload(Article.source))

    if filter_params.category:
        query = query.where(Article.category == filter_params.category)

    if filter_params.source_id:
        query = query.where(Article.source_id == filter_params.source_id)

    if filter_params.start_date:
        query = query.where(Article.published_at >= filter_params.start_date)

    if filter_params.end_date:
        query = query.where(Article.published_at <= filter_params.end_date)

    if filter_params.search:
        search_term = f"%{filter_params.search}%"
        query = query.where(
            or_(
                Article.title.ilike(search_term),
                Article.summary.ilike(search_term)
            )
        )

    query = query.order_by(desc(Article.published_at))
    query = query.offset(filter_params.offset).limit(filter_params.limit)

    result = await db.execute(query)
    articles = result.scalars().all()

    if user_id:
        # Получаем прочитанные статьи пользователя
        read_query = select(ReadHistory.article_id).where(ReadHistory.user_id == user_id)
        read_result = await db.execute(read_query)
        read_article_ids = {row[0] for row in read_result}

        for article in articles:
            article.is_read = article.id in read_article_ids

    return articles


async def update_article(
        db: AsyncSession,
        article_id: int,
        article_update: ArticleUpdate
):
    update_data = article_update.model_dump(exclude_unset=True)

    if not update_data:
        return await get_article(db, article_id)

    await db.execute(
        update(Article)
        .where(Article.id == article_id)
        .values(**update_data)
    )
    await db.commit()

    return await get_article(db, article_id)


async def delete_article(db: AsyncSession, article_id: int) -> bool:
    result = await db.execute(
        delete(Article).where(Article.id == article_id)
    )
    await db.commit()
    return result.rowcount > 0


async def get_articles_count(db: AsyncSession, filter_params: ArticleFilter) -> int:
    query = select(func.count()).select_from(Article)

    if filter_params.category:
        query = query.where(Article.category == filter_params.category)

    if filter_params.source_id:
        query = query.where(Article.source_id == filter_params.source_id)

    result = await db.execute(query)
    return result.scalar()