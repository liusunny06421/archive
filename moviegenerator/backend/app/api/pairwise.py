from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.user import User
from app.models.movie import Movie
from app.models.rating import Rating
from app.utils.auth import get_current_user
from app.schemas.pairwise_comparison import (
    PairwiseComparisonCreate,
    PairwiseComparisonResponse,
    ComparisonPairRequest,
    ComparisonPairResponse,
    InferredRating,
    InferredRatingsResponse,
    ComparisonStats
)
from app.services.pairwise_rating import (
    record_comparison,
    get_comparison_pair,
    get_inferred_ratings,
    get_comparison_stats,
    get_user_comparisons
)

router = APIRouter()


@router.post("/comparison", response_model=PairwiseComparisonResponse, status_code=status.HTTP_201_CREATED)
def submit_comparison(
    comparison_data: PairwiseComparisonCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Submit a pairwise comparison between two movies"""
    # Validate that movies exist
    movie_a = db.query(Movie).filter(Movie.id == comparison_data.movie_a_id).first()
    movie_b = db.query(Movie).filter(Movie.id == comparison_data.movie_b_id).first()
    
    if not movie_a or not movie_b:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="One or both movies not found"
        )
    
    # Validate that chosen movie is one of the two
    if comparison_data.chosen_movie_id not in [comparison_data.movie_a_id, comparison_data.movie_b_id]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Chosen movie must be either movie_a or movie_b"
        )
    
    # Validate that the two movies are different
    if comparison_data.movie_a_id == comparison_data.movie_b_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot compare a movie to itself"
        )
    
    try:
        comparison = record_comparison(
            db=db,
            user_id=current_user.id,
            movie_a_id=comparison_data.movie_a_id,
            movie_b_id=comparison_data.movie_b_id,
            chosen_movie_id=comparison_data.chosen_movie_id
        )
        return comparison
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@router.get("/pair", response_model=ComparisonPairResponse)
def get_pair_to_compare(
    exclude_rated: bool = True,
    prioritize_watchlist: bool = True,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get a pair of movies for the user to compare"""
    pair = get_comparison_pair(
        db=db,
        user_id=current_user.id,
        exclude_rated=exclude_rated,
        prioritize_watchlist=prioritize_watchlist
    )
    
    if not pair:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No suitable movie pair found. Try adding more movies to your watchlist or rating fewer movies."
        )
    
    movie_a, movie_b = pair
    
    # Get total comparisons count
    total_comparisons = len(get_user_comparisons(db, current_user.id))
    
    return ComparisonPairResponse(
        movie_a=movie_a,
        movie_b=movie_b,
        total_comparisons=total_comparisons
    )


@router.get("/ratings", response_model=InferredRatingsResponse)
def get_inferred_ratings_endpoint(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get inferred ratings based on pairwise comparisons"""
    inferred_ratings_data = get_inferred_ratings(db, current_user.id)
    
    # Fetch movie details for each rating
    ratings_with_movies = []
    for rating_data in inferred_ratings_data:
        movie = db.query(Movie).filter(Movie.id == rating_data['movie_id']).first()
        if movie:
            ratings_with_movies.append(
                InferredRating(
                    movie_id=rating_data['movie_id'],
                    movie=movie,
                    inferred_rating=rating_data['inferred_rating'],
                    confidence=rating_data['confidence'],
                    comparison_count=rating_data['comparison_count']
                )
            )
    
    total_comparisons = len(get_user_comparisons(db, current_user.id))
    
    return InferredRatingsResponse(
        ratings=ratings_with_movies,
        total_comparisons=total_comparisons,
        min_comparisons_threshold=10
    )


@router.post("/sync-ratings", status_code=status.HTTP_200_OK)
def sync_inferred_to_actual_ratings(
    min_confidence: float = 0.7,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Sync inferred ratings to actual ratings table.
    Only syncs ratings with confidence above min_confidence threshold.
    """
    inferred_ratings_data = get_inferred_ratings(db, current_user.id)
    
    synced_count = 0
    skipped_count = 0
    
    for rating_data in inferred_ratings_data:
        # Only sync high-confidence ratings
        if rating_data['confidence'] >= min_confidence:
            movie_id = rating_data['movie_id']
            inferred_rating = rating_data['inferred_rating']
            
            # Check if user already has a rating for this movie
            existing_rating = db.query(Rating).filter(
                Rating.user_id == current_user.id,
                Rating.movie_id == movie_id
            ).first()
            
            if not existing_rating:
                # Create new rating (rounded to nearest integer)
                new_rating = Rating(
                    user_id=current_user.id,
                    movie_id=movie_id,
                    rating=round(inferred_rating),
                    review_text=f"Rating inferred from pairwise comparisons (confidence: {rating_data['confidence']})"
                )
                db.add(new_rating)
                synced_count += 1
            else:
                skipped_count += 1
        else:
            skipped_count += 1
    
    db.commit()
    
    return {
        "message": f"Successfully synced {synced_count} ratings",
        "synced_count": synced_count,
        "skipped_count": skipped_count,
        "min_confidence": min_confidence
    }


@router.get("/stats", response_model=ComparisonStats)
def get_user_comparison_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get statistics about user's pairwise comparisons"""
    stats = get_comparison_stats(db, current_user.id)
    return ComparisonStats(**stats)


@router.get("/history", response_model=List[PairwiseComparisonResponse])
def get_comparison_history(
    limit: int = 50,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get user's comparison history"""
    comparisons = get_user_comparisons(db, current_user.id)
    
    # Sort by created_at descending and limit
    comparisons.sort(key=lambda x: x.created_at, reverse=True)
    comparisons = comparisons[:limit]
    
    return comparisons

