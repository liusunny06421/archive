#!/usr/bin/env python3
"""
Import movies and ratings from CSV files.

Usage:
    python scripts/import_csv_data.py --movie-csv /path/to/movie.csv --rating-csv /path/to/rating.csv --user-id 1
"""

import argparse
import csv
import sys
from pathlib import Path
from datetime import datetime
from typing import Dict, Set

# Add parent directory to path to import app modules
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.database import SessionLocal
from app.models.movie import Movie
from app.models.user import User
from app.models.rating import Rating
from app.utils.auth import get_password_hash


def parse_date(date_str: str):
    """Parse date string, handling various formats."""
    if not date_str or date_str.strip() == '':
        return None
    
    # Try different date formats
    formats = ['%Y-%m-%d', '%Y', '%m/%d/%Y', '%d/%m/%Y']
    for fmt in formats:
        try:
            return datetime.strptime(date_str.strip(), fmt).date()
        except ValueError:
            continue
    
    # If no format works, try to extract year
    try:
        year = int(date_str.strip()[:4])
        if 1900 <= year <= 2100:
            return datetime(year, 1, 1).date()
    except (ValueError, IndexError):
        pass
    
    return None


def parse_genres(genres_str: str):
    """Parse genres string (pipe-separated) into list."""
    if not genres_str or genres_str.strip() == '':
        return []
    return [g.strip() for g in genres_str.split('|') if g.strip()]


def convert_rating(rating: float) -> int:
    """Convert decimal rating (0.5-5.0) to integer (1-5)."""
    # Round to nearest integer, clamp to 1-5
    rounded = round(rating)
    return max(1, min(5, rounded))


def create_user(db: Session, username: str, email: str, password: str = "test123") -> User:
    """Create a new user account."""
    # Check if user already exists
    existing_user = db.query(User).filter(User.username == username).first()
    if existing_user:
        print(f"User '{username}' already exists. Using existing user.")
        return existing_user
    
    user = User(
        username=username,
        email=email,
        password_hash=get_password_hash(password),
        is_admin=False
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    print(f"✅ Created user: {username} (ID: {user.id})")
    return user


def import_movies(db: Session, movie_csv_path: str) -> Dict[int, Movie]:
    """Import movies from CSV. Returns dict mapping movieId -> Movie."""
    print(f"\n📽️  Importing movies from {movie_csv_path}...")
    
    movies_map = {}
    imported = 0
    skipped = 0
    errors = 0
    
    with open(movie_csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        
        for row_num, row in enumerate(reader, start=2):  # Start at 2 (row 1 is header)
            try:
                movie_id = int(row['movieId'])
                title = row['title'].strip()
                genres_str = row.get('genres', '')
                
                # Check if movie already exists (by tmdb_id, which we'll use as movieId)
                existing_movie = db.query(Movie).filter(Movie.tmdb_id == movie_id).first()
                if existing_movie:
                    movies_map[movie_id] = existing_movie
                    skipped += 1
                    continue
                
                # Parse genres
                genres = parse_genres(genres_str)
                
                # Try to extract release date from title (e.g., "Toy Story (1995)")
                release_date = None
                if '(' in title and ')' in title:
                    # Extract year from parentheses
                    import re
                    year_match = re.search(r'\((\d{4})\)', title)
                    if year_match:
                        try:
                            year = int(year_match.group(1))
                            if 1900 <= year <= 2100:
                                release_date = datetime(year, 1, 1).date()
                        except ValueError:
                            pass
                
                # Create movie
                movie = Movie(
                    tmdb_id=movie_id,  # Using movieId as tmdb_id for now
                    title=title,
                    overview=None,  # Not available in CSV
                    release_date=release_date,
                    poster_path=None,  # Not available in CSV
                    genres=genres if genres else None
                )
                
                db.add(movie)
                movies_map[movie_id] = movie
                imported += 1
                
                # Commit in batches for performance
                if imported % 1000 == 0:
                    db.commit()
                    print(f"  Processed {row_num} rows, imported {imported} movies...")
                    
            except Exception as e:
                errors += 1
                if errors <= 10:  # Only print first 10 errors
                    print(f"  ⚠️  Error on row {row_num}: {e}")
                continue
    
    # Final commit
    db.commit()
    
    print(f"✅ Movies imported: {imported}, skipped: {skipped}, errors: {errors}")
    print(f"   Total movies in map: {len(movies_map)}")
    
    return movies_map


def import_ratings(db: Session, rating_csv_path: str, user: User, movies_map: Dict[int, Movie], user_id: int):
    """Import ratings for a specific user from CSV."""
    print(f"\n⭐ Importing ratings for user {user_id} from {rating_csv_path}...")
    
    imported = 0
    skipped = 0
    errors = 0
    movies_not_found = set()
    
    with open(rating_csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        
        for row_num, row in enumerate(reader, start=2):
            try:
                csv_user_id = int(row['userId'])
                
                # Only process ratings for the specified user
                if csv_user_id != user_id:
                    continue
                
                movie_id = int(row['movieId'])
                rating_value = float(row['rating'])
                
                # Check if movie exists
                if movie_id not in movies_map:
                    movies_not_found.add(movie_id)
                    errors += 1
                    continue
                
                movie = movies_map[movie_id]
                
                # Convert rating to integer (1-5)
                rating_int = convert_rating(rating_value)
                
                # Check if rating already exists
                existing_rating = db.query(Rating).filter(
                    Rating.user_id == user.id,
                    Rating.movie_id == movie.id
                ).first()
                
                if existing_rating:
                    # Update existing rating
                    existing_rating.rating = rating_int
                    skipped += 1
                else:
                    # Create new rating
                    rating = Rating(
                        user_id=user.id,
                        movie_id=movie.id,
                        rating=rating_int
                    )
                    db.add(rating)
                    imported += 1
                
                # Commit in batches
                if (imported + skipped) % 1000 == 0:
                    db.commit()
                    print(f"  Processed ratings... imported: {imported}, skipped: {skipped}")
                    
            except Exception as e:
                errors += 1
                if errors <= 10:
                    print(f"  ⚠️  Error on row {row_num}: {e}")
                continue
    
    # Final commit
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        print(f"  ⚠️  Integrity error on commit: {e}")
        print(f"  This might be due to duplicate ratings. Continuing...")
    
    print(f"✅ Ratings imported: {imported}, skipped: {skipped}, errors: {errors}")
    if movies_not_found:
        print(f"   ⚠️  {len(movies_not_found)} movies from ratings not found in movie.csv")
        if len(movies_not_found) <= 10:
            print(f"   Missing movie IDs: {sorted(list(movies_not_found))[:10]}")


def main():
    parser = argparse.ArgumentParser(
        description='Import movies and ratings from CSV files',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/import_csv_data.py --movie-csv /path/to/movie.csv --rating-csv /path/to/rating.csv --user-id 1
  python scripts/import_csv_data.py --movie-csv /path/to/movie.csv --rating-csv /path/to/rating.csv --user-id 1 --username test_user
        """
    )
    
    parser.add_argument(
        '--movie-csv',
        type=str,
        required=True,
        help='Path to movie.csv file'
    )
    
    parser.add_argument(
        '--rating-csv',
        type=str,
        required=True,
        help='Path to rating.csv file'
    )
    
    parser.add_argument(
        '--user-id',
        type=int,
        required=True,
        help='User ID from the rating.csv to import ratings for'
    )
    
    parser.add_argument(
        '--username',
        type=str,
        default=None,
        help='Username for the created account (default: csv_user_{user_id})'
    )
    
    parser.add_argument(
        '--email',
        type=str,
        default=None,
        help='Email for the created account (default: csv_user_{user_id}@example.com)'
    )
    
    args = parser.parse_args()
    
    # Validate CSV files exist
    movie_csv = Path(args.movie_csv)
    rating_csv = Path(args.rating_csv)
    
    if not movie_csv.exists():
        print(f"❌ Error: Movie CSV file not found: {movie_csv}")
        sys.exit(1)
    
    if not rating_csv.exists():
        print(f"❌ Error: Rating CSV file not found: {rating_csv}")
        sys.exit(1)
    
    # Generate username and email if not provided
    username = args.username or f"csv_user_{args.user_id}"
    email = args.email or f"csv_user_{args.user_id}@example.com"
    
    print(f"\n{'='*60}")
    print(f"CSV Data Import Script")
    print(f"{'='*60}")
    print(f"Movie CSV: {movie_csv}")
    print(f"Rating CSV: {rating_csv}")
    print(f"User ID: {args.user_id}")
    print(f"Username: {username}")
    print(f"Email: {email}")
    print(f"{'='*60}\n")
    
    db = SessionLocal()
    
    try:
        # Step 1: Create user
        print("👤 Creating user account...")
        user = create_user(db, username, email)
        print(f"   User ID in database: {user.id}\n")
        
        # Step 2: Import movies
        movies_map = import_movies(db, str(movie_csv))
        
        # Step 3: Import ratings
        import_ratings(db, str(rating_csv), user, movies_map, args.user_id)
        
        # Summary
        print(f"\n{'='*60}")
        print("📊 Import Summary")
        print(f"{'='*60}")
        print(f"✅ User created: {username} (ID: {user.id})")
        print(f"✅ Movies available: {len(movies_map)}")
        
        # Count ratings for this user
        rating_count = db.query(Rating).filter(Rating.user_id == user.id).count()
        print(f"✅ Ratings imported: {rating_count}")
        print(f"{'='*60}")
        print(f"\n🎉 Import complete!")
        print(f"   You can now log in with username: {username}")
        print(f"   (Password: test123)")
        print()
        
    except Exception as e:
        db.rollback()
        print(f"\n❌ Error during import: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        db.close()


if __name__ == "__main__":
    main()

