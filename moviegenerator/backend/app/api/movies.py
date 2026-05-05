from typing import List, Optional, Set
import asyncio
import re
from difflib import SequenceMatcher
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, or_
from app.database import get_db
from app.models.movie import Movie
from app.models.rating import Rating
from app.schemas.movie import MovieResponse, MovieCreate
from app.services.tmdb_client import TMDBClient
from app.utils.auth import get_current_user
from app.models.user import User

router = APIRouter()
tmdb_client = TMDBClient()


def get_or_create_movie(db: Session, tmdb_data: dict) -> Optional[Movie]:
    """Get movie from DB or create if doesn't exist. Returns None for adult/pornographic content."""
    # Filter out adult/pornographic content (safety check)
    # TMDB's "adult" field flags hardcore pornography, not R-rated movies
    is_adult = tmdb_data.get("adult", False)
    if is_adult:
        return None
    
    # TMDB returns "id", not "tmdb_id" in the raw response
    tmdb_id = tmdb_data.get("tmdb_id") or tmdb_data.get("id")
    movie = db.query(Movie).filter(Movie.tmdb_id == tmdb_id).first()
    if not movie:
        formatted_data = tmdb_client.format_movie_data(tmdb_data)
        movie = Movie(**formatted_data, is_adult=is_adult)
        db.add(movie)
        db.commit()
        db.refresh(movie)
    else:
        # Update is_adult flag if it changed
        if movie.is_adult != is_adult:
            movie.is_adult = is_adult
            db.commit()
            db.refresh(movie)
        # Double-check: never return adult movies, even if they exist in DB
        if movie.is_adult:
            return None
    return movie


@router.get("/search", response_model=List[MovieResponse])
async def search_movies(
    q: str = Query(..., description="Search query"),
    db: Session = Depends(get_db)
):
    """Search for movies using TMDB API"""
    stopwords: Set[str] = {"the", "a", "an", "of", "and", "for", "to", "in", "on", "at", "by"}

    def normalize_tokens(text: str) -> List[str]:
        return [tok for tok in re.findall(r"\w+", text.lower()) if tok]

    def filtered_tokens(text: str) -> List[str]:
        return [tok for tok in normalize_tokens(text) if tok not in stopwords]

    query_tokens = filtered_tokens(q)

    def token_matches(query_token: str, title_tokens: List[str]) -> bool:
        if not title_tokens:
            return False
        # Exact match
        if query_token in title_tokens:
            return True
        # Substring match for small typos or pluralization
        for t in title_tokens:
            if query_token in t or t in query_token:
                if len(query_token) >= 3:
                    return True
        # Fuzzy match allowing minor spelling differences
        for t in title_tokens:
            ratio = SequenceMatcher(None, query_token, t).ratio()
            if ratio >= 0.8:
                return True
        return False

    def matches_query(title: Optional[str]) -> bool:
        if not title:
            return False
        title_tokens = filtered_tokens(title)
        if not title_tokens:
            return False
        if not query_tokens:
            return True
        return all(token_matches(qt, title_tokens) for qt in query_tokens)

    try:
        results = await tmdb_client.search_movies(q)
        movies = []
        for movie_data in results.get("results", []):
            if not matches_query(movie_data.get("title")):
                continue
            movie = get_or_create_movie(db, movie_data)
            if movie:  # Only add if not None (filtered out adult content)
                movies.append(movie)
        return movies
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error searching movies: {str(e)}")


@router.get("/search-local", response_model=List[MovieResponse])
async def search_local_movies(
    q: str = Query(..., description="Search query"),
    db: Session = Depends(get_db)
):
    """Search for movies in local database. If no results found, search TMDB and import automatically."""
    try:
        # First, search locally by title (case-insensitive), excluding adult content
        search_term = f"%{q}%"
        movies = (
            db.query(Movie)
            .filter(Movie.title.ilike(search_term))
            .filter(Movie.is_adult == False)
            .order_by(Movie.title)
            .limit(100)
            .all()
        )
        
        # If no local results found, search TMDB and import automatically
        if not movies:
            try:
                results = await tmdb_client.search_movies(q)
                for movie_data in results.get("results", []):
                    movie = get_or_create_movie(db, movie_data)
                    if movie:  # Only add if not None (filtered out adult content)
                        movies.append(movie)
            except Exception as tmdb_error:
                # If TMDB search fails, just return empty list
                # Don't raise error - user might not have TMDB configured
                pass
        
        return movies
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error searching local movies: {str(e)}")


@router.get("/popular", response_model=List[MovieResponse])
async def get_popular_movies(
    page: int = Query(1, ge=1),
    db: Session = Depends(get_db)
):
    """Get popular movies"""
    try:
        results = await tmdb_client.get_popular_movies(page)
        movies = []
        for movie_data in results.get("results", []):
            movie = get_or_create_movie(db, movie_data)
            if movie:  # Only add if not None (filtered out adult content)
                movies.append(movie)
        return movies
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching popular movies: {str(e)}")


@router.get("/popular-imported", response_model=List[MovieResponse])
async def get_popular_imported_movies(
    limit: int = Query(5, ge=1, le=20),
    db: Session = Depends(get_db)
):
    """Get popular movies from database (already imported, excluding adult content)"""
    # First try to get movies ordered by rating count (excluding adult content)
    movies_with_ratings = (
        db.query(Movie)
        .filter(Movie.is_adult == False)
        .join(Rating)
        .group_by(Movie.id)
        .order_by(func.count(Rating.id).desc())
        .limit(limit)
        .all()
    )
    
    # If we have enough movies with ratings, return them
    if len(movies_with_ratings) >= limit:
        return movies_with_ratings
    
    # Otherwise, supplement with movies that have no ratings yet (excluding adult content)
    movies_needed = limit - len(movies_with_ratings)
    rated_movie_ids = [m.id for m in movies_with_ratings]
    
    additional_movies = (
        db.query(Movie)
        .filter(Movie.is_adult == False)
        .filter(~Movie.id.in_(rated_movie_ids) if rated_movie_ids else True)
        .order_by(Movie.id)
        .limit(movies_needed)
        .all()
    )
    
    return movies_with_ratings + additional_movies


@router.get("/list")
async def list_movies(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db)
):
    """List all imported movies with pagination (excluding adult content)"""
    offset = (page - 1) * page_size
    # Filter out adult/pornographic content
    total = db.query(Movie).filter(Movie.is_adult == False).count()
    movies = (
        db.query(Movie)
        .filter(Movie.is_adult == False)
        .order_by(Movie.id)
        .offset(offset)
        .limit(page_size)
        .all()
    )

    # Batch rating aggregates to avoid N+1 queries
    movie_ids = [movie.id for movie in movies]
    rating_stats = {}
    if movie_ids:
        aggregates = (
            db.query(
                Rating.movie_id,
                func.count(Rating.id).label("count"),
                func.avg(Rating.rating).label("avg"),
            )
            .filter(Rating.movie_id.in_(movie_ids))
            .group_by(Rating.movie_id)
            .all()
        )
        rating_stats = {
            movie_id: {"count": count, "avg": float(avg) if avg is not None else 0.0}
            for movie_id, count, avg in aggregates
        }

    movies_data = []
    for movie in movies:
        stats = rating_stats.get(movie.id, {"count": 0, "avg": 0.0})
        rating_count = stats["count"]
        avg_rating = round(stats["avg"], 2) if rating_count > 0 else 0.0

        movies_data.append({
            "id": movie.id,
            "tmdb_id": movie.tmdb_id,
            "title": movie.title,
            "overview": movie.overview,
            "release_date": movie.release_date,
            "poster_path": movie.poster_path,
            "genres": movie.genres,
            "avg_rating": avg_rating,
            "rating_count": rating_count
        })
    
    return {
        "movies": movies_data,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": (total + page_size - 1) // page_size if total > 0 else 0
    }


@router.get("/trending", response_model=List[MovieResponse])
async def get_trending_movies(
    page: int = Query(1, ge=1),
    db: Session = Depends(get_db)
):
    """Get trending movies"""
    try:
        results = await tmdb_client.get_trending_movies(page)
        movies = []
        for movie_data in results.get("results", []):
            movie = get_or_create_movie(db, movie_data)
            if movie:  # Only add if not None (filtered out adult content)
                movies.append(movie)
        return movies
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching trending movies: {str(e)}")


@router.get("/discover")
async def discover_movies(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    genres: Optional[str] = Query(None, description="Comma-separated genre IDs"),
    country: Optional[str] = Query(None, description="ISO 3166-1 country code (e.g., US, GB, FR)"),
    language: Optional[str] = Query(None, description="ISO 639-1 language code (e.g., en, es, fr)"),
    year: Optional[int] = Query(None, description="Release year"),
    db: Session = Depends(get_db)
):
    """Discover movies with filters using TMDB API (excluding adult content)"""
    try:
        # Interpret "year" as a decade when the value ends with 0 (e.g., 2010 -> 2010-2019)
        year_start = None
        year_end = None
        if year:
            if year % 10 == 0:
                year_start = year
                year_end = year + 9
            else:
                year_start = None
                year_end = None
        results = await tmdb_client.get_discover_movies(
            page=page,
            genres=genres,
            country=country,
            language=language,
            year=year,
            year_start=year_start,
            year_end=year_end
        )
        
        movies = []
        for movie_data in results.get("results", []):
            movie = get_or_create_movie(db, movie_data)
            # Double-check: ensure movie is not adult before adding
            if movie and not movie.is_adult:
                movies.append(movie)
        
        movie_ids = [movie.id for movie in movies]
        rating_stats = {}
        if movie_ids:
            aggregates = (
                db.query(
                    Rating.movie_id,
                    func.count(Rating.id).label("count"),
                    func.avg(Rating.rating).label("avg"),
                )
                .filter(Rating.movie_id.in_(movie_ids))
                .group_by(Rating.movie_id)
                .all()
            )
            rating_stats = {
                movie_id: {"count": count, "avg": float(avg) if avg is not None else 0.0}
                for movie_id, count, avg in aggregates
            }

        # Convert movies to dict format with rating statistics
        movies_data = []
        for movie in movies:
            stats = rating_stats.get(movie.id, {"count": 0, "avg": 0.0})
            rating_count = stats["count"]
            avg_rating = round(stats["avg"], 2) if rating_count > 0 else 0.0

            movies_data.append({
                "id": movie.id,
                "tmdb_id": movie.tmdb_id,
                "title": movie.title,
                "overview": movie.overview,
                "release_date": movie.release_date,
                "poster_path": movie.poster_path,
                "genres": movie.genres,
                "avg_rating": avg_rating,
                "rating_count": rating_count
            })
        
        # TMDB provides total_results and total_pages in the response
        total_results = results.get("total_results", 0)
        total_pages = results.get("total_pages", 0)
        
        return {
            "movies": movies_data,
            "total": total_results,
            "page": page,
            "page_size": len(movies_data),
            "total_pages": total_pages
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error discovering movies: {str(e)}")


@router.get("/genres")
async def get_genres():
    """Get list of official TMDB movie genres"""
    try:
        results = await tmdb_client.get_genre_list()
        return results.get("genres", [])
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching genres: {str(e)}")


@router.get("/{movie_id}", response_model=MovieResponse)
async def get_movie(
    movie_id: int,
    db: Session = Depends(get_db)
):
    """Get movie details by ID (excluding adult content)"""
    movie = db.query(Movie).filter(Movie.id == movie_id).filter(Movie.is_adult == False).first()
    if not movie:
        raise HTTPException(status_code=404, detail="Movie not found")
    return movie


@router.get("/{movie_id}/similar", response_model=List[MovieResponse])
async def get_similar_movies(
    movie_id: int,
    db: Session = Depends(get_db)
):
    """Get similar movies (excluding adult content)"""
    movie = db.query(Movie).filter(Movie.id == movie_id).filter(Movie.is_adult == False).first()
    if not movie:
        raise HTTPException(status_code=404, detail="Movie not found")
    
    try:
        results = await tmdb_client.get_similar_movies(movie.tmdb_id)
        similar_movies = []
        for movie_data in results.get("results", [])[:10]:  # Limit to 10
            similar_movie = get_or_create_movie(db, movie_data)
            # Double-check: ensure movie is not adult before adding
            if similar_movie and not similar_movie.is_adult:
                similar_movies.append(similar_movie)
        return similar_movies
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching similar movies: {str(e)}")


@router.post("/admin/import-bulk")
async def import_bulk_movies(
    pages: int = Query(10, ge=1, le=200, description="Number of pages to import"),
    start_page: int = Query(1, ge=1, description="Starting page number"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Admin endpoint to bulk import movies from TMDB"""
    # Check if user is admin
    if not current_user.is_admin:
        raise HTTPException(
            status_code=403, 
            detail="Admin access required. Only administrators can import movies."
        )
    
    imported_count = 0
    skipped_count = 0
    error_count = 0
    errors = []
    
    try:
        for page_num in range(start_page, start_page + pages):
            try:
                # Fetch movies from TMDB
                results = await tmdb_client.get_popular_movies(page_num)
                
                for movie_data in results.get("results", []):
                    try:
                        # Filter out adult/pornographic content
                        if movie_data.get("adult", False):
                            skipped_count += 1
                            continue
                        
                        # Check if movie already exists (TMDB returns "id", not "tmdb_id")
                        existing_movie = db.query(Movie).filter(
                            Movie.tmdb_id == movie_data["id"]
                        ).first()
                        
                        if not existing_movie:
                            # Create new movie
                            formatted_data = tmdb_client.format_movie_data(movie_data)
                            is_adult = movie_data.get("adult", False)
                            movie = Movie(**formatted_data, is_adult=is_adult)
                            db.add(movie)
                            imported_count += 1
                        else:
                            # Update is_adult flag if it changed
                            is_adult = movie_data.get("adult", False)
                            if existing_movie.is_adult != is_adult:
                                existing_movie.is_adult = is_adult
                            skipped_count += 1
                    except Exception as e:
                        error_count += 1
                        errors.append(f"Movie {movie_data.get('title', 'unknown')}: {str(e)}")
                
                # Commit after each page
                db.commit()
                
                # Rate limiting: TMDB allows 40 requests per 10 seconds
                if page_num < start_page + pages - 1:
                    await asyncio.sleep(0.25)  # 250ms delay between pages
                    
            except Exception as e:
                error_count += 1
                errors.append(f"Page {page_num}: {str(e)}")
                continue
        
        return {
            "success": True,
            "imported": imported_count,
            "skipped": skipped_count,
            "errors": error_count,
            "total_pages": pages,
            "error_details": errors[:10] if errors else []  # Return first 10 errors
        }
        
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500, 
            detail=f"Import failed: {str(e)}"
        )

