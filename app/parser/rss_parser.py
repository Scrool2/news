import aiohttp
import feedparser
from datetime import datetime
from typing import List, Dict, Optional
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ArticleCategory
from app.schemas import ArticleCreate
from app.crud.article import create_article, get_article


class RSSParser:
    def __init__(self):
        self.session: Optional[aiohttp.ClientSession] = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self.session is None or self.session.closed:
            self.session = aiohttp.ClientSession()
        return self.session

    async def close(self):
        if self.session and not self.session.closed:
            await self.session.close()

    def _categorize_article(self, title: str, summary: str = "") -> ArticleCategory:
        text_content = f"{title} {summary}".lower()

        category_keywords = {
            ArticleCategory.POLITICS: ['выборы', 'президент', 'правительство', 'политика', 'путин', 'депутат'],
            ArticleCategory.TECHNOLOGY: ['технология', 'искусственный интеллект', 'стартап', 'гаджет',
                                         'программирование', 'it', 'смартфон'],
            ArticleCategory.SPORTS: ['футбол', 'хоккей', 'соревнование', 'олимпиада', 'спортсмен', 'чемпионат'],
            ArticleCategory.BUSINESS: ['бизнес', 'экономика', 'рынок', 'акции', 'компания', 'финансы'],
            ArticleCategory.ENTERTAINMENT: ['кино', 'сериал', 'музыка', 'знаменитость', 'концерт'],
            ArticleCategory.SCIENCE: ['наука', 'исследование', 'открытие', 'ученый', 'космос'],
            ArticleCategory.HEALTH: ['здоровье', 'медицина', 'врач', 'лекарство', 'болезнь']
        }

        scores = {category: 0 for category in ArticleCategory}

        for category, keywords in category_keywords.items():
            for keyword in keywords:
                if keyword in text_content:
                    scores[category] += 1

        if max(scores.values()) > 0:
            return max(scores, key=scores.get)

        return ArticleCategory.GENERAL

    async def parse_feed(self, rss_url: str) -> List[Dict]:
        session = await self._get_session()

        try:
            async with session.get(rss_url, timeout=10) as response:
                if response.status != 200:
                    print(f"Error fetching RSS: {response.status}")
                    return []

                content = await response.text()

            feed = feedparser.parse(content)

            if not feed.entries:
                print(f"No entries in RSS feed: {rss_url}")
                return []

            articles = []
            for entry in feed.entries[:5]:
                try:
                    published = None
                    if hasattr(entry, 'published_parsed') and entry.published_parsed:
                        published = datetime(*entry.published_parsed[:6])

                    title = entry.get('title', '').strip()
                    if not title:
                        continue

                    article_data = {
                        'title': title[:500],
                        'summary': entry.get('summary', '')[:1000],
                        'content': entry.get('content', entry.get('description', '')),
                        'source_url': entry.get('link', ''),
                        'image_url': None,
                        'published_at': published,
                        'category': self._categorize_article(title, entry.get('summary', ''))
                    }

                    # Ищем изображение
                    if hasattr(entry, 'media_content'):
                        for media in entry.media_content:
                            if media.get('type', '').startswith('image'):
                                article_data['image_url'] = media.get('url')
                                break

                    articles.append(article_data)

                except Exception as e:
                    print(f"Error processing entry: {e}")
                    continue

            return articles

        except Exception as e:
            print(f"Error parsing RSS {rss_url}: {e}")
            return []

    async def parse_and_save_articles(
            self,
            db: AsyncSession,
            source_id: int,
            rss_url: str
    ) -> int:
        articles_data = await self.parse_feed(rss_url)
        saved_count = 0

        for article_data in articles_data:
            try:
                # Проверяем, существует ли статья
                existing = await get_article(db, article_data.get('source_url'))
                if existing:
                    continue

                article = ArticleCreate(
                    title=article_data['title'],
                    summary=article_data['summary'],
                    content=article_data['content'] or article_data['summary'],
                    source_url=article_data['source_url'],
                    image_url=article_data['image_url'],
                    category=article_data['category'],
                    source_id=source_id,
                    published_at=article_data['published_at']
                )

                await create_article(db, article)
                saved_count += 1

            except Exception as e:
                print(f"Error saving article: {e}")
                continue

        return saved_count


# Источники новостей
RUSSIA_SOURCES = [
    {
        "name": "РИА Новости",
        "url": "https://ria.ru/export/rss2/index.xml",
        "category": ArticleCategory.GENERAL,
        "language": "ru"
    },
    {
        "name": "Lenta.ru",
        "url": "https://lenta.ru/rss/news",
        "category": ArticleCategory.GENERAL,
        "language": "ru"
    },
    {
        "name": "Хабр",
        "url": "https://habr.com/ru/rss/all/all/",
        "category": ArticleCategory.TECHNOLOGY,
        "language": "ru"
    }
]