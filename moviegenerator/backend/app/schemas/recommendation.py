from pydantic import BaseModel
from app.schemas.movie import MovieResponse


class RecommendationResponse(BaseModel):
    movie: MovieResponse
    personal_score: float
    friends_score: float
    combined_score: float
    reason: str  # Explanation for the recommendation

    class Config:
        from_attributes = True

