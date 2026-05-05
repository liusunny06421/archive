from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_, func
from app.database import get_db
from app.models.user import User
from app.models.rating import Rating
from app.models.watchlist import Watchlist
from app.models.friendship import Friendship, FriendshipStatus
from app.schemas.user import UserResponse
from app.utils.auth import get_current_user
from pydantic import BaseModel

router = APIRouter()


class UserSearchResult(BaseModel):
    id: int
    username: str
    email: str
    total_ratings: int
    total_watchlist: int
    
    class Config:
        from_attributes = True


class UserProfileResponse(BaseModel):
    id: int
    username: str
    email: str
    total_ratings: int
    total_watchlist: int
    friendship_status: Optional[str] = None  # none, pending_sent, pending_received, accepted
    
    class Config:
        from_attributes = True


@router.get("/search", response_model=List[UserSearchResult])
def search_users(
    q: str = Query(..., min_length=1),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Search for users by username (case-insensitive partial match)"""
    # Search for users whose username contains the query string
    users = db.query(User).filter(
        User.username.ilike(f"%{q}%"),
        User.id != current_user.id  # Exclude current user from search results
    ).limit(20).all()
    
    # Add stats for each user
    results = []
    for user in users:
        total_ratings = db.query(Rating).filter(Rating.user_id == user.id).count()
        total_watchlist = db.query(Watchlist).filter(Watchlist.user_id == user.id).count()
        
        results.append(UserSearchResult(
            id=user.id,
            username=user.username,
            email=user.email,
            total_ratings=total_ratings,
            total_watchlist=total_watchlist
        ))
    
    return results


def get_friendship_status(db: Session, user_id: int, other_user_id: int) -> Optional[str]:
    """Helper function to check friendship status between two users"""
    if user_id == other_user_id:
        return None
    
    # Check for existing friendship in either direction
    friendship = db.query(Friendship).filter(
        or_(
            and_(
                Friendship.user_id == user_id,
                Friendship.friend_id == other_user_id
            ),
            and_(
                Friendship.user_id == other_user_id,
                Friendship.friend_id == user_id
            )
        )
    ).first()
    
    if not friendship:
        return "none"
    
    if friendship.status == FriendshipStatus.ACCEPTED.value:
        return "accepted"
    
    # Check if current user sent or received the request
    if friendship.user_id == user_id:
        return "pending_sent"
    else:
        return "pending_received"


@router.get("/{user_id}", response_model=UserProfileResponse)
def get_user_profile(
    user_id: int,
    current_user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get user profile with basic stats and friendship status"""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Get stats
    total_ratings = db.query(Rating).filter(Rating.user_id == user_id).count()
    total_watchlist = db.query(Watchlist).filter(Watchlist.user_id == user_id).count()
    
    # Get friendship status if current user is authenticated
    friendship_status = None
    if current_user:
        friendship_status = get_friendship_status(db, current_user.id, user_id)
    
    return UserProfileResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        total_ratings=total_ratings,
        total_watchlist=total_watchlist,
        friendship_status=friendship_status
    )

