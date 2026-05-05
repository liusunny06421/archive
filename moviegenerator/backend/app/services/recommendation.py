from typing import List, Dict
import json
import logging
from sqlalchemy.orm import Session
from sqlalchemy import and_, not_, func, or_
from app.models.rating import Rating
from app.models.movie import Movie
from app.models.friendship import Friendship, FriendshipStatus
from app.models.user_similarity import UserSimilarity
from app.models.excluded_recommendation import ExcludedRecommendation
from app.schemas.recommendation import RecommendationResponse
from app.services.similarity import find_similar_users, get_user_rating_vector, find_similar_movies
from app.models.user import User

logger = logging.getLogger(__name__)

ALPHA = 0.65  # Weight for personal score (0.65 personal, 0.35 friends)

# Hybrid recommendation thresholds
ACTIVE_USER_THRESHOLD = 100  # Minimum active users for collaborative filtering
MIN_TOTAL_RATINGS_THRESHOLD = 1000  # Minimum total ratings for collaborative filtering
MIN_RATINGS_FOR_ITEM_BASED = 3  # Minimum user ratings for item-based filtering
MIN_RATINGS_FOR_COLLABORATIVE = 5  # Minimum user ratings for collaborative filtering


def truncate_reason(reason: str, max_words: int = 70) -> str:
    """Truncate reason to max_words, ensuring it ends at a word boundary"""
    words = reason.split()
    if len(words) <= max_words:
        return reason
    return ' '.join(words[:max_words]) + '...'


def generate_personal_reason(
    db: Session,
    movie_id: int,
    user_id: int,
    similar_user_ratings: List[Rating]
) -> str:
    """Generate detailed reason for personal/collaborative filtering recommendation"""
    try:
        # Get movie title
        movie = db.query(Movie).filter(Movie.id == movie_id).first()
        movie_title = movie.title if movie else "this movie"
        
        # Get user's rated movies to find commonalities
        user_ratings = db.query(Rating).filter(
            and_(Rating.user_id == user_id, Rating.rating >= 4)
        ).join(Movie).order_by(Rating.rating.desc()).limit(5).all()
        
        if user_ratings:
            # Find which of user's liked movies are most relevant
            liked_titles = [r.movie.title for r in user_ratings[:3]]
            if len(liked_titles) == 1:
                return truncate_reason(
                    f"This movie is recommended to you because you watched {liked_titles[0]}, "
                    f"and users with similar tastes highly rated {movie_title}."
                )
            elif len(liked_titles) == 2:
                return truncate_reason(
                    f"This movie is recommended to you because you watched {liked_titles[0]} and {liked_titles[1]}, "
                    f"and users with similar viewing preferences highly rated {movie_title}."
                )
            else:
                titles_str = ', '.join(liked_titles[:-1]) + f', and {liked_titles[-1]}'
                return truncate_reason(
                    f"This movie is recommended to you because you watched {titles_str}, "
                    f"and users with similar tastes highly rated {movie_title}."
                )
        else:
            return truncate_reason(
                f"This movie is recommended to you because users with similar viewing preferences highly rated {movie_title}."
            )
    except Exception as e:
        logger.error(f"Error generating personal reason: {str(e)}")
        return "Recommended based on users with similar tastes"


def generate_friends_reason(
    db: Session,
    movie_id: int,
    user_id: int,
    friends_ratings: List[Rating]
) -> str:
    """Generate detailed reason for friends-based recommendation"""
    try:
        # Get movie title
        movie = db.query(Movie).filter(Movie.id == movie_id).first()
        movie_title = movie.title if movie else "this movie"
        
        # Get friend names who rated this movie
        friend_names = []
        seen_friend_ids = set()
        for rating in friends_ratings:
            if rating.movie_id == movie_id and rating.user_id not in seen_friend_ids:
                friend = db.query(User).filter(User.id == rating.user_id).first()
                if friend:
                    friend_names.append(friend.username)
                    seen_friend_ids.add(rating.user_id)
                    if len(friend_names) >= 3:  # Limit to 3 friends
                        break
        
        if friend_names:
            if len(friend_names) == 1:
                return truncate_reason(
                    f"This movie is recommended to you because your friend {friend_names[0]} watched and liked {movie_title}."
                )
            elif len(friend_names) == 2:
                return truncate_reason(
                    f"This movie is recommended to you because your friends {friend_names[0]} and {friend_names[1]} watched and liked {movie_title}."
                )
            else:
                friends_str = ', '.join(friend_names[:-1]) + f', and {friend_names[-1]}'
                return truncate_reason(
                    f"This movie is recommended to you because your friends {friends_str} watched and liked {movie_title}."
                )
        else:
            return truncate_reason(
                f"This movie is recommended to you because your friends watched and liked {movie_title}."
            )
    except Exception as e:
        logger.error(f"Error generating friends reason: {str(e)}")
        return "Recommended by your friends"


def generate_content_based_reason(
    db: Session,
    movie_id: int,
    user_id: int,
    matched_genres: List[str],
    user_liked_movies: List[Movie]
) -> str:
    """Generate detailed reason for content-based recommendation"""
    try:
        # Get movie title
        movie = db.query(Movie).filter(Movie.id == movie_id).first()
        movie_title = movie.title if movie else "this movie"
        
        # Get top genres
        top_genres = matched_genres[:3] if matched_genres else []
        
        # Get user's liked movies that share genres
        relevant_movies = []
        for liked_movie in user_liked_movies[:3]:
            liked_genres = normalize_genres(liked_movie.genres)
            if any(g in top_genres for g in liked_genres):
                relevant_movies.append(liked_movie.title)
        
        if relevant_movies and top_genres:
            genres_str = ', '.join(top_genres) if len(top_genres) <= 2 else ', '.join(top_genres[:2]) + f', and {top_genres[2]}'
            if len(relevant_movies) == 1:
                return truncate_reason(
                    f"This movie is recommended to you because you like {genres_str} movies, "
                    f"similar to {relevant_movies[0]} which you rated highly."
                )
            elif len(relevant_movies) == 2:
                return truncate_reason(
                    f"This movie is recommended to you because you like {genres_str} movies, "
                    f"similar to {relevant_movies[0]} and {relevant_movies[1]} which you rated highly."
                )
            else:
                movies_str = ', '.join(relevant_movies[:-1]) + f', and {relevant_movies[-1]}'
                return truncate_reason(
                    f"This movie is recommended to you because you like {genres_str} movies, "
                    f"similar to {movies_str} which you rated highly."
                )
        elif top_genres:
            genres_str = ', '.join(top_genres) if len(top_genres) <= 2 else ', '.join(top_genres[:2]) + f', and {top_genres[2]}'
            return truncate_reason(
                f"This movie is recommended to you because you like {genres_str} movies, "
                f"and {movie_title} matches your genre preferences."
            )
        else:
            return truncate_reason(
                f"This movie is recommended to you because it matches your viewing preferences based on movies you've rated highly."
            )
    except Exception as e:
        logger.error(f"Error generating content-based reason: {str(e)}")
        return "Recommended based on movies you liked"


def generate_item_based_reason(
    db: Session,
    movie_id: int,
    user_id: int,
    source_movie_ids: List[int]
) -> str:
    """Generate detailed reason for item-based recommendation"""
    try:
        # Get movie title
        movie = db.query(Movie).filter(Movie.id == movie_id).first()
        movie_title = movie.title if movie else "this movie"
        
        # Get source movies (movies user liked that led to this recommendation)
        source_movies = db.query(Movie).filter(Movie.id.in_(source_movie_ids[:3])).all()
        source_titles = [m.title for m in source_movies]
        
        if source_titles:
            if len(source_titles) == 1:
                return truncate_reason(
                    f"This movie is recommended to you because you watched {source_titles[0]}, "
                    f"and {movie_title} is similar to it."
                )
            elif len(source_titles) == 2:
                return truncate_reason(
                    f"This movie is recommended to you because you watched {source_titles[0]} and {source_titles[1]}, "
                    f"and {movie_title} is similar to movies you've enjoyed."
                )
            else:
                titles_str = ', '.join(source_titles[:-1]) + f', and {source_titles[-1]}'
                return truncate_reason(
                    f"This movie is recommended to you because you watched {titles_str}, "
                    f"and {movie_title} is similar to these movies you've enjoyed."
                )
        else:
            return truncate_reason(
                f"This movie is recommended to you because it's similar to movies you've rated highly."
            )
    except Exception as e:
        logger.error(f"Error generating item-based reason: {str(e)}")
        return "Recommended based on movies you liked"


def normalize_genres(genres) -> List[str]:
    """Normalize genres data which may be stored as JSON string or list"""
    if genres is None:
        return []
    if isinstance(genres, list):
        return genres
    if isinstance(genres, str):
        try:
            parsed = json.loads(genres)
            if isinstance(parsed, list):
                return parsed
            return []
        except (json.JSONDecodeError, TypeError):
            # If it's a single genre as string, return as list
            return [genres] if genres else []
    return []


def get_excluded_movie_ids(db: Session, user_id: int) -> set:
    """Get set of movie IDs that user has already rated/watched or explicitly excluded (should be excluded from recommendations)"""
    try:
        # Get rated movies
        user_ratings = db.query(Rating.movie_id).filter(Rating.user_id == user_id).all()
        rated_movie_ids = {r.movie_id for r in user_ratings}
        
        # Get explicitly excluded recommendations
        excluded_recommendations = db.query(ExcludedRecommendation.movie_id).filter(
            ExcludedRecommendation.user_id == user_id
        ).all()
        excluded_movie_ids = {e.movie_id for e in excluded_recommendations}
        
        # Combine both sets
        return rated_movie_ids | excluded_movie_ids
    except Exception as e:
        logger.error(f"Error getting excluded movie IDs for user {user_id}: {str(e)}")
        return set()


def get_personal_recommendations(
    db: Session,
    user_id: int,
    limit: int = 20
) -> List[Dict]:
    """Get recommendations based on similar users (collaborative filtering)"""
    try:
        # Get user's rated/watched movies to exclude
        rated_movie_ids = get_excluded_movie_ids(db, user_id)
        
        # Find similar users
        similar_users = find_similar_users(db, user_id, limit=50)
        
        if not similar_users:
            logger.info(f"No similar users found for user {user_id}")
            return []
        
        # Get movies rated highly by similar users
        similar_user_ids = [user_id for user_id, _ in similar_users]
        query = db.query(Rating).filter(
            Rating.user_id.in_(similar_user_ids),
            Rating.rating >= 4  # Only highly rated movies
        )
        # Exclude already rated/watched movies
        if rated_movie_ids:
            query = query.filter(not_(Rating.movie_id.in_(rated_movie_ids)))
        similar_user_ratings = query.all()
        
        if not similar_user_ratings:
            logger.info(f"No highly rated movies from similar users for user {user_id}")
            return []
        
        # Calculate weighted scores and track ratings for reason generation
        movie_scores = {}
        movie_ratings_map = {}  # Track ratings per movie for reason generation
        for rating in similar_user_ratings:
            # Find similarity weight for this user
            similarity = next(
                (sim for uid, sim in similar_users if uid == rating.user_id),
                0.0
            )
            
            if rating.movie_id not in movie_scores:
                movie_scores[rating.movie_id] = {
                    "total_score": 0.0,
                    "total_weight": 0.0
                }
                movie_ratings_map[rating.movie_id] = []
            
            movie_scores[rating.movie_id]["total_score"] += rating.rating * similarity
            movie_scores[rating.movie_id]["total_weight"] += similarity
            movie_ratings_map[rating.movie_id].append(rating)
        
        # Calculate average scores
        recommendations = []
        for movie_id, scores in movie_scores.items():
            if scores["total_weight"] > 0:
                avg_score = scores["total_score"] / scores["total_weight"]
                recommendations.append({
                    "movie_id": movie_id,
                    "personal_score": avg_score,
                    "friends_score": 0.0,
                    "weight": scores["total_weight"],
                    "similar_user_ratings": movie_ratings_map.get(movie_id, [])
                })
        
        # Sort by score and return top N
        recommendations.sort(key=lambda x: x["personal_score"], reverse=True)
        logger.info(f"Generated {len(recommendations[:limit])} personal recommendations for user {user_id}")
        return recommendations[:limit]
    except Exception as e:
        logger.error(f"Error generating personal recommendations for user {user_id}: {str(e)}")
        return []


def get_friends_recommendations(
    db: Session,
    user_id: int,
    limit: int = 20
) -> List[Dict]:
    """Get recommendations based on friends' ratings"""
    try:
        # Get all accepted friends
        friendships = db.query(Friendship).filter(
            and_(
                or_(
                    Friendship.user_id == user_id,
                    Friendship.friend_id == user_id
                ),
                Friendship.status == FriendshipStatus.ACCEPTED.value
            )
        ).all()
        
        friend_ids = []
        for friendship in friendships:
            if friendship.user_id == user_id:
                friend_ids.append(friendship.friend_id)
            else:
                friend_ids.append(friendship.user_id)
        
        if not friend_ids:
            logger.info(f"No friends found for user {user_id}")
            return []
        
        # Get user's rated/watched movies to exclude
        rated_movie_ids = get_excluded_movie_ids(db, user_id)
        
        # Get friends' ratings
        query = db.query(Rating).filter(
            Rating.user_id.in_(friend_ids),
            Rating.rating >= 3  # Movies friends liked (3+ stars)
        )
        # Exclude already rated/watched movies
        if rated_movie_ids:
            query = query.filter(not_(Rating.movie_id.in_(rated_movie_ids)))
        friends_ratings = query.all()
        
        if not friends_ratings:
            logger.info(f"No friend ratings found for user {user_id}")
            return []
        
        # Calculate average friends' scores and track ratings for reason generation
        movie_scores = {}
        movie_ratings_map = {}  # Track ratings per movie for reason generation
        for rating in friends_ratings:
            if rating.movie_id not in movie_scores:
                movie_scores[rating.movie_id] = {
                    "total_rating": 0.0,
                    "count": 0
                }
                movie_ratings_map[rating.movie_id] = []
            movie_scores[rating.movie_id]["total_rating"] += rating.rating
            movie_scores[rating.movie_id]["count"] += 1
            movie_ratings_map[rating.movie_id].append(rating)
        
        # Calculate average scores
        recommendations = []
        for movie_id, scores in movie_scores.items():
            avg_score = scores["total_rating"] / scores["count"]
            recommendations.append({
                "movie_id": movie_id,
                "personal_score": 0.0,
                "friends_score": avg_score,
                "count": scores["count"],
                "friends_ratings": movie_ratings_map.get(movie_id, [])
            })
        
        # Sort by score and return top N
        recommendations.sort(key=lambda x: x["friends_score"], reverse=True)
        logger.info(f"Generated {len(recommendations[:limit])} friend recommendations for user {user_id}")
        return recommendations[:limit]
    except Exception as e:
        logger.error(f"Error generating friend recommendations for user {user_id}: {str(e)}")
        return []


def get_content_based_recommendations(
    db: Session,
    user_id: int,
    limit: int = 20
) -> List[Dict]:
    """Get recommendations based on content similarity (genres)"""
    try:
        # Get user's highly rated movies (4+ stars)
        user_high_ratings = db.query(Rating).filter(
            and_(
                Rating.user_id == user_id,
                Rating.rating >= 4
            )
        ).all()
        
        if not user_high_ratings:
            logger.info(f"No highly rated movies for user {user_id} in content-based filtering")
            return []
        
        # Get rated/watched movie IDs to exclude
        rated_movie_ids = get_excluded_movie_ids(db, user_id)
        
        # Extract genres from highly rated movies
        liked_movie_ids = [r.movie_id for r in user_high_ratings]
        liked_movies = db.query(Movie).filter(Movie.id.in_(liked_movie_ids)).all()
        
        # Count genre frequencies
        genre_counts = {}
        for movie in liked_movies:
            genres = normalize_genres(movie.genres)
            for genre in genres:
                genre_counts[genre] = genre_counts.get(genre, 0) + 1
        
        if not genre_counts:
            logger.info(f"No genres found in user {user_id}'s liked movies")
            return []
        
        logger.info(f"User {user_id} genre preferences: {genre_counts}")
        
        # Get all movies with these genres (excluding already rated and adult content)
        query = db.query(Movie).filter(Movie.is_adult == False)
        # Exclude already rated/watched movies
        if rated_movie_ids:
            query = query.filter(not_(Movie.id.in_(rated_movie_ids)))
        all_movies = query.all()
        
        # Score movies by genre overlap
        movie_scores = []
        for movie in all_movies:
            genres = normalize_genres(movie.genres)
            if genres:
                # Calculate genre overlap score
                overlap_score = 0.0
                genre_matches = []
                for genre in genres:
                    if genre in genre_counts:
                        overlap_score += genre_counts[genre]
                        genre_matches.append(genre)
                
                if genre_matches:
                    # Normalize by number of genres
                    normalized_score = overlap_score / len(genres)
                    movie_scores.append({
                        "movie_id": movie.id,
                        "score": normalized_score,
                        "genre_matches": len(genre_matches),
                        "matched_genres": genre_matches
                    })
        
        # Sort by score and return top N
        movie_scores.sort(key=lambda x: (x["score"], x["genre_matches"]), reverse=True)
        
        recommendations = []
        for score_data in movie_scores[:limit]:
            recommendations.append({
                "movie_id": score_data["movie_id"],
                "personal_score": score_data["score"],
                "friends_score": 0.0,
                "matched_genres": score_data.get("matched_genres", [])
            })
        
        logger.info(f"Generated {len(recommendations)} content-based recommendations for user {user_id}")
        return recommendations
    except Exception as e:
        logger.error(f"Error generating content-based recommendations for user {user_id}: {str(e)}")
        return []


def get_item_based_recommendations(
    db: Session,
    user_id: int,
    limit: int = 20
) -> List[Dict]:
    """Get recommendations based on item-item similarity (collaborative filtering)"""
    try:
        # Get user's highly rated movies (4+ stars)
        user_high_ratings = db.query(Rating).filter(
            and_(
                Rating.user_id == user_id,
                Rating.rating >= 4
            )
        ).all()
        
        if not user_high_ratings:
            logger.info(f"No highly rated movies for user {user_id} in item-based filtering")
            return []
        
        # Get rated/watched movie IDs to exclude
        rated_movie_ids = get_excluded_movie_ids(db, user_id)
        
        # For each liked movie, find similar movies
        recommendations = {}
        for rating in user_high_ratings:
            similar_movies = find_similar_movies(db, rating.movie_id, limit=10)
            
            for similar_movie_id, similarity in similar_movies:
                if similar_movie_id not in rated_movie_ids:
                    # Weight by user's rating and similarity
                    score = rating.rating * similarity
                    if similar_movie_id not in recommendations:
                        recommendations[similar_movie_id] = {
                            "total_score": 0.0,
                            "count": 0,
                            "source_movie_ids": []
                        }
                    recommendations[similar_movie_id]["total_score"] += score
                    recommendations[similar_movie_id]["count"] += 1
                    if rating.movie_id not in recommendations[similar_movie_id]["source_movie_ids"]:
                        recommendations[similar_movie_id]["source_movie_ids"].append(rating.movie_id)
        
        # Calculate average scores and format
        result = []
        for movie_id, scores in recommendations.items():
            if scores["count"] > 0:  # Prevent division by zero
                avg_score = scores["total_score"] / scores["count"]
                result.append({
                    "movie_id": movie_id,
                    "personal_score": avg_score,
                    "friends_score": 0.0,
                    "source_movie_ids": scores.get("source_movie_ids", [])
                })
        
        # Sort by score and return top N
        result.sort(key=lambda x: x["personal_score"], reverse=True)
        logger.info(f"Generated {len(result[:limit])} item-based recommendations for user {user_id}")
        return result[:limit]
    except Exception as e:
        logger.error(f"Error generating item-based recommendations for user {user_id}: {str(e)}")
        return []


def should_use_early_stage_algorithm(db: Session) -> bool:
    """Determine if we should use early-stage algorithms based on system maturity"""
    try:
        # Count active users (users with 5+ ratings)
        active_users_subquery = (
            db.query(Rating.user_id)
            .group_by(Rating.user_id)
            .having(func.count(Rating.id) >= MIN_RATINGS_FOR_COLLABORATIVE)
            .subquery()
        )
        
        active_users = db.query(func.count(func.distinct(active_users_subquery.c.user_id))).scalar()
        
        # Count total ratings
        total_ratings = db.query(func.count(Rating.id)).scalar()
        
        is_early_stage = (active_users or 0) < ACTIVE_USER_THRESHOLD or (total_ratings or 0) < MIN_TOTAL_RATINGS_THRESHOLD
        
        logger.info(f"System maturity check: active_users={active_users}, total_ratings={total_ratings}, early_stage={is_early_stage}")
        
        # Use early stage if below threshold
        return is_early_stage
    except Exception as e:
        logger.error(f"Error checking system maturity: {str(e)}")
        # Default to early stage if there's an error
        return True


def get_popular_fallback(
    db: Session,
    user_id: int = None,
    limit: int = 20
) -> List[RecommendationResponse]:
    """Get popular movies as a fallback when no personalized recommendations available"""
    try:
        # Get excluded movie IDs if user_id is provided
        excluded_movie_ids = get_excluded_movie_ids(db, user_id) if user_id else set()
        
        # Get movies with most ratings (excluding already rated/watched and adult content)
        query = (
            db.query(Movie)
            .filter(Movie.is_adult == False)
            .join(Rating)
            .group_by(Movie.id)
        )
        
        if excluded_movie_ids:
            query = query.filter(not_(Movie.id.in_(excluded_movie_ids)))
        
        movies_with_ratings = (
            query
            .order_by(func.count(Rating.id).desc())
            .limit(limit)
            .all()
        )
        
        # If we have enough movies with ratings, return them
        if len(movies_with_ratings) >= limit:
            logger.info(f"Returning {len(movies_with_ratings)} popular movies with ratings")
            return [
                RecommendationResponse(
                    movie=movie,
                    personal_score=0.0,
                    friends_score=0.0,
                    combined_score=0.0,
                    reason=truncate_reason(
                        f"This movie is recommended to you because it's a popular choice among other users. "
                        f"{movie.title} has received many positive ratings from the community."
                    )
                )
                for movie in movies_with_ratings
            ]
        
        # Otherwise, supplement with movies that have no ratings yet
        movies_needed = limit - len(movies_with_ratings)
        already_selected_ids = {m.id for m in movies_with_ratings}
        all_excluded = excluded_movie_ids | already_selected_ids
        
        query = db.query(Movie).filter(Movie.is_adult == False)
        # Exclude already rated/watched and selected movies
        if all_excluded:
            query = query.filter(not_(Movie.id.in_(all_excluded)))
        additional_movies = query.order_by(Movie.release_date.desc().nullslast()).limit(movies_needed).all()
        
        all_movies = movies_with_ratings + additional_movies
        
        logger.info(f"Returning {len(all_movies)} popular movies (mixed rated/unrated)")
        
        result = []
        for movie in all_movies:
            if movie in movies_with_ratings:
                reason = truncate_reason(
                    f"This movie is recommended to you because it's a popular choice among other users. "
                    f"{movie.title} has received many positive ratings from the community."
                )
            else:
                reason = truncate_reason(
                    f"This movie is recommended to you as a popular choice. "
                    f"{movie.title} is a well-known film that many users enjoy."
                )
            result.append(RecommendationResponse(
                movie=movie,
                personal_score=0.0,
                friends_score=0.0,
                combined_score=0.0,
                reason=reason
            ))
        
        return result
    except Exception as e:
        logger.error(f"Error getting popular fallback: {str(e)}")
        # Return empty list if even fallback fails
        return []


def get_early_stage_recommendations(
    db: Session,
    user_id: int,
    limit: int = 20
) -> List[RecommendationResponse]:
    """Get recommendations for early-stage users/system"""
    try:
        # Count user's ratings
        user_ratings = db.query(Rating).filter(Rating.user_id == user_id).all()
        num_ratings = len(user_ratings)
        rated_movie_ids = get_excluded_movie_ids(db, user_id)
        
        logger.info(f"Early stage recommendations for user {user_id} with {num_ratings} ratings")
        
        # Case 1: No ratings - return popular movies
        if num_ratings == 0:
            logger.info(f"User {user_id} has no ratings, returning popular fallback")
            return get_popular_fallback(db, user_id, limit)
        
        # Case 2: Few ratings (1-4) - use content-based + item-based
        recommendations = []
        recommendation_types = {}  # Track which type each recommendation is
        
        # Get user's liked movies for content-based reason generation
        user_high_ratings = db.query(Rating).filter(
            and_(Rating.user_id == user_id, Rating.rating >= 4)
        ).all()
        liked_movie_ids = [r.movie_id for r in user_high_ratings]
        liked_movies = db.query(Movie).filter(Movie.id.in_(liked_movie_ids)).all() if liked_movie_ids else []
        
        # Try content-based
        content_recs = get_content_based_recommendations(db, user_id, limit)
        recommendations.extend(content_recs)
        for rec in content_recs:
            recommendation_types[rec["movie_id"]] = "content"
        
        # Try item-based if user has enough ratings
        if num_ratings >= MIN_RATINGS_FOR_ITEM_BASED:
            item_recs = get_item_based_recommendations(db, user_id, limit)
            recommendations.extend(item_recs)
            for rec in item_recs:
                if rec["movie_id"] not in recommendation_types:
                    recommendation_types[rec["movie_id"]] = "item"
        
        # Combine and deduplicate
        seen_movie_ids = set()
        unique_recs = []
        for rec in recommendations:
            if rec["movie_id"] not in seen_movie_ids:
                seen_movie_ids.add(rec["movie_id"])
                unique_recs.append(rec)
        
        # Sort by score
        unique_recs.sort(key=lambda x: x["personal_score"], reverse=True)
        unique_recs = unique_recs[:limit]
        
        # Convert to RecommendationResponse format with detailed reasons
        result = []
        for rec in unique_recs:
            movie = db.query(Movie).filter(Movie.id == rec["movie_id"]).filter(Movie.is_adult == False).first()
            if movie:
                rec_type = recommendation_types.get(rec["movie_id"], "content")
                if rec_type == "content":
                    matched_genres = rec.get("matched_genres", [])
                    reason = generate_content_based_reason(
                        db, rec["movie_id"], user_id, matched_genres, liked_movies
                    )
                elif rec_type == "item":
                    source_movie_ids = rec.get("source_movie_ids", [])
                    reason = generate_item_based_reason(
                        db, rec["movie_id"], user_id, source_movie_ids
                    )
                else:
                    reason = "Recommended based on movies you liked"
                
                result.append(RecommendationResponse(
                    movie=movie,
                    personal_score=rec["personal_score"],
                    friends_score=rec["friends_score"],
                    combined_score=rec["personal_score"],
                    reason=reason
                ))
        
        logger.info(f"Generated {len(result)} early stage personalized recommendations")
        
        # Fill remaining slots with popular movies if needed
        if len(result) < limit:
            logger.info(f"Filling {limit - len(result)} slots with popular movies")
            popular = get_popular_fallback(db, user_id, limit - len(result))
            # Filter out already recommended movies
            for pop in popular:
                if pop.movie.id not in seen_movie_ids:
                    result.append(pop)
                    seen_movie_ids.add(pop.movie.id)
                    if len(result) >= limit:
                        break
        
        # Ensure we always return something
        if not result:
            logger.warning(f"No personalized recommendations for user {user_id}, falling back to popular")
            return get_popular_fallback(db, user_id, limit)
        
        return result[:limit]
    except Exception as e:
        logger.error(f"Error in early stage recommendations for user {user_id}: {str(e)}")
        # Fallback to popular movies on error
        return get_popular_fallback(db, user_id, limit)


def get_beli_recommendations(
    db: Session,
    user_id: int,
    limit: int = 20
) -> List[RecommendationResponse]:
    """Get combined recommendations with dual scoring (Original Beli Algorithm)"""
    try:
        logger.info(f"Using Beli algorithm for user {user_id}")
        
        # Get personal recommendations
        personal_recs = get_personal_recommendations(db, user_id, limit * 2)
        
        # Get friends recommendations
        friends_recs = get_friends_recommendations(db, user_id, limit * 2)
        
        if not personal_recs and not friends_recs:
            logger.warning(f"No personal or friend recommendations for user {user_id}")
            return []
        
        # Combine recommendations and track source data for reason generation
        combined = {}
        personal_data = {}  # Store personal recommendation data
        friends_data = {}  # Store friends recommendation data
        
        # Add personal recommendations
        for rec in personal_recs:
            movie_id = rec["movie_id"]
            combined[movie_id] = {
                "movie_id": movie_id,
                "personal_score": rec["personal_score"],
                "friends_score": 0.0,
                "combined_score": rec["personal_score"] * ALPHA
            }
            personal_data[movie_id] = rec
        
        # Add/update with friends recommendations
        for rec in friends_recs:
            movie_id = rec["movie_id"]
            friends_score = rec["friends_score"]
            
            if movie_id in combined:
                combined[movie_id]["friends_score"] = friends_score
                combined[movie_id]["combined_score"] = (
                    combined[movie_id]["personal_score"] * ALPHA +
                    friends_score * (1 - ALPHA)
                )
            else:
                combined[movie_id] = {
                    "movie_id": movie_id,
                    "personal_score": 0.0,
                    "friends_score": friends_score,
                    "combined_score": friends_score * (1 - ALPHA)
                }
            friends_data[movie_id] = rec
        
        # Sort by combined score
        sorted_recs = sorted(
            combined.values(),
            key=lambda x: x["combined_score"],
            reverse=True
        )[:limit]
        
        # Fetch movie details and format response with detailed reasons
        recommendations = []
        for rec in sorted_recs:
            movie = db.query(Movie).filter(Movie.id == rec["movie_id"]).filter(Movie.is_adult == False).first()
            if movie:
                # Generate detailed reason
                if rec["personal_score"] > 0 and rec["friends_score"] > 0:
                    # Both personal and friends - combine reasons
                    personal_rec_data = personal_data.get(rec["movie_id"], {})
                    friends_rec_data = friends_data.get(rec["movie_id"], {})
                    similar_user_ratings = personal_rec_data.get("similar_user_ratings", [])
                    friends_ratings = friends_rec_data.get("friends_ratings", [])
                    
                    personal_reason = generate_personal_reason(
                        db, rec["movie_id"], user_id, similar_user_ratings
                    )
                    friends_reason = generate_friends_reason(
                        db, rec["movie_id"], user_id, friends_ratings
                    )
                    # Combine reasons intelligently
                    reason = truncate_reason(
                        f"{personal_reason} Additionally, {friends_reason.lower()}"
                    )
                elif rec["personal_score"] > 0:
                    personal_rec_data = personal_data.get(rec["movie_id"], {})
                    similar_user_ratings = personal_rec_data.get("similar_user_ratings", [])
                    reason = generate_personal_reason(
                        db, rec["movie_id"], user_id, similar_user_ratings
                    )
                else:
                    friends_rec_data = friends_data.get(rec["movie_id"], {})
                    friends_ratings = friends_rec_data.get("friends_ratings", [])
                    reason = generate_friends_reason(
                        db, rec["movie_id"], user_id, friends_ratings
                    )
                
                recommendations.append(RecommendationResponse(
                    movie=movie,
                    personal_score=rec["personal_score"],
                    friends_score=rec["friends_score"],
                    combined_score=rec["combined_score"],
                    reason=reason
                ))
        
        logger.info(f"Generated {len(recommendations)} Beli recommendations for user {user_id}")
        return recommendations
    except Exception as e:
        logger.error(f"Error in Beli recommendations for user {user_id}: {str(e)}")
        return []


def get_combined_recommendations(
    db: Session,
    user_id: int,
    limit: int = 20
) -> List[RecommendationResponse]:
    """Adaptive recommendation function that routes to best algorithm"""
    try:
        logger.info(f"Getting recommendations for user {user_id}")
        
        # Check system maturity
        use_early_stage = should_use_early_stage_algorithm(db)
        
        # Count user's ratings
        user_rating_count = db.query(func.count(Rating.id)).filter(Rating.user_id == user_id).scalar() or 0
        
        logger.info(f"User {user_id} has {user_rating_count} ratings, system early_stage={use_early_stage}")
        
        # Decision logic
        if use_early_stage or user_rating_count < MIN_RATINGS_FOR_COLLABORATIVE:
            # Use early-stage algorithms
            logger.info(f"Using early-stage algorithms for user {user_id}")
            recommendations = get_early_stage_recommendations(db, user_id, limit)
            
            # Ensure we return something
            if not recommendations:
                logger.warning(f"Early stage returned empty, using popular fallback for user {user_id}")
                recommendations = get_popular_fallback(db, user_id, limit)
            
            return recommendations
        else:
            # Use mature Beli algorithm
            logger.info(f"Using mature Beli algorithm for user {user_id}")
            beli_recs = get_beli_recommendations(db, user_id, limit)
            
            # If Beli returns empty, fallback to early-stage
            if not beli_recs:
                logger.warning(f"Beli algorithm returned empty, falling back to early-stage for user {user_id}")
                early_stage_recs = get_early_stage_recommendations(db, user_id, limit)
                
                # Last resort fallback
                if not early_stage_recs:
                    logger.warning(f"All algorithms returned empty, using popular fallback for user {user_id}")
                    return get_popular_fallback(db, user_id, limit)
                
                return early_stage_recs
            
            return beli_recs
    except Exception as e:
        logger.error(f"Error in get_combined_recommendations for user {user_id}: {str(e)}")
        # Final fallback to popular movies
        try:
            return get_popular_fallback(db, user_id, limit)
        except Exception as fallback_error:
            logger.error(f"Even fallback failed for user {user_id}: {str(fallback_error)}")
            return []

