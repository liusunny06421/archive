from typing import Dict, List, Tuple, Optional
from sqlalchemy.orm import Session
from sqlalchemy import func, and_, or_
from app.models.pairwise_comparison import PairwiseComparison
from app.models.movie import Movie
from app.models.rating import Rating
from app.models.watchlist import Watchlist
import random
from collections import defaultdict
import math


# Configuration constants
MIN_COMPARISONS_FOR_RATING = 10  # Minimum comparisons before inferring ratings
MAX_ITERATIONS = 100  # Maximum iterations for Bradley-Terry convergence
CONVERGENCE_THRESHOLD = 0.001  # Convergence threshold for score changes
MIN_MOVIE_COMPARISONS = 3  # Minimum comparisons needed for a movie to have a reliable score


def record_comparison(
    db: Session,
    user_id: int,
    movie_a_id: int,
    movie_b_id: int,
    chosen_movie_id: int
) -> PairwiseComparison:
    """Record a pairwise comparison between two movies"""
    # Validate that chosen_movie_id is either movie_a_id or movie_b_id
    if chosen_movie_id not in [movie_a_id, movie_b_id]:
        raise ValueError("chosen_movie_id must be either movie_a_id or movie_b_id")
    
    comparison = PairwiseComparison(
        user_id=user_id,
        movie_a_id=movie_a_id,
        movie_b_id=movie_b_id,
        chosen_movie_id=chosen_movie_id
    )
    db.add(comparison)
    db.commit()
    db.refresh(comparison)
    return comparison


def get_user_comparisons(db: Session, user_id: int) -> List[PairwiseComparison]:
    """Get all comparisons made by a user"""
    return db.query(PairwiseComparison).filter(
        PairwiseComparison.user_id == user_id
    ).all()


def calculate_bradley_terry_scores(
    db: Session,
    user_id: int
) -> Dict[int, float]:
    """
    Calculate Bradley-Terry scores for movies based on pairwise comparisons.
    
    The Bradley-Terry model estimates scores such that:
    P(movie_i beats movie_j) = score_i / (score_i + score_j)
    
    Returns a dictionary mapping movie_id to score.
    """
    comparisons = get_user_comparisons(db, user_id)
    
    if len(comparisons) < MIN_COMPARISONS_FOR_RATING:
        return {}
    
    # Build win/loss matrix
    wins = defaultdict(int)  # wins[i] = number of times movie i was chosen
    matchups = defaultdict(int)  # matchups[(i,j)] = number of times i and j were compared
    movies = set()
    
    for comp in comparisons:
        movie_a = comp.movie_a_id
        movie_b = comp.movie_b_id
        winner = comp.chosen_movie_id
        loser = movie_b if winner == movie_a else movie_a
        
        movies.add(movie_a)
        movies.add(movie_b)
        
        wins[winner] += 1
        matchups[(movie_a, movie_b)] += 1
        matchups[(movie_b, movie_a)] += 1
    
    # Initialize scores to 1.0
    scores = {movie_id: 1.0 for movie_id in movies}
    
    # Iteratively update scores using Bradley-Terry algorithm
    for iteration in range(MAX_ITERATIONS):
        new_scores = {}
        max_change = 0.0
        
        for movie_i in movies:
            # Calculate denominator: sum over all opponents j of (n_ij / (score_i + score_j))
            denominator = 0.0
            for movie_j in movies:
                if movie_i != movie_j:
                    n_ij = matchups.get((movie_i, movie_j), 0)
                    if n_ij > 0:
                        denominator += n_ij / (scores[movie_i] + scores[movie_j])
            
            # Update score: wins_i / denominator
            if denominator > 0:
                new_scores[movie_i] = wins[movie_i] / denominator
            else:
                new_scores[movie_i] = scores[movie_i]
            
            # Track maximum change for convergence check
            change = abs(new_scores[movie_i] - scores[movie_i])
            max_change = max(max_change, change)
        
        scores = new_scores
        
        # Check for convergence
        if max_change < CONVERGENCE_THRESHOLD:
            break
    
    return scores


def derive_rating_from_score(
    score: float,
    min_score: float,
    max_score: float
) -> float:
    """
    Convert Bradley-Terry score to 1-5 star rating using min-max normalization.
    """
    if max_score == min_score:
        return 3.0  # Default to middle rating if all scores are the same
    
    # Normalize to 0-1 range
    normalized = (score - min_score) / (max_score - min_score)
    
    # Scale to 1-5 range
    rating = 1.0 + (normalized * 4.0)
    
    # Clamp to valid range
    return max(1.0, min(5.0, rating))


def calculate_confidence(
    movie_id: int,
    comparisons: List[PairwiseComparison]
) -> float:
    """
    Calculate confidence score for an inferred rating based on number of comparisons.
    Returns a value between 0 and 1.
    """
    # Count how many times this movie was compared
    comparison_count = sum(
        1 for comp in comparisons
        if comp.movie_a_id == movie_id or comp.movie_b_id == movie_id
    )
    
    # Confidence increases with more comparisons, asymptotically approaching 1
    # Using sigmoid-like function
    confidence = min(1.0, comparison_count / (comparison_count + 10))
    
    return confidence


def get_inferred_ratings(
    db: Session,
    user_id: int
) -> List[Dict]:
    """
    Get inferred ratings for all movies based on pairwise comparisons.
    Returns list of dicts with movie_id, inferred_rating, confidence, and comparison_count.
    """
    comparisons = get_user_comparisons(db, user_id)
    
    if len(comparisons) < MIN_COMPARISONS_FOR_RATING:
        return []
    
    # Calculate Bradley-Terry scores
    scores = calculate_bradley_terry_scores(db, user_id)
    
    if not scores:
        return []
    
    # Get min and max scores for normalization
    min_score = min(scores.values())
    max_score = max(scores.values())
    
    # Count comparisons per movie
    comparison_counts = defaultdict(int)
    for comp in comparisons:
        comparison_counts[comp.movie_a_id] += 1
        comparison_counts[comp.movie_b_id] += 1
    
    # Generate inferred ratings
    inferred_ratings = []
    for movie_id, score in scores.items():
        # Only include movies with minimum comparison count
        if comparison_counts[movie_id] >= MIN_MOVIE_COMPARISONS:
            rating = derive_rating_from_score(score, min_score, max_score)
            confidence = calculate_confidence(movie_id, comparisons)
            
            inferred_ratings.append({
                'movie_id': movie_id,
                'inferred_rating': round(rating, 2),
                'confidence': round(confidence, 2),
                'comparison_count': comparison_counts[movie_id]
            })
    
    # Sort by confidence (descending) and then by rating (descending)
    inferred_ratings.sort(key=lambda x: (x['confidence'], x['inferred_rating']), reverse=True)
    
    return inferred_ratings


def get_comparison_pair(
    db: Session,
    user_id: int,
    exclude_rated: bool = True,
    prioritize_watchlist: bool = True
) -> Optional[Tuple[Movie, Movie]]:
    """
    Select a pair of movies for the user to compare.
    
    Strategy:
    1. Exclude movies user has already rated (if exclude_rated=True)
    2. Prioritize movies from watchlist (if prioritize_watchlist=True)
    3. Avoid pairs that have been compared recently
    4. Balance between popular movies and movies needing more comparisons
    """
    # Get movies user has already rated
    rated_movie_ids = set()
    if exclude_rated:
        rated_movies = db.query(Rating.movie_id).filter(
            Rating.user_id == user_id
        ).all()
        rated_movie_ids = {movie_id for (movie_id,) in rated_movies}
    
    # Get recent comparisons to avoid repeating
    recent_comparisons = db.query(PairwiseComparison).filter(
        PairwiseComparison.user_id == user_id
    ).order_by(PairwiseComparison.created_at.desc()).limit(50).all()
    
    # Build set of recently compared pairs
    recent_pairs = set()
    for comp in recent_comparisons:
        pair = tuple(sorted([comp.movie_a_id, comp.movie_b_id]))
        recent_pairs.add(pair)
    
    # Get candidate movies
    candidate_movies = db.query(Movie).filter(
        ~Movie.id.in_(rated_movie_ids) if rated_movie_ids else True
    )
    
    # Prioritize watchlist movies if requested
    if prioritize_watchlist:
        watchlist_movie_ids = [
            item.movie_id for item in db.query(Watchlist.movie_id).filter(
                Watchlist.user_id == user_id
            ).all()
        ]
        
        if len(watchlist_movie_ids) >= 2:
            # Get watchlist movies
            watchlist_movies = candidate_movies.filter(
                Movie.id.in_(watchlist_movie_ids)
            ).all()
            
            if len(watchlist_movies) >= 2:
                # Try to find a non-recent pair from watchlist
                for _ in range(20):  # Try up to 20 times
                    movie_a, movie_b = random.sample(watchlist_movies, 2)
                    pair = tuple(sorted([movie_a.id, movie_b.id]))
                    if pair not in recent_pairs:
                        return (movie_a, movie_b)
    
    # Fall back to all candidate movies
    all_candidates = candidate_movies.limit(200).all()
    
    if len(all_candidates) < 2:
        return None
    
    # Try to find a non-recent pair
    for _ in range(30):  # Try up to 30 times
        movie_a, movie_b = random.sample(all_candidates, 2)
        pair = tuple(sorted([movie_a.id, movie_b.id]))
        if pair not in recent_pairs:
            return (movie_a, movie_b)
    
    # If we can't find a non-recent pair, just return a random pair
    movie_a, movie_b = random.sample(all_candidates, 2)
    return (movie_a, movie_b)


def get_comparison_stats(db: Session, user_id: int) -> Dict:
    """Get statistics about user's comparisons"""
    comparisons = get_user_comparisons(db, user_id)
    
    unique_movies = set()
    for comp in comparisons:
        unique_movies.add(comp.movie_a_id)
        unique_movies.add(comp.movie_b_id)
    
    inferred_ratings = get_inferred_ratings(db, user_id)
    
    avg_confidence = 0.0
    if inferred_ratings:
        avg_confidence = sum(r['confidence'] for r in inferred_ratings) / len(inferred_ratings)
    
    return {
        'total_comparisons': len(comparisons),
        'unique_movies_compared': len(unique_movies),
        'inferred_ratings_count': len(inferred_ratings),
        'average_confidence': round(avg_confidence, 2)
    }

