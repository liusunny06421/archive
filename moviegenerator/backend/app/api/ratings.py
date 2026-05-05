from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import and_
from app.database import get_db
from app.models.rating import Rating
from app.models.movie import Movie
from app.schemas.rating import RatingCreate, RatingUpdate, RatingResponse
from app.utils.auth import get_current_user
from app.models.user import User

router = APIRouter()


@router.post("/", response_model=RatingResponse, status_code=status.HTTP_201_CREATED)
def create_rating(
    rating_data: RatingCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create or update a rating for a movie"""
    # Validate rating value
    if rating_data.rating < 1 or rating_data.rating > 5:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Rating must be between 1 and 5"
        )
    
    # Check if movie exists
    movie = db.query(Movie).filter(Movie.id == rating_data.movie_id).first()
    if not movie:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movie not found"
        )
    
    # Check if rating already exists
    existing_rating = db.query(Rating).filter(
        and_(
            Rating.user_id == current_user.id,
            Rating.movie_id == rating_data.movie_id
        )
    ).first()
    
    if existing_rating:
        # Update existing rating
        existing_rating.rating = rating_data.rating
        existing_rating.review_text = rating_data.review_text
        db.commit()
        db.refresh(existing_rating)
        return existing_rating
    
    # Create new rating
    db_rating = Rating(
        user_id=current_user.id,
        movie_id=rating_data.movie_id,
        rating=rating_data.rating,
        review_text=rating_data.review_text
    )
    db.add(db_rating)
    db.commit()
    db.refresh(db_rating)
    return db_rating


@router.get("/movie/{movie_id}", response_model=List[RatingResponse])
def get_movie_ratings(
    movie_id: int,
    db: Session = Depends(get_db)
):
    """Get all ratings for a specific movie (including admin ratings)"""
    # Get all ratings for this movie, ordered by created_at descending
    # This ensures all ratings including admin ratings are included
    # No filtering by user type - all ratings should be included in average calculation
    ratings = db.query(Rating).options(
        joinedload(Rating.user)
    ).filter(Rating.movie_id == movie_id).order_by(Rating.created_at.desc()).all()
    return ratings


@router.get("/user/{user_id}", response_model=List[RatingResponse])
def get_user_ratings(
    user_id: int,
    db: Session = Depends(get_db)
):
    """Get all ratings by a specific user"""
    ratings = db.query(Rating).options(
        joinedload(Rating.movie)
    ).filter(Rating.user_id == user_id).all()
    return ratings


@router.get("/me", response_model=List[RatingResponse])
def get_my_ratings(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get current user's ratings"""
    ratings = db.query(Rating).options(
        joinedload(Rating.movie)
    ).filter(Rating.user_id == current_user.id).all()
    return ratings


@router.put("/{rating_id}", response_model=RatingResponse)
def update_rating(
    rating_id: int,
    rating_update: RatingUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update a rating"""
    rating = db.query(Rating).filter(Rating.id == rating_id).first()
    if not rating:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rating not found"
        )
    
    if rating.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to update this rating"
        )
    
    if rating_update.rating is not None:
        if rating_update.rating < 1 or rating_update.rating > 5:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Rating must be between 1 and 5"
            )
        rating.rating = rating_update.rating
    
    if rating_update.review_text is not None:
        rating.review_text = rating_update.review_text
    
    db.commit()
    db.refresh(rating)
    return rating


@router.delete("/{rating_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_rating(
    rating_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Delete a rating"""
    rating = db.query(Rating).filter(Rating.id == rating_id).first()
    if not rating:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rating not found"
        )
    
    if rating.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to delete this rating"
        )
    
    db.delete(rating)
    db.commit()
    return None

