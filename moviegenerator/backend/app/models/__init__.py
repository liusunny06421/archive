from app.models.user import User
from app.models.movie import Movie
from app.models.rating import Rating
from app.models.friendship import Friendship
from app.models.watchlist import Watchlist
from app.models.user_similarity import UserSimilarity
from app.models.pairwise_comparison import PairwiseComparison
from app.models.excluded_recommendation import ExcludedRecommendation

__all__ = ["User", "Movie", "Rating", "Friendship", "Watchlist", "UserSimilarity", "PairwiseComparison", "ExcludedRecommendation"]

