from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import and_
from app.database import get_db
from app.models.watchlist import Watchlist
from app.models.movie import Movie
from app.schemas.watchlist import WatchlistCreate, WatchlistResponse
from app.utils.auth import get_current_user
from app.models.user import User

router = APIRouter()


@router.post("/add", response_model=WatchlistResponse, status_code=status.HTTP_201_CREATED)
def add_to_watchlist(
    watchlist_data: WatchlistCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Add a movie to watchlist"""
    # Check if movie exists
    movie = db.query(Movie).filter(Movie.id == watchlist_data.movie_id).first()
    if not movie:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movie not found"
        )
    
    # Check if already in watchlist
    existing = db.query(Watchlist).filter(
        and_(
            Watchlist.user_id == current_user.id,
            Watchlist.movie_id == watchlist_data.movie_id
        )
    ).first()
    
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Movie already in watchlist"
        )
    
    # Add to watchlist
    db_watchlist = Watchlist(
        user_id=current_user.id,
        movie_id=watchlist_data.movie_id
    )
    db.add(db_watchlist)
    db.commit()
    db.refresh(db_watchlist)
    return db_watchlist


@router.get("/", response_model=List[WatchlistResponse])
def get_watchlist(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get user's watchlist"""
    watchlist_items = db.query(Watchlist).filter(
        Watchlist.user_id == current_user.id
    ).order_by(Watchlist.created_at.desc()).all()
    return watchlist_items


@router.get("/user/{user_id}", response_model=List[WatchlistResponse])
def get_user_watchlist(
    user_id: int,
    db: Session = Depends(get_db)
):
    """Get watchlist for any user (public access)"""
    # Verify user exists
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Get watchlist items with movie details
    watchlist_items = db.query(Watchlist).options(
        joinedload(Watchlist.movie)
    ).filter(
        Watchlist.user_id == user_id
    ).order_by(Watchlist.created_at.desc()).all()
    
    return watchlist_items


@router.delete("/{movie_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_from_watchlist(
    movie_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Remove a movie from watchlist"""
    watchlist_item = db.query(Watchlist).filter(
        and_(
            Watchlist.user_id == current_user.id,
            Watchlist.movie_id == movie_id
        )
    ).first()
    
    if not watchlist_item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movie not in watchlist"
        )
    
    db.delete(watchlist_item)
    db.commit()
    return None

