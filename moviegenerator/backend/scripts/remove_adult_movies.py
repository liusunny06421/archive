#!/usr/bin/env python3
"""
Remove pornographic movies from the database by checking TMDB API.
This only removes hardcore pornography, not R-rated movies.

Usage:
    python scripts/remove_adult_movies.py
    python scripts/remove_adult_movies.py --dry-run
"""

import asyncio
import argparse
import sys
from pathlib import Path

# Add parent directory to path to import app modules
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy.orm import Session
from app.database import SessionLocal
from app.models.movie import Movie
from app.services.tmdb_client import TMDBClient

async def remove_adult_movies(dry_run: bool = False):
    """Check all movies against TMDB and remove pornographic content"""
    db = SessionLocal()
    tmdb_client = TMDBClient()
    
    try:
        movies = db.query(Movie).all()
        removed_count = 0
        updated_count = 0
        
        print(f"\n{'='*60}")
        print(f"Adult Movie Cleanup Script")
        print(f"{'='*60}")
        if dry_run:
            print("⚠️  DRY RUN MODE - No changes will be saved")
        print(f"Checking {len(movies)} movies for pornographic content...")
        print("(This only removes hardcore pornography, R-rated movies are kept)\n")
        
        for i, movie in enumerate(movies, 1):
            try:
                # Get movie details from TMDB
                tmdb_data = await tmdb_client.get_movie_details(movie.tmdb_id)
                is_adult = tmdb_data.get("adult", False)
                
                if is_adult:
                    print(f"[{i}/{len(movies)}] Removing: {movie.title} (ID: {movie.id}, TMDB: {movie.tmdb_id})")
                    if not dry_run:
                        db.delete(movie)
                    removed_count += 1
                    
                    # Commit every 10 deletions
                    if not dry_run and removed_count % 10 == 0:
                        db.commit()
                        print(f"  (Committed {removed_count} deletions so far)")
                elif movie.is_adult != is_adult:
                    # Update the flag if it's incorrect
                    if not dry_run:
                        movie.is_adult = is_adult
                    updated_count += 1
                
                # Rate limiting: TMDB allows 40 requests per 10 seconds
                await asyncio.sleep(0.25)
                
            except Exception as e:
                print(f"Error checking movie {movie.id} ({movie.title}): {e}")
                continue
        
        if not dry_run:
            db.commit()
        
        print(f"\n{'='*60}")
        print("📊 Cleanup Summary")
        print(f"{'='*60}")
        print(f"✅ Removed {removed_count} pornographic movies from database")
        print(f"🔄 Updated {updated_count} movies with correct is_adult flag")
        print(f"✅ Kept {len(movies) - removed_count} movies (including R-rated content)")
        print(f"{'='*60}")
        if dry_run:
            print("⚠️  This was a DRY RUN - no changes were saved")
        print()
        
    finally:
        db.close()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description='Remove pornographic movies from the database',
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Test run without saving to database'
    )
    
    args = parser.parse_args()
    
    asyncio.run(remove_adult_movies(dry_run=args.dry_run))

