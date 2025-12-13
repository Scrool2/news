from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException, BackgroundTasks, status
from fastapi.middleware.cors import CORSMiddleware
from select import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.auth.auth import get_password_hash
from typing import List

from app import schemas
from app.database import engine, Base, get_db
from app.auth.auth import (
    get_current_user,
    get_current_active_user,
    get_current_admin_user,
    authenticate_user,
    create_access_token
)
from app.models import User, NewsSource
from app.crud import (
    user as crud_user,
    article as crud_article,
    preference as crud_preference,
    source as crud_source
)
from app.parser.rss_parser import RSSParser, RUSSIA_SOURCES


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("🚀 Starting NewsHub API...")

    try:
        # Создаем таблицы
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        print("✅ Database tables created")

        # Добавляем начальные источники
        async with AsyncSession(engine) as db:
            sources = await crud_source.get_news_sources(db)

            if not sources:
                print("📝 Adding default news sources...")
                for source_data in RUSSIA_SOURCES:
                    source = NewsSource(
                        name=source_data["name"],
                        url=source_data["url"],
                        category=source_data["category"],
                        language=source_data["language"]
                    )
                    db.add(source)
                await db.commit()
                print(f"✅ Added {len(RUSSIA_SOURCES)} sources")
            else:
                print(f"✅ Found {len(sources)} existing sources")

            print("👑 Checking for admin user...")

            from sqlalchemy import select as sa_select

            result = await db.execute(
                sa_select(User).where(User.email == "admin@gmail.com")
            )
            admin = result.scalar_one_or_none()

            if not admin:
                print("📝 Creating default admin user...")
                hashed_password = get_password_hash("12345")

                admin_user = User(
                    email="admin@gmail.com",
                    username="admin",
                    hashed_password=hashed_password,
                    role="admin",
                    is_active=True
                )
                db.add(admin_user)
                await db.commit()
                print("✅ Admin user created: admin@gmail.com / Admin123!")
                print("⚠️  WARNING: Change password after first login!")
            else:
                print(f"✅ Admin already exists: {admin.email}")

        print("✅ Initialization complete")
        yield

    except Exception as e:
        print(f"❌ Startup error: {e}")
        raise

    finally:
        print("👋 Shutting down...")
        await engine.dispose()
        print("✅ Resources released")


# Создаем приложение
app = FastAPI(
    title="NewsHub API",
    description="News aggregation API with personalization",
    version="2.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc"
)

# Настраиваем CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Вспомогательные функции
async def parse_source_background(
        db: AsyncSession,
        parser: RSSParser,
        source_id: int,
        rss_url: str
):
    try:
        saved_count = await parser.parse_and_save_articles(db, source_id, rss_url)
        print(f"📰 Saved {saved_count} articles from {rss_url}")
    except Exception as e:
        print(f"❌ Error parsing {rss_url}: {e}")
    finally:
        await parser.close()


# Основные эндпоинты
@app.get("/")
async def root():
    return {
        "message": "Welcome to NewsHub API",
        "version": "2.0.0",
        "docs": "/docs",
        "health": "/health"
    }


@app.get("/health")
async def health_check():
    from datetime import datetime
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat()
    }


# Аутентификация
@app.post("/api/auth/register", response_model=schemas.UserResponse)
async def register(
        user: schemas.UserCreate,
        db: AsyncSession = Depends(get_db)
):
    db_user = await crud_user.get_user_by_email(db, email=user.email)
    if db_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )

    db_user = await crud_user.get_user_by_username(db, username=user.username)
    if db_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already taken"
        )

    return await crud_user.create_user(db, user=user)


@app.post("/api/auth/login")
async def login(
        login_data: schemas.UserLogin,
        db: AsyncSession = Depends(get_db)
):
    user = await authenticate_user(db, login_data.email, login_data.password)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password"
        )

    access_token = create_access_token(data={"sub": user.email})

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": schemas.UserResponse.model_validate(user)
    }


@app.get("/api/auth/me", response_model=schemas.UserResponse)
async def read_users_me(current_user: User = Depends(get_current_active_user)):
    return current_user


# Статьи (доступны всем авторизованным пользователям)
@app.get("/api/articles/", response_model=List[schemas.ArticleResponse])
async def read_articles(
        filter_params: schemas.ArticleFilter = Depends(),
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_active_user)
):
    return await crud_article.get_articles(db, filter_params, current_user.id)


@app.get("/api/articles/{article_id}", response_model=schemas.ArticleResponse)
async def read_article(
        article_id: int,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_active_user)
):
    article = await crud_article.get_article(db, article_id)
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    return article


# Админские эндпоинты для статей
@app.post("/api/articles/", response_model=schemas.ArticleResponse)
async def create_article_endpoint(
        article: schemas.ArticleCreate,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_admin_user)
):
    return await crud_article.create_article(db, article)


@app.put("/api/articles/{article_id}", response_model=schemas.ArticleResponse)
async def update_article_endpoint(
        article_id: int,
        article_update: schemas.ArticleUpdate,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_admin_user)
):
    article = await crud_article.update_article(db, article_id, article_update)
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")
    return article


@app.delete("/api/articles/{article_id}")
async def delete_article_endpoint(
        article_id: int,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_admin_user)
):
    success = await crud_article.delete_article(db, article_id)
    if not success:
        raise HTTPException(status_code=404, detail="Article not found")
    return {"message": "Article deleted successfully"}


# Предпочтения пользователя
@app.get("/api/user/preferences", response_model=List[schemas.UserPreferenceResponse])
async def get_preferences(
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_active_user)
):
    return await crud_preference.get_user_preferences(db, current_user.id)


@app.post("/api/user/preferences", response_model=schemas.UserPreferenceResponse)
async def update_preference(
        preference: schemas.UserPreferenceCreate,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_active_user)
):
    return await crud_preference.update_user_preference(db, current_user.id, preference)


# Персонализированная лента
@app.get("/api/feed/personal", response_model=List[schemas.ArticleResponse])
async def get_personalized_feed(
        limit: int = 20,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_active_user)
):
    articles = await crud_preference.get_personalized_feed(db, current_user.id, limit)
    return articles


# История чтения
@app.post("/api/articles/{article_id}/read")
async def mark_as_read(
        article_id: int,
        read_time: int = None,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_active_user)
):
    from app.crud.preference import get_user_read_articles

    # Проверяем, читал ли пользователь уже эту статью
    read_articles = await get_user_read_articles(db, current_user.id)
    if article_id in read_articles:
        return {"message": "Article already marked as read"}

    # Добавляем в историю чтения
    from app.models import ReadHistory
    history = ReadHistory(
        user_id=current_user.id,
        article_id=article_id,
        read_time_seconds=read_time
    )
    db.add(history)
    await db.commit()

    return {"message": "Article marked as read"}


@app.delete("/api/articles/{article_id}/unread")
async def mark_article_as_unread(
        article_id: int,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_active_user)
):
    success = await crud_preference.remove_from_read_history(
        db, current_user.id, article_id
    )

    if success:
        return {"message": "Article removed from read history"}
    else:
        raise HTTPException(
            status_code=404,
            detail="Article not found in read history"
        )


# Источники новостей
@app.get("/api/sources/", response_model=List[schemas.NewsSourceResponse])
async def read_sources(
        skip: int = 0,
        limit: int = 100,
        db: AsyncSession = Depends(get_db)
):
    return await crud_source.get_news_sources(db, skip=skip, limit=limit)


@app.post("/api/sources/", response_model=schemas.NewsSourceResponse)
async def create_source(
        source: schemas.NewsSourceCreate,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_admin_user)
):
    return await crud_source.create_news_source(db, source)


# Парсинг новостей
@app.post("/api/parser/sync-all")
async def sync_all_sources(
        background_tasks: BackgroundTasks,
        db: AsyncSession = Depends(get_db),
        current_user: User = Depends(get_current_admin_user)
):
    sources = await crud_source.get_news_sources(db)

    if not sources:
        raise HTTPException(
            status_code=400,
            detail="No news sources found"
        )

    # Запускаем парсинг в фоне
    for source in sources:
        if source.url:
            parser = RSSParser()
            background_tasks.add_task(
                parse_source_background,
                db=db,
                parser=parser,
                source_id=source.id,
                rss_url=source.url
            )

    return {"message": f"Started parsing {len(sources)} sources"}


@app.get("/api/parser/status")
async def get_parser_status():
    return {
        "status": "available",
        "sources_count": len(RUSSIA_SOURCES),
        "note": "Send POST request to /api/parser/sync-all to start parsing"
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )