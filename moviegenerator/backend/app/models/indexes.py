"""
Database indexes for performance optimization
These indexes are created via Alembic migrations
"""
from sqlalchemy import Index
from app.models.rating import Rating
from app.models.friendship import Friendship
from app.models.watchlist import Watchlist
from app.models.user_similarity import UserSimilarity

# Additional indexes for common query patterns
# These will be created in a migration

# Indexes are already defined on foreign keys in the models
# Additional composite indexes for common queries:

# For ratings: user_id + created_at (for user's recent ratings)
# For ratings: movie_id + rating (for movie average rating queries)
# For friendships: user_id + status (for finding friends)
# For friendships: friend_id + status (for finding friend requests)
# For watchlist: user_id + created_at (for user's watchlist ordered by date)

