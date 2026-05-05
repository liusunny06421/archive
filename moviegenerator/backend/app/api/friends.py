from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_
from app.database import get_db
from app.models.friendship import Friendship, FriendshipStatus
from app.models.user import User
from app.schemas.friendship import FriendshipRequest, FriendshipResponse
from app.utils.auth import get_current_user

router = APIRouter()


@router.post("/request", response_model=FriendshipResponse, status_code=status.HTTP_201_CREATED)
def send_friend_request(
    friend_request: FriendshipRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Send a friend request"""
    if friend_request.friend_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot send friend request to yourself"
        )
    
    # Check if friend exists
    friend = db.query(User).filter(User.id == friend_request.friend_id).first()
    if not friend:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Check if friendship already exists
    existing_friendship = db.query(Friendship).filter(
        or_(
            and_(
                Friendship.user_id == current_user.id,
                Friendship.friend_id == friend_request.friend_id
            ),
            and_(
                Friendship.user_id == friend_request.friend_id,
                Friendship.friend_id == current_user.id
            )
        )
    ).first()
    
    if existing_friendship:
        if existing_friendship.status == FriendshipStatus.ACCEPTED.value:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Already friends"
            )
        elif existing_friendship.status == FriendshipStatus.PENDING.value:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Friend request already pending"
            )
    
    # Create friend request
    db_friendship = Friendship(
        user_id=current_user.id,
        friend_id=friend_request.friend_id,
        status=FriendshipStatus.PENDING.value
    )
    db.add(db_friendship)
    db.commit()
    db.refresh(db_friendship)
    return db_friendship


@router.get("/requests", response_model=List[FriendshipResponse])
def get_friend_requests(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get pending friend requests received by current user"""
    requests = db.query(Friendship).filter(
        and_(
            Friendship.friend_id == current_user.id,
            Friendship.status == FriendshipStatus.PENDING.value
        )
    ).all()
    return requests


@router.put("/accept/{friendship_id}", response_model=FriendshipResponse)
def accept_friend_request(
    friendship_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Accept a friend request"""
    friendship = db.query(Friendship).filter(Friendship.id == friendship_id).first()
    if not friendship:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Friend request not found"
        )
    
    if friendship.friend_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to accept this request"
        )
    
    if friendship.status == FriendshipStatus.ACCEPTED.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Friend request already accepted"
        )
    
    friendship.status = FriendshipStatus.ACCEPTED.value
    db.commit()
    db.refresh(friendship)
    return friendship


@router.get("/", response_model=List[FriendshipResponse])
def get_friends(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get all accepted friends of current user"""
    friendships = db.query(Friendship).filter(
        or_(
            and_(
                Friendship.user_id == current_user.id,
                Friendship.status == FriendshipStatus.ACCEPTED.value
            ),
            and_(
                Friendship.friend_id == current_user.id,
                Friendship.status == FriendshipStatus.ACCEPTED.value
            )
        )
    ).all()
    return friendships


@router.delete("/{friend_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_friend(
    friend_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Remove a friend"""
    friendship = db.query(Friendship).filter(
        or_(
            and_(
                Friendship.user_id == current_user.id,
                Friendship.friend_id == friend_id
            ),
            and_(
                Friendship.user_id == friend_id,
                Friendship.friend_id == current_user.id
            )
        )
    ).first()
    
    if not friendship:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Friendship not found"
        )
    
    db.delete(friendship)
    db.commit()
    return None


@router.get("/feed", response_model=List[dict])
def get_social_feed(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get social feed with friends' recent ratings"""
    # Get all accepted friends
    friendships = db.query(Friendship).filter(
        or_(
            and_(
                Friendship.user_id == current_user.id,
                Friendship.status == FriendshipStatus.ACCEPTED.value
            ),
            and_(
                Friendship.friend_id == current_user.id,
                Friendship.status == FriendshipStatus.ACCEPTED.value
            )
        )
    ).all()
    
    # Get friend IDs
    friend_ids = []
    for friendship in friendships:
        if friendship.user_id == current_user.id:
            friend_ids.append(friendship.friend_id)
        else:
            friend_ids.append(friendship.user_id)
    
    if not friend_ids:
        return []
    
    # Get recent ratings from friends
    from app.models.rating import Rating
    from app.models.movie import Movie
    ratings = db.query(Rating).filter(
        Rating.user_id.in_(friend_ids)
    ).order_by(Rating.created_at.desc()).limit(50).all()
    
    # Format feed items
    feed = []
    for rating in ratings:
        feed.append({
            "id": rating.id,
            "user": {
                "id": rating.user.id,
                "username": rating.user.username
            },
            "movie": {
                "id": rating.movie.id,
                "title": rating.movie.title,
                "poster_path": rating.movie.poster_path
            },
            "rating": rating.rating,
            "review_text": rating.review_text,
            "created_at": rating.created_at
        })
    
    return feed

