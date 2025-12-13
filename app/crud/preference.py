from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from typing import List

from app.models import UserPreference, Article, ReadHistory
from app.schemas import UserPreferenceCreate, ArticleCategory


async def get_user_preferences(db: AsyncSession, user_id: int) -> List[UserPreference]:
    result = await db.execute(
        select(UserPreference)
        .where(UserPreference.user_id == user_id)
        .order_by(desc(UserPreference.weight))
    )
    return result.scalars().all()


async def update_user_preference(
        db: AsyncSession,
        user_id: int,
        preference: UserPreferenceCreate
):
    # Проверяем существующую запись
    result = await db.execute(
        select(UserPreference).where(
            UserPreference.user_id == user_id,
            UserPreference.category == preference.category
        )
    )
    existing = result.scalar_one_or_none()

    if existing:
        existing.weight = preference.weight
        await db.commit()
        await db.refresh(existing)
        return existing
    else:
        db_preference = UserPreference(
            user_id=user_id,
            category=preference.category,
            weight=preference.weight
        )
        db.add(db_preference)
        await db.commit()
        await db.refresh(db_preference)
        return db_preference


async def get_user_read_articles(db: AsyncSession, user_id: int) -> List[int]:
    result = await db.execute(
        select(ReadHistory.article_id).where(ReadHistory.user_id == user_id)
    )
    return [row[0] for row in result]


async def remove_from_read_history(
        db: AsyncSession,
        user_id: int,
        article_id: int
) -> bool:
    result = await db.execute(
        select(ReadHistory).where(
            ReadHistory.user_id == user_id,
            ReadHistory.article_id == article_id
        )
    )
    history_entry = result.scalar_one_or_none()

    if history_entry:
        await db.delete(history_entry)
        await db.commit()
        return True

    return False


async def get_personalized_feed(
        db: AsyncSession,
        user_id: int,
        limit: int = 20
) -> List[Article]:
    preferences = await get_user_preferences(db, user_id)

    read_articles = await get_user_read_articles(db, user_id)

    pref_dict = {ArticleCategory.GENERAL: 0.1}
    for pref in preferences:
        pref_dict[pref.category] = pref.weight

    from sqlalchemy import case
    query = (
        select(Article)
        .where(~Article.id.in_(read_articles) if read_articles else True)
        .order_by(
            desc(
                case(pref_dict, value=Article.category, else_=0.1)
            ),
            desc(Article.published_at)
        )
        .limit(limit)
    )

    result = await db.execute(query)
    return result.scalars().all()