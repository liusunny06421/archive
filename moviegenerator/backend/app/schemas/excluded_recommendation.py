from pydantic import BaseModel
from datetime import datetime
from app.schemas.movie import MovieResponse


class ExcludedRecommendationCreate(BaseModel):
    movie_id: int


class ExcludedRecommendationResponse(BaseModel):
    id: int
    user_id: int
    movie_id: int
    created_at: datetime
    movie: MovieResponse

    class Config:
        from_attributes = True

