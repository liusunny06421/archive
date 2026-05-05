from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import and_
from app.database import get_db
from app.models.excluded_recommendation import ExcludedRecommendation
from app.models.movie import Movie
from app.schemas.excluded_recommendation import ExcludedRecommendationCreate, ExcludedRecommendationResponse
from app.utils.auth import get_current_user
from app.models.user import User

router = APIRouter()


@router.post("/exclude", response_model=ExcludedRecommendationResponse, status_code=status.HTTP_201_CREATED)
def exclude_from_recommendations(
    exclude_data: ExcludedRecommendationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Exclude a movie from recommendations"""
    # Check if movie exists
    movie = db.query(Movie).filter(Movie.id == exclude_data.movie_id).first()
    if not movie:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movie not found"
        )
    
    # Check if already excluded
    existing = db.query(ExcludedRecommendation).filter(
        and_(
            ExcludedRecommendation.user_id == current_user.id,
            ExcludedRecommendation.movie_id == exclude_data.movie_id
        )
    ).first()
    
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Movie already excluded from recommendations"
        )
    
    # Add to excluded recommendations
    db_excluded = ExcludedRecommendation(
        user_id=current_user.id,
        movie_id=exclude_data.movie_id
    )
    db.add(db_excluded)
    db.commit()
    db.refresh(db_excluded)
    
    # Load movie relationship
    db_excluded = db.query(ExcludedRecommendation).options(
        joinedload(ExcludedRecommendation.movie)
    ).filter(ExcludedRecommendation.id == db_excluded.id).first()
    
    return db_excluded


@router.get("/check/{movie_id}", response_model=dict)
def check_if_excluded(
    movie_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Check if a movie is excluded from recommendations"""
    excluded = db.query(ExcludedRecommendation).filter(
        and_(
            ExcludedRecommendation.user_id == current_user.id,
            ExcludedRecommendation.movie_id == movie_id
        )
    ).first()
    
    return {"excluded": excluded is not None}


@router.delete("/{movie_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_exclusion(
    movie_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Remove a movie from excluded recommendations (re-enable it)"""
    excluded_item = db.query(ExcludedRecommendation).filter(
        and_(
            ExcludedRecommendation.user_id == current_user.id,
            ExcludedRecommendation.movie_id == movie_id
        )
    ).first()
    
    if not excluded_item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Movie not in excluded recommendations"
        )
    
    db.delete(excluded_item)
    db.commit()
    return None

