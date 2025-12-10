from pydantic import BaseModel, EmailStr, Field, ConfigDict
from typing import Optional, List
from datetime import datetime
from enum import Enum


class UserRole(str, Enum):
    USER = "user"
    ADMIN = "admin"


class ArticleCategory(str, Enum):
    POLITICS = "politics"
    TECHNOLOGY = "technology"
    SPORTS = "sports"
    BUSINESS = "business"
    ENTERTAINMENT = "entertainment"
    SCIENCE = "science"
    HEALTH = "health"
    GENERAL = "general"


# User schemas
class UserBase(BaseModel):
    email: EmailStr
    username: str = Field(..., min_length=3, max_length=50)


class UserCreate(UserBase):
    password: str = Field(..., min_length=6)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserResponse(UserBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    is_active: bool
    role: UserRole
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str


class TokenData(BaseModel):
    email: Optional[str] = None


# Article schemas
class ArticleBase(BaseModel):
    title: str
    summary: Optional[str] = None
    content: Optional[str] = None
    source_url: str
    image_url: Optional[str] = None
    category: ArticleCategory = ArticleCategory.GENERAL
    source_id: int
    published_at: Optional[datetime] = None


class ArticleCreate(ArticleBase):
    pass


class ArticleUpdate(BaseModel):
    title: Optional[str] = None
    summary: Optional[str] = None
    content: Optional[str] = None
    image_url: Optional[str] = None
    category: Optional[ArticleCategory] = None
    source_id: Optional[int] = None


class ArticleResponse(ArticleBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    is_read: bool = False


class ArticleFilter(BaseModel):
    category: Optional[ArticleCategory] = None
    source_id: Optional[int] = None
    search: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    limit: int = 20
    offset: int = 0


# News Source schemas
class NewsSourceBase(BaseModel):
    name: str
    url: str
    category: ArticleCategory = ArticleCategory.GENERAL
    language: str = "ru"


class NewsSourceCreate(NewsSourceBase):
    pass


class NewsSourceResponse(NewsSourceBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    is_active: bool
    created_at: datetime


# User Preference schemas
class UserPreferenceBase(BaseModel):
    category: ArticleCategory
    weight: float = Field(0.0, ge=0.0, le=1.0)


class UserPreferenceCreate(UserPreferenceBase):
    pass


class UserPreferenceResponse(UserPreferenceBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    created_at: datetime
    updated_at: Optional[datetime] = None


# Read History schemas
class ReadHistoryBase(BaseModel):
    article_id: int
    read_time_seconds: Optional[int] = 0


class ReadHistoryCreate(ReadHistoryBase):
    pass


class ReadHistoryResponse(ReadHistoryBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    read_at: datetime
    article_title: str
    article_category: ArticleCategory