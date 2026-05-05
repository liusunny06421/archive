from typing import List, Dict, Tuple
import logging
from sqlalchemy.orm import Session
from app.models.rating import Rating
from app.models.user_similarity import UserSimilarity
from math import sqrt

logger = logging.getLogger(__name__)


def cosine_similarity(vec1: Dict[int, float], vec2: Dict[int, float]) -> float:
    """Calculate cosine similarity between two rating vectors"""
    try:
        # Get common movies
        common_movies = set(vec1.keys()) & set(vec2.keys())
        if len(common_movies) == 0:
            return 0.0
        
        # Calculate dot product and magnitudes
        dot_product = sum(vec1[movie_id] * vec2[movie_id] for movie_id in common_movies)
        magnitude1 = sqrt(sum(rating ** 2 for rating in vec1.values()))
        magnitude2 = sqrt(sum(rating ** 2 for rating in vec2.values()))
        
        if magnitude1 == 0 or magnitude2 == 0:
            return 0.0
        
        return dot_product / (magnitude1 * magnitude2)
    except Exception as e:
        logger.error(f"Error calculating cosine similarity: {str(e)}")
        return 0.0


def get_user_rating_vector(db: Session, user_id: int) -> Dict[int, float]:
    """Get user's rating vector (movie_id -> rating)"""
    try:
        ratings = db.query(Rating).filter(Rating.user_id == user_id).all()
        return {rating.movie_id: float(rating.rating) for rating in ratings}
    except Exception as e:
        logger.error(f"Error getting rating vector for user {user_id}: {str(e)}")
        return {}


def calculate_user_similarity(
    db: Session,
    user1_id: int,
    user2_id: int
) -> float:
    """Calculate similarity between two users"""
    try:
        vec1 = get_user_rating_vector(db, user1_id)
        vec2 = get_user_rating_vector(db, user2_id)
        
        if len(vec1) == 0 or len(vec2) == 0:
            return 0.0
        
        return cosine_similarity(vec1, vec2)
    except Exception as e:
        logger.error(f"Error calculating similarity between users {user1_id} and {user2_id}: {str(e)}")
        return 0.0


def find_similar_users(
    db: Session,
    user_id: int,
    limit: int = 10,
    min_similarity: float = 0.1
) -> List[Tuple[int, float]]:
    """Find users similar to the given user"""
    try:
        # Get current user's rating vector
        user_vector = get_user_rating_vector(db, user_id)
        
        if len(user_vector) == 0:
            logger.info(f"User {user_id} has no ratings for similarity calculation")
            return []
        
        # Get all other users who have rated at least one common movie
        user_ratings = db.query(
            Rating.user_id,
            Rating.movie_id,
            Rating.rating
        ).filter(
            Rating.movie_id.in_(user_vector.keys()),
            Rating.user_id != user_id
        ).all()
        
        if not user_ratings:
            logger.info(f"No common ratings found for user {user_id}")
            return []
        
        # Group by user_id
        other_user_vectors = {}
        for other_user_id, movie_id, rating in user_ratings:
            if other_user_id not in other_user_vectors:
                other_user_vectors[other_user_id] = {}
            other_user_vectors[other_user_id][movie_id] = float(rating)
        
        # Calculate similarities
        similarities = []
        for other_user_id, other_vector in other_user_vectors.items():
            similarity = cosine_similarity(user_vector, other_vector)
            if similarity >= min_similarity:
                similarities.append((other_user_id, similarity))
        
        # Sort by similarity (descending) and return top N
        similarities.sort(key=lambda x: x[1], reverse=True)
        logger.info(f"Found {len(similarities[:limit])} similar users for user {user_id}")
        return similarities[:limit]
    except Exception as e:
        logger.error(f"Error finding similar users for user {user_id}: {str(e)}")
        return []


def cache_user_similarities(db: Session, user_id: int, limit: int = 10):
    """Cache similarity scores for a user"""
    try:
        # Delete existing similarities
        db.query(UserSimilarity).filter(UserSimilarity.user_id == user_id).delete()
        
        # Calculate and store new similarities
        similar_users = find_similar_users(db, user_id, limit)
        for similar_user_id, similarity_score in similar_users:
            similarity = UserSimilarity(
                user_id=user_id,
                similar_user_id=similar_user_id,
                similarity_score=similarity_score
            )
            db.add(similarity)
        
        db.commit()
        logger.info(f"Cached {len(similar_users)} user similarities for user {user_id}")
    except Exception as e:
        logger.error(f"Error caching user similarities for user {user_id}: {str(e)}")
        db.rollback()


def get_movie_rating_vector(db: Session, movie_id: int) -> Dict[int, float]:
    """Get movie's rating vector (user_id -> rating)"""
    try:
        ratings = db.query(Rating).filter(Rating.movie_id == movie_id).all()
        return {rating.user_id: float(rating.rating) for rating in ratings}
    except Exception as e:
        logger.error(f"Error getting rating vector for movie {movie_id}: {str(e)}")
        return {}


def calculate_movie_similarity(
    db: Session,
    movie1_id: int,
    movie2_id: int
) -> float:
    """Calculate similarity between two movies based on user ratings"""
    try:
        vec1 = get_movie_rating_vector(db, movie1_id)
        vec2 = get_movie_rating_vector(db, movie2_id)
        
        if len(vec1) == 0 or len(vec2) == 0:
            return 0.0
        
        return cosine_similarity(vec1, vec2)
    except Exception as e:
        logger.error(f"Error calculating similarity between movies {movie1_id} and {movie2_id}: {str(e)}")
        return 0.0


def find_similar_movies(
    db: Session,
    movie_id: int,
    limit: int = 10,
    min_similarity: float = 0.1
) -> List[Tuple[int, float]]:
    """Find movies similar to the given movie based on co-rating patterns"""
    try:
        # Get current movie's rating vector
        movie_vector = get_movie_rating_vector(db, movie_id)
        
        if len(movie_vector) == 0:
            logger.info(f"Movie {movie_id} has no ratings for similarity calculation")
            return []
        
        # Get all other movies that have been rated by at least one common user
        movie_ratings = db.query(
            Rating.movie_id,
            Rating.user_id,
            Rating.rating
        ).filter(
            Rating.user_id.in_(movie_vector.keys()),
            Rating.movie_id != movie_id
        ).all()
        
        if not movie_ratings:
            logger.info(f"No common ratings found for movie {movie_id}")
            return []
        
        # Group by movie_id
        other_movie_vectors = {}
        for other_movie_id, user_id, rating in movie_ratings:
            if other_movie_id not in other_movie_vectors:
                other_movie_vectors[other_movie_id] = {}
            other_movie_vectors[other_movie_id][user_id] = float(rating)
        
        # Calculate similarities
        similarities = []
        for other_movie_id, other_vector in other_movie_vectors.items():
            similarity = cosine_similarity(movie_vector, other_vector)
            if similarity >= min_similarity:
                similarities.append((other_movie_id, similarity))
        
        # Sort by similarity (descending) and return top N
        similarities.sort(key=lambda x: x[1], reverse=True)
        logger.info(f"Found {len(similarities[:limit])} similar movies for movie {movie_id}")
        return similarities[:limit]
    except Exception as e:
        logger.error(f"Error finding similar movies for movie {movie_id}: {str(e)}")
        return []

