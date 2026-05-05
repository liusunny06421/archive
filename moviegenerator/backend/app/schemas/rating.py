from pydantic import BaseModel
from datetime import datetime
from typing import Optional
from app.schemas.user import UserResponse
from app.schemas.movie import MovieResponse


class RatingBase(BaseModel):
    rating: int  # 1-5
    review_text: Optional[str] = None


class RatingCreate(RatingBase):
    movie_id: int


class RatingUpdate(BaseModel):
    rating: Optional[int] = None
    review_text: Optional[str] = None


class RatingResponse(RatingBase):
    id: int
    user_id: int
    movie_id: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    user: Optional[UserResponse] = None
    movie: Optional[MovieResponse] = None

    class Config:
        from_attributes = True


class Rating(RatingBase):
    id: int
    user_id: int
    movie_id: int
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True

