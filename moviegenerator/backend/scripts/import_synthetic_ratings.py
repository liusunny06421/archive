#!/usr/bin/env python3
"""
Import synthetic user profiles and ratings from CSV with TMDB validation.

This script:
1. Creates user profiles for each distinct user ID (U001-U050)
2. Validates movie names by fetching from TMDB API using tmdb_id
3. Only imports ratings for movies where TMDB title matches CSV movie_name (fuzzy matching)
4. Logs flagged movies (name mismatches) to a file

Usage:
    python scripts/import_synthetic_ratings.py --csv /path/to/synthetic_movie_ratings.csv
"""

import argparse
import asyncio
import csv
import sys
import time
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Tuple, Optional
from collections import defaultdict
from difflib import SequenceMatcher

# Add parent directory to path to import app modules
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.database import SessionLocal
from app.models.movie import Movie
from app.models.user import User
from app.models.rating import Rating
from app.utils.auth import get_password_hash
from app.services.tmdb_client import TMDBClient
from app.config import settings


class ImportStats:
    """Track import statistics"""
    def __init__(self):
        self.users_created = 0
        self.users_existing = 0
        self.movies_imported = 0
        self.movies_existing = 0
        self.ratings_created = 0
        self.ratings_updated = 0
        self.movies_flagged = 0
        self.movies_not_found = 0
        self.errors = 0


def normalize_title(title: str) -> str:
    """Normalize movie title for comparison"""
    # Convert to lowercase
    title = title.lower().strip()
    
    # Remove common articles at the beginning
    for article in ['the ', 'a ', 'an ']:
        if title.startswith(article):
            title = title[len(article):]
    
    # Remove special characters but keep spaces
    import re
    title = re.sub(r'[^\w\s]', '', title)
    
    # Normalize spaces
    title = ' '.join(title.split())
    
    return title


def fuzzy_match(str1: str, str2: str, threshold: float = 0.85) -> Tuple[bool, float]:
    """
    Compare two strings using fuzzy matching.
    Returns (is_match, similarity_score)
    """
    # Normalize both strings
    norm1 = normalize_title(str1)
    norm2 = normalize_title(str2)
    
    # Calculate similarity
    similarity = SequenceMatcher(None, norm1, norm2).ratio()
    
    # Check if similarity meets threshold
    is_match = similarity >= threshold
    
    return is_match, similarity


def create_user(db: Session, user_id: str, stats: ImportStats) -> User:
    """Create a new user account for the given user_id (e.g., 'U001')"""
    username = f"synthetic_user_{user_id}"
    email = f"synthetic_user_{user_id}@example.com"
    
    # Check if user already exists
    existing_user = db.query(User).filter(User.username == username).first()
    if existing_user:
        stats.users_existing += 1
        return existing_user
    
    user = User(
        username=username,
        email=email,
        password_hash=get_password_hash("test123"),
        is_admin=False
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    stats.users_created += 1
    return user


def read_csv_data(csv_path: str) -> Dict[str, List[Dict]]:
    """
    Read CSV and group ratings by user_id.
    Returns dict: {user_id: [list of rating rows]}
    """
    print(f"\n📖 Reading CSV file: {csv_path}")
    
    user_ratings = defaultdict(list)
    total_rows = 0
    
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        
        for row in reader:
            user_id = row['user_id']
            user_ratings[user_id].append({
                'movie_name': row['movie_name'],
                'tmdb_id': int(row['tmdb_id']),
                'rating': int(row['rating'])
            })
            total_rows += 1
    
    print(f"✅ Read {total_rows} rows for {len(user_ratings)} users")
    return dict(user_ratings)


async def get_or_create_movie(
    db: Session,
    tmdb_client: TMDBClient,
    tmdb_id: int,
    csv_movie_name: str,
    stats: ImportStats,
    log_file
) -> Optional[Movie]:
    """
    Fetch movie from TMDB, validate name, and create/return Movie object.
    Returns None if movie doesn't match or fails validation.
    """
    try:
        # Check if movie already exists in database
        existing_movie = db.query(Movie).filter(Movie.tmdb_id == tmdb_id).first()
        if existing_movie:
            stats.movies_existing += 1
            return existing_movie
        
        # Fetch movie details from TMDB
        tmdb_data = await tmdb_client.get_movie_details(tmdb_id)
        
        # Filter out adult/pornographic content
        if tmdb_data.get("adult", False):
            log_entry = (
                f"TMDB ID: {tmdb_id}, "
                f"CSV Name: \"{csv_movie_name}\", "
                f"TMDB Name: \"{tmdb_data.get('title', '')}\", "
                f"Reason: Adult/pornographic content filtered out\n"
            )
            log_file.write(log_entry)
            stats.movies_flagged += 1
            return None
        
        tmdb_title = tmdb_data.get('title', '')
        
        # Validate name match using fuzzy matching
        is_match, similarity = fuzzy_match(csv_movie_name, tmdb_title)
        
        if not is_match:
            # Log flagged movie
            log_entry = (
                f"TMDB ID: {tmdb_id}, "
                f"CSV Name: \"{csv_movie_name}\", "
                f"TMDB Name: \"{tmdb_title}\", "
                f"Similarity: {similarity:.2f}\n"
            )
            log_file.write(log_entry)
            stats.movies_flagged += 1
            return None
        
        # Create movie in database
        formatted_data = tmdb_client.format_movie_data(tmdb_data)
        is_adult = tmdb_data.get("adult", False)
        movie = Movie(**formatted_data, is_adult=is_adult)
        db.add(movie)
        db.flush()  # Flush to get the movie.id without committing
        stats.movies_imported += 1
        
        return movie
        
    except Exception as e:
        db.rollback()  # Rollback on error
        if "404" in str(e) or "Not Found" in str(e):
            stats.movies_not_found += 1
            log_file.write(
                f"TMDB ID: {tmdb_id}, "
                f"CSV Name: \"{csv_movie_name}\", "
                f"Error: Movie not found in TMDB\n"
            )
        else:
            stats.errors += 1
            log_file.write(
                f"TMDB ID: {tmdb_id}, "
                f"CSV Name: \"{csv_movie_name}\", "
                f"Error: {str(e)}\n"
            )
        return None


def create_or_update_rating(
    db: Session,
    user: User,
    movie: Movie,
    rating_value: int,
    stats: ImportStats
) -> None:
    """Create or update a rating"""
    existing_rating = db.query(Rating).filter(
        Rating.user_id == user.id,
        Rating.movie_id == movie.id
    ).first()
    
    if existing_rating:
        existing_rating.rating = rating_value
        stats.ratings_updated += 1
    else:
        rating = Rating(
            user_id=user.id,
            movie_id=movie.id,
            rating=rating_value
        )
        db.add(rating)
        stats.ratings_created += 1


async def process_user_ratings(
    db: Session,
    tmdb_client: TMDBClient,
    user_id: str,
    ratings_data: List[Dict],
    stats: ImportStats,
    log_file
) -> None:
    """Process all ratings for a single user"""
    print(f"\n👤 Processing user {user_id} ({len(ratings_data)} ratings)...")
    
    # Create user
    user = create_user(db, user_id, stats)
    
    # Process each rating
    api_calls = 0
    last_batch_time = time.time()
    
    for idx, rating_data in enumerate(ratings_data, 1):
        try:
            # Rate limiting: 40 requests per 10 seconds
            if api_calls >= 40:
                elapsed = time.time() - last_batch_time
                if elapsed < 10:
                    sleep_time = 10 - elapsed
                    print(f"  ⏳ Rate limiting: sleeping {sleep_time:.1f}s...")
                    await asyncio.sleep(sleep_time)
                api_calls = 0
                last_batch_time = time.time()
            
            # Get or create movie with validation
            movie = await get_or_create_movie(
                db,
                tmdb_client,
                rating_data['tmdb_id'],
                rating_data['movie_name'],
                stats,
                log_file
            )
            
            api_calls += 1
            
            # Only create rating if movie was successfully created/found
            if movie and movie.id:
                # Create rating
                create_or_update_rating(
                    db,
                    user,
                    movie,
                    rating_data['rating'],
                    stats
                )
            
            # Commit in batches
            if idx % 100 == 0:
                try:
                    db.commit()
                    print(f"  Progress: {idx}/{len(ratings_data)} ratings processed")
                except Exception as commit_error:
                    db.rollback()
                    print(f"  ⚠️ Commit error at {idx}: {commit_error}")
        
        except Exception as e:
            db.rollback()  # Rollback on error to reset the session
            stats.errors += 1
            log_file.write(
                f"User: {user_id}, "
                f"TMDB ID: {rating_data['tmdb_id']}, "
                f"Error: {str(e)}\n"
            )
            continue
    
    # Final commit for this user
    try:
        db.commit()
        print(f"✅ Completed user {user_id}")
    except Exception as e:
        db.rollback()
        print(f"⚠️ Final commit error for user {user_id}: {e}")


async def import_all_users(
    db: Session,
    csv_path: str,
    log_file_path: str
) -> ImportStats:
    """Main import function"""
    stats = ImportStats()
    tmdb_client = TMDBClient()
    
    # Read CSV data
    user_ratings = read_csv_data(csv_path)
    
    # Open log file
    with open(log_file_path, 'w', encoding='utf-8') as log_file:
        log_file.write(f"Flagged Movies Log - {datetime.now()}\n")
        log_file.write("=" * 80 + "\n\n")
        
        # Process each user
        for user_id in sorted(user_ratings.keys()):
            try:
                await process_user_ratings(
                    db,
                    tmdb_client,
                    user_id,
                    user_ratings[user_id],
                    stats,
                    log_file
                )
            except Exception as e:
                print(f"❌ Error processing user {user_id}: {e}")
                stats.errors += 1
                continue
    
    return stats


def print_summary(stats: ImportStats, log_file_path: str):
    """Print final summary"""
    print(f"\n{'=' * 80}")
    print("📊 Import Summary")
    print(f"{'=' * 80}")
    print(f"\n👥 Users:")
    print(f"   - Created: {stats.users_created}")
    print(f"   - Already existed: {stats.users_existing}")
    print(f"   - Total: {stats.users_created + stats.users_existing}")
    
    print(f"\n🎬 Movies:")
    print(f"   - Imported: {stats.movies_imported}")
    print(f"   - Already existed: {stats.movies_existing}")
    print(f"   - Flagged (name mismatch): {stats.movies_flagged}")
    print(f"   - Not found in TMDB: {stats.movies_not_found}")
    print(f"   - Total validated: {stats.movies_imported + stats.movies_existing}")
    
    print(f"\n⭐ Ratings:")
    print(f"   - Created: {stats.ratings_created}")
    print(f"   - Updated: {stats.ratings_updated}")
    print(f"   - Total: {stats.ratings_created + stats.ratings_updated}")
    
    print(f"\n⚠️  Errors: {stats.errors}")
    
    print(f"\n📝 Flagged movies logged to: {log_file_path}")
    print(f"{'=' * 80}")
    print(f"\n🎉 Import complete!")
    print(f"   Users can log in with username: synthetic_user_U001, etc.")
    print(f"   Password: test123\n")


def main():
    parser = argparse.ArgumentParser(
        description='Import synthetic user profiles and ratings from CSV with TMDB validation',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Example:
  python scripts/import_synthetic_ratings.py --csv /path/to/synthetic_movie_ratings.csv
        """
    )
    
    parser.add_argument(
        '--csv',
        type=str,
        required=True,
        help='Path to synthetic movie ratings CSV file'
    )
    
    parser.add_argument(
        '--log',
        type=str,
        default='flagged_movies.log',
        help='Path to log file for flagged movies (default: flagged_movies.log)'
    )
    
    args = parser.parse_args()
    
    # Validate CSV file exists
    csv_path = Path(args.csv)
    if not csv_path.exists():
        print(f"❌ Error: CSV file not found: {csv_path}")
        sys.exit(1)
    
    # Check TMDB API key
    if settings.tmdb_api_key == "your-tmdb-api-key-here":
        print("❌ Error: TMDB API key not configured!")
        print("   Set TMDB_API_KEY in your .env file or config.py")
        sys.exit(1)
    
    print(f"\n{'=' * 80}")
    print(f"Synthetic Ratings Import Script")
    print(f"{'=' * 80}")
    print(f"CSV File: {csv_path}")
    print(f"Log File: {args.log}")
    print(f"{'=' * 80}")
    
    db = SessionLocal()
    
    try:
        # Run async import
        stats = asyncio.run(import_all_users(db, str(csv_path), args.log))
        
        # Print summary
        print_summary(stats, args.log)
        
    except Exception as e:
        db.rollback()
        print(f"\n❌ Fatal error during import: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        db.close()


if __name__ == "__main__":
    main()

