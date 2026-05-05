from pydantic import BaseModel
from datetime import datetime
from app.schemas.user import UserResponse
from app.schemas.movie import MovieResponse


class WatchlistCreate(BaseModel):
    movie_id: int


class WatchlistResponse(BaseModel):
    id: int
    user_id: int
    movie_id: int
    created_at: datetime
    movie: MovieResponse

    class Config:
        from_attributes = True

