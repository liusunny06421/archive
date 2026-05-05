#!/usr/bin/env python3
"""
Bulk import movies from TMDB API into the database.

Usage:
    python scripts/import_movies.py --pages 50
    python scripts/import_movies.py --pages 100 --start-page 1
    python scripts/import_movies.py --pages 50 --dry-run
"""

import asyncio
import argparse
import sys
from pathlib import Path
from typing import List, Dict, Any, Tuple, Optional
from datetime import datetime

# Add parent directory to path to import app modules
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy.orm import Session
from app.database import SessionLocal, engine, Base
from app.models.movie import Movie
from app.services.tmdb_client import TMDBClient
from app.config import settings


class MovieImporter:
    def __init__(self, dry_run: bool = False):
        self.dry_run = dry_run
        self.tmdb_client = TMDBClient()
        self.stats = {
            'imported': 0,
            'skipped': 0,
            'errors': 0,
            'total_fetched': 0
        }
    
    async def fetch_movies_page(self, page: int, max_retries: int = 3) -> List[Dict[str, Any]]:
        """Fetch a single page of popular movies from TMDB with retry logic."""
        for attempt in range(max_retries):
            try:
                result = await self.tmdb_client.get_popular_movies(page)
                return result.get('results', [])
            except Exception as e:
                if attempt < max_retries - 1:
                    wait_time = (attempt + 1) * 2  # Exponential backoff: 2s, 4s, 6s
                    print(f"  Retrying in {wait_time}s... (attempt {attempt + 1}/{max_retries})")
                    await asyncio.sleep(wait_time)
                else:
                    print(f"  Failed after {max_retries} attempts: {e}")
                    self.stats['errors'] += 1
                    return []
        return []
    
    def get_or_create_movie(self, db: Session, tmdb_data: dict) -> Optional[Tuple[Movie, bool]]:
        """Get existing movie or create new one. Returns (movie, created) or None for adult content."""
        # Filter out adult/pornographic content
        is_adult = tmdb_data.get("adult", False)
        if is_adult:
            return None
        
        movie = db.query(Movie).filter(Movie.tmdb_id == tmdb_data['id']).first()
        if movie:
            # Update is_adult flag if it changed
            if movie.is_adult != is_adult:
                movie.is_adult = is_adult
            return movie, False
        
        formatted_data = self.tmdb_client.format_movie_data(tmdb_data)
        movie = Movie(**formatted_data, is_adult=is_adult)
        return movie, True
    
    def import_movies_batch(self, db: Session, movies_data: List[Dict[str, Any]]):
        """Import a batch of movies into the database."""
        imported_count = 0
        skipped_count = 0
        
        for movie_data in movies_data:
            try:
                result = self.get_or_create_movie(db, movie_data)
                if result is None:
                    # Adult content filtered out
                    skipped_count += 1
                    continue
                
                movie, created = result
                if created:
                    if not self.dry_run:
                        db.add(movie)
                    imported_count += 1
                else:
                    skipped_count += 1
            except Exception as e:
                print(f"Error processing movie {movie_data.get('id', 'unknown')}: {e}")
                self.stats['errors'] += 1
        
        if not self.dry_run and imported_count > 0:
            db.commit()
        
        self.stats['imported'] += imported_count
        self.stats['skipped'] += skipped_count
        self.stats['total_fetched'] += len(movies_data)
        
        return imported_count, skipped_count
    
    async def import_movies(self, pages: int, start_page: int = 1):
        """Import movies from TMDB API."""
        print(f"\n{'='*60}")
        print(f"Movie Import Script")
        print(f"{'='*60}")
        if self.dry_run:
            print("⚠️  DRY RUN MODE - No changes will be saved")
        print(f"Fetching {pages} pages starting from page {start_page}")
        print(f"Expected movies: ~{pages * 20}")
        print(f"{'='*60}\n")
        
        db = SessionLocal()
        
        try:
            total_pages = pages
            for page_num in range(start_page, start_page + pages):
                page_progress = f"[{page_num - start_page + 1}/{total_pages}]"
                print(f"{page_progress} Fetching page {page_num}...", end=" ", flush=True)
                
                # Fetch movies from TMDB
                movies_data = await self.fetch_movies_page(page_num)
                
                if not movies_data:
                    print("❌ No movies found or error occurred")
                    continue
                
                print(f"Found {len(movies_data)} movies", end=" ", flush=True)
                
                # Import batch
                imported, skipped = self.import_movies_batch(db, movies_data)
                
                if imported > 0:
                    print(f"✅ Imported: {imported}, Skipped: {skipped}")
                else:
                    print(f"⏭️  Skipped: {skipped} (all already exist)")
                
                # Rate limiting: TMDB allows 40 requests per 10 seconds
                # We'll add a small delay between pages to be safe
                if page_num < start_page + pages - 1:  # Don't delay after last page
                    await asyncio.sleep(0.25)  # 250ms delay = ~4 requests/second
        
        finally:
            db.close()
        
        # Print summary
        self.print_summary()
    
    def print_summary(self):
        """Print import summary statistics."""
        print(f"\n{'='*60}")
        print("📊 Import Summary")
        print(f"{'='*60}")
        print(f"Total movies fetched: {self.stats['total_fetched']}")
        print(f"✅ Movies imported: {self.stats['imported']}")
        print(f"⏭️  Movies skipped (already exist): {self.stats['skipped']}")
        if self.stats['errors'] > 0:
            print(f"❌ Errors: {self.stats['errors']}")
        print(f"{'='*60}")
        if self.dry_run:
            print("⚠️  This was a DRY RUN - no changes were saved")
        print()


async def main():
    parser = argparse.ArgumentParser(
        description='Import movies from TMDB API into the database',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/import_movies.py --pages 50
  python scripts/import_movies.py --pages 100 --start-page 1
  python scripts/import_movies.py --pages 50 --dry-run
        """
    )
    
    parser.add_argument(
        '--pages',
        type=int,
        default=50,
        help='Number of pages to fetch (default: 50, ~1000 movies)'
    )
    
    parser.add_argument(
        '--start-page',
        type=int,
        default=1,
        help='Starting page number (default: 1)'
    )
    
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Test run without saving to database'
    )
    
    args = parser.parse_args()
    
    # Validate arguments
    if args.pages < 1:
        print("Error: --pages must be at least 1")
        sys.exit(1)
    
    if args.start_page < 1:
        print("Error: --start-page must be at least 1")
        sys.exit(1)
    
    # Check TMDB API key
    if settings.tmdb_api_key == "your-tmdb-api-key-here":
        print("⚠️  Warning: TMDB API key not configured!")
        print("   Set TMDB_API_KEY in your .env file or config.py")
        print("   Get a free API key from: https://www.themoviedb.org/")
        try:
            response = input("\nContinue anyway? (y/n): ")
            if response.lower() != 'y':
                sys.exit(1)
        except (EOFError, KeyboardInterrupt):
            print("\n❌ Cannot proceed without TMDB API key in non-interactive mode.")
            print("   Please set TMDB_API_KEY in your .env file or config.py")
            sys.exit(1)
    
    # Run import
    importer = MovieImporter(dry_run=args.dry_run)
    await importer.import_movies(pages=args.pages, start_page=args.start_page)


if __name__ == "__main__":
    asyncio.run(main())

