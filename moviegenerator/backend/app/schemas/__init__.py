from app.schemas.user import User, UserCreate, UserResponse
from app.schemas.movie import Movie, MovieCreate, MovieResponse
from app.schemas.rating import Rating, RatingCreate, RatingUpdate, RatingResponse
from app.schemas.friendship import FriendshipResponse, FriendshipRequest
from app.schemas.watchlist import WatchlistResponse, WatchlistCreate
from app.schemas.recommendation import RecommendationResponse

__all__ = [
    "User", "UserCreate", "UserResponse",
    "Movie", "MovieCreate", "MovieResponse",
    "Rating", "RatingCreate", "RatingUpdate", "RatingResponse",
    "FriendshipResponse", "FriendshipRequest",
    "WatchlistResponse", "WatchlistCreate",
    "RecommendationResponse"
]

