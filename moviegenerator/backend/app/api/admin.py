from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.orm import joinedload
from sqlalchemy import or_, and_
from typing import List
from app.database import get_db
from app.models.user import User
from app.models.rating import Rating
from app.models.watchlist import Watchlist
from app.models.friendship import Friendship, FriendshipStatus
from app.utils.auth import get_current_admin_user
from app.schemas.rating import RatingResponse
from app.schemas.watchlist import WatchlistResponse
from app.schemas.friendship import FriendshipResponse
from pydantic import BaseModel

router = APIRouter()


class UserProfileResponse(BaseModel):
    id: int
    username: str
    email: str
    is_admin: bool
    created_at: str
    ratings: List[RatingResponse]
    total_ratings: int

    class Config:
        from_attributes = True


@router.get("/users", response_model=List[UserProfileResponse])
def get_all_users_profiles(
    current_user: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db)
):
    """
    Get all users with their profile information and ratings.
    Admin only.
    """
    users = db.query(User).options(
        joinedload(User.ratings).joinedload(Rating.movie)
    ).all()
    
    result = []
    for user in users:
        # Convert ratings to RatingResponse objects
        ratings_data = [
            RatingResponse(
                id=rating.id,
                user_id=rating.user_id,
                movie_id=rating.movie_id,
                rating=rating.rating,
                review_text=rating.review_text,
                created_at=rating.created_at,
                updated_at=rating.updated_at,
                movie=rating.movie
            )
            for rating in user.ratings
        ]
        
        user_dict = {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "is_admin": user.is_admin,
            "created_at": user.created_at.isoformat() if user.created_at else "",
            "ratings": ratings_data,
            "total_ratings": len(user.ratings)
        }
        result.append(user_dict)
    
    return result


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user_account(
    user_id: int,
    current_user: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db)
):
    """
    Delete a user account.
    Admin only. Cannot delete own account.
    """
    # Prevent admin from deleting themselves
    if user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete your own account"
        )
    
    # Find the user to delete
    user_to_delete = db.query(User).filter(User.id == user_id).first()
    if not user_to_delete:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Delete the user (cascade will handle related records)
    db.delete(user_to_delete)
    db.commit()
    return None


@router.get("/users/{user_id}/watchlist", response_model=List[WatchlistResponse])
def get_user_watchlist(
    user_id: int,
    current_user: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db)
):
    """
    Get a user's watchlist.
    Admin only.
    """
    # Verify user exists
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Get watchlist items with movie data
    watchlist_items = db.query(Watchlist).options(
        joinedload(Watchlist.movie)
    ).filter(
        Watchlist.user_id == user_id
    ).order_by(Watchlist.created_at.desc()).all()
    
    return watchlist_items


@router.get("/users/{user_id}/friends", response_model=List[FriendshipResponse])
def get_user_friends(
    user_id: int,
    current_user: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db)
):
    """
    Get a user's friends (accepted friendships).
    Admin only.
    """
    # Verify user exists
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Get all accepted friendships for this user with user and friend data
    friendships = db.query(Friendship).options(
        joinedload(Friendship.user),
        joinedload(Friendship.friend)
    ).filter(
        or_(
            and_(
                Friendship.user_id == user_id,
                Friendship.status == FriendshipStatus.ACCEPTED.value
            ),
            and_(
                Friendship.friend_id == user_id,
                Friendship.status == FriendshipStatus.ACCEPTED.value
            )
        )
    ).all()
    
    return friendships

