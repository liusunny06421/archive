from typing import Optional
from pydantic import BaseModel, Field
from datetime import datetime
from app.schemas.movie import Movie


class PairwiseComparisonCreate(BaseModel):
    """Schema for creating a pairwise comparison"""
    movie_a_id: int = Field(..., description="ID of the first movie")
    movie_b_id: int = Field(..., description="ID of the second movie")
    chosen_movie_id: int = Field(..., description="ID of the chosen/preferred movie")

    class Config:
        from_attributes = True


class PairwiseComparisonResponse(BaseModel):
    """Schema for pairwise comparison response"""
    id: int
    user_id: int
    movie_a_id: int
    movie_b_id: int
    chosen_movie_id: int
    created_at: datetime

    class Config:
        from_attributes = True


class ComparisonPairRequest(BaseModel):
    """Schema for requesting a pair of movies to compare"""
    exclude_rated: bool = Field(True, description="Exclude movies user has already rated")
    prioritize_watchlist: bool = Field(True, description="Prioritize movies from watchlist")

    class Config:
        from_attributes = True


class ComparisonPairResponse(BaseModel):
    """Schema for returning a pair of movies to compare"""
    movie_a: Movie
    movie_b: Movie
    total_comparisons: int = Field(..., description="Total comparisons made by user")

    class Config:
        from_attributes = True


class InferredRating(BaseModel):
    """Schema for inferred rating from pairwise comparisons"""
    movie_id: int
    movie: Movie
    inferred_rating: float = Field(..., description="Inferred rating (1-5 scale)")
    confidence: float = Field(..., description="Confidence score (0-1)")
    comparison_count: int = Field(..., description="Number of comparisons involving this movie")

    class Config:
        from_attributes = True


class InferredRatingsResponse(BaseModel):
    """Schema for returning all inferred ratings for a user"""
    ratings: list[InferredRating]
    total_comparisons: int = Field(..., description="Total comparisons made by user")
    min_comparisons_threshold: int = Field(10, description="Minimum comparisons needed for reliable ratings")

    class Config:
        from_attributes = True


class ComparisonStats(BaseModel):
    """Schema for comparison statistics"""
    total_comparisons: int
    unique_movies_compared: int
    inferred_ratings_count: int
    average_confidence: float

    class Config:
        from_attributes = True

