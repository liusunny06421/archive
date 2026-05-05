from typing import List
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import and_, or_
from app.database import get_db
from app.schemas.recommendation import RecommendationResponse
from app.services.recommendation import get_combined_recommendations
from app.utils.auth import get_current_user
from app.models.user import User

router = APIRouter()


@router.get("/", response_model=List[RecommendationResponse])
def get_recommendations(
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get personalized movie recommendations"""
    recommendations = get_combined_recommendations(db, current_user.id, limit)
    return recommendations


@router.get("/check/{movie_id}", response_model=dict)
def check_if_in_recommendations(
    movie_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Check if a movie is in the user's recommendations and return the reason if it is"""
    # Get recommendations (with a higher limit to check more thoroughly)
    recommendations = get_combined_recommendations(db, current_user.id, limit=100)
    
    # Find the matching recommendation
    matching_rec = next((rec for rec in recommendations if rec.movie.id == movie_id), None)
    is_recommended = matching_rec is not None
    reason = matching_rec.reason if matching_rec else None
    
    return {
        "is_recommended": is_recommended,
        "reason": reason
    }


@router.get("/friends", response_model=List[dict])
def get_friends_recommendations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get movies that friends liked"""
    from app.models.friendship import Friendship, FriendshipStatus
    from app.models.rating import Rating
    from app.models.movie import Movie
    
    # Get all accepted friends
    friendships = db.query(Friendship).filter(
        and_(
            or_(
                Friendship.user_id == current_user.id,
                Friendship.friend_id == current_user.id
            ),
            Friendship.status == FriendshipStatus.ACCEPTED.value
        )
    ).all()
    
    friend_ids = []
    for friendship in friendships:
        if friendship.user_id == current_user.id:
            friend_ids.append(friendship.friend_id)
        else:
            friend_ids.append(friendship.user_id)
    
    if not friend_ids:
        return []
    
    # Get highly rated movies from friends (excluding adult content)
    ratings = db.query(Rating).join(Movie).filter(
        and_(
            Rating.user_id.in_(friend_ids),
            Rating.rating >= 4,
            Movie.is_adult == False
        )
    ).order_by(Rating.created_at.desc()).limit(50).all()
    
    # Format response
    recommendations = []
    for rating in ratings:
        recommendations.append({
            "movie": {
                "id": rating.movie.id,
                "title": rating.movie.title,
                "poster_path": rating.movie.poster_path,
                "overview": rating.movie.overview
            },
            "rating": rating.rating,
            "review_text": rating.review_text,
            "user": {
                "id": rating.user.id,
                "username": rating.user.username
            },
            "created_at": rating.created_at
        })
    
    return recommendations

