#!/usr/bin/env python3
"""
Script to add movies to a user's watchlist.
Searches for movies locally first, then imports from TMDB if not found.
"""

import asyncio
import sys
from pathlib import Path
from typing import Optional

# Add parent directory to path to import app modules
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy.orm import Session
from app.database import SessionLocal
from app.models.user import User
from app.models.movie import Movie
from app.models.watchlist import Watchlist
from app.services.tmdb_client import TMDBClient
from sqlalchemy import func, or_

# List of movies to add
MOVIES_TO_ADD = [
    "American Girl 2021",
    "The Good Place",
    "The Farewell",
    "Before Sunset",
    "Two Week's Notice",
    "I Origin",
    "Before Sunrise",
    "Minari",
    "Revolutionary Road",
    "Her",
    "Free Guy",
    "Don't Look Up",
    "The Gentlemen",
    "The Godfather",
    "Notting Hill",
    "Jobs",
    "The Politician",
    "Leon: The Professional",
    "Triangle of Sadness",
    "The Wolf of Wallstreet",
    "Inventing Anna",
    "Something Borrowed",
    "Marriage Story",
    "A Bronx Tale",
    "Call me By Your Name",
    "The Queen's Gambit",
    "Lust, Caution",
    "Life is Beautiful",
    "The Help",
    "Whiplash",
    "The Bear",
    "CODA",
    "The Big Short",
    "You've Got Mail",
    "Sleepless in Seattle",
    "Meet Joe Black",
    "The Bucket List",
    "Interstellar",
    "Chocolat",
    "Taxi Driver",
    "Hotel Rwanda",
    "The Devil Wears Prada",
    "The Intern",
    "Serendipity",
    "Love Actually",
    "Dead Poets Society",
    "喜欢你",
    "北京遇上西雅图",
    "非诚勿扰",
    "The Dropout",
    "American Beauty",
    "Brad's Status",
    "Bridesmaids",
    "Black Mirror",
    "Morning Glory",
    "The Devil's Advocate",
    "Butterfly Effect",
    "Truman Show",
    "1917",
    "Cruella",
    "Miss Americana: Taylor Swift",
    "The Basis of Sex",
    "When Harry Met Sally",
    "Everything is a remix",
    "Where'd You Go, Bernadette",
    "Erin Brochovich",
    "Flipped",
    "Parasite",
    "The Pianist",
    "Social Network",
    "Christina, Vicky, Barcelona",
    "Dan in Real Life",
    "Love, Rosie",
    "抓娃娃",
    "逆行人生",
    "四海",
    "送你一朵小红花",
    "10 Things I Hate About You",
    "Fantastic Mr. Fox",
    "Why Him?",
    "The Grand Budapest Hotel",
    "Hotel Transylvania",
    "Kingsman: The Golden Circle",
    "Joy",
    "Nothing Except Everything",
    "Eat, Pray, Love",
    "The Fabelmans",
    "Ready Player One",
    "Avatar 2: Way of the Water",
    "Elvis",
    "James Bond: Casino Royale",
    "He's Just Not That Into You",
    "Rocketman",
    "Promising Young Woman",
    "The Dictator",
    "While You Were Sleeping",
    "The Martian",
    "Blue Jasmine",
    "A Beautiful Mind",
    "The Dreams of Madison County",
    "King Richard",
    "She's the Man",
    "Pride and Prejudice",
    "King's Speech",
    "In the Air",
    "The Gladiator",
    "Kill Bill",
    "Me Before You",
    "The Holiday",
    "Broke back Mountain",
    "The Founder",
    "Eat Drink Man Woman",
    "Princess Mononoke",
    "The Lives of Others",
    "Three-body Problem",
    "Young Woman and the Sea",
    "The Descendents",
    "Prince of Egypt",
    "Perfume",
    "Scent of a Women",
    "Thirteen",
    "Black Swan",
    "The Meyerowitz Stories",
    "Detachment",
    "Poor Things",
    "When In Rome",
    "The Menu",
    "The Invention of Lying",
    "Romona & Beezus",
    "Yes Man",
    "The Hundred Foot Journey",
    "Sophie's Choice",
    "Mona Lisa Smile",
    "The Brutalist",
    "The Nanny Diaries",
    "The Rewrite",
    "The Mirror Has Two Faces",
    "Your Place or Mine",
    "The White Lotus",
    "Charlie's angels",
    "Don't Worry Darling",
    "Eternal Sunshine of the Spotless Mind",
    "The Divergent",
    "American Gangster",
    "Ghost",
    "The Apprentice",
    "银河补习班",
    "The Internship",
    "Along Came Polly",
    "Music and lyrics",
    "50 first dates",
    "What Women Want",
    "Burnt",
]

# Special handling for series/trilogies and title corrections
SPECIAL_CASES = {
    "Before Sunrise trilogy": ["Before Sunrise", "Before Sunset", "Before Midnight"],
    "The Gentlemen (Series)": "The Gentlemen",
    "The Gentlemen (show)": "The Gentlemen",
    "Black Mirror (Season 7)": "Black Mirror",
    "The White Lotus (Season 1)": "The White Lotus",
    "James Bond: Casino Royale": "Casino Royale",
    "Avatar 2: Way of the Water": "Avatar: The Way of Water",
    "四海（Only Fools Rush In)": "四海",
    "Broke back Mountain": "Brokeback Mountain",
    "Scent of a Women": "Scent of a Woman",
    "The Dreams of Madison County": "The Bridges of Madison County",
    "In the Air": "Up in the Air",
    "The Descendents": "The Descendants",
    "The Divergent": "Divergent",
    "The Apprentice (Donald Trump)": "The Apprentice",
    "Christina, Vicky, Barcelona": "Vicky Cristina Barcelona",
    "Two Week's Notice": "Two Weeks Notice",
    "The Wolf of Wallstreet": "The Wolf of Wall Street",
    "Erin Brochovich": "Erin Brockovich",
    "Romona & Beezus": "Ramona and Beezus",
    "I Origin": "I Origins",
}

tmdb_client = TMDBClient()


def get_or_create_movie(db: Session, tmdb_data: dict) -> Optional[Movie]:
    """Get movie from DB or create if doesn't exist. Returns None for adult/pornographic content."""
    # Filter out adult/pornographic content
    is_adult = tmdb_data.get("adult", False)
    if is_adult:
        return None
    
    # TMDB returns "id" not "tmdb_id"
    tmdb_id = tmdb_data.get("id")
    if not tmdb_id:
        raise ValueError("TMDB data missing 'id' field")
    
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
    return movie


async def search_and_import_movie(db: Session, title: str) -> Optional[Movie]:
    """Search for movie locally, then TMDB, and import if found"""
    # First, try local search
    search_term = f"%{title}%"
    local_movies = (
        db.query(Movie)
        .filter(Movie.title.ilike(search_term))
        .order_by(Movie.title)
        .limit(10)
        .all()
    )
    
    # Try exact match first
    for movie in local_movies:
        if movie.title.lower() == title.lower():
            return movie
    
    # If no exact match, try fuzzy match (first result)
    if local_movies:
        return local_movies[0]
    
    # Not found locally, search TMDB
    try:
        results = await tmdb_client.search_movies(title)
        if results.get("results"):
            # Take the first result
            movie_data = results["results"][0]
            tmdb_id = movie_data.get("id")
            if tmdb_id:
                # Get full details to ensure we have genres
                try:
                    full_details = await tmdb_client.get_movie_details(tmdb_id)
                    movie = get_or_create_movie(db, full_details)
                    if movie:  # Only return if not None (filtered out adult content)
                        return movie
                except Exception as e:
                    # If getting details fails, try with the search result data
                    print(f"  Warning: Could not get full details, using search result: {e}")
                    movie = get_or_create_movie(db, movie_data)
                    if movie:  # Only return if not None (filtered out adult content)
                        return movie
    except Exception as e:
        print(f"  Error searching TMDB for '{title}': {e}")
    
    return None


async def add_movies_to_watchlist(username: str):
    """Add all movies to user's watchlist"""
    db: Session = SessionLocal()
    try:
        # Get user
        user = db.query(User).filter(User.username == username).first()
        if not user:
            print(f"Error: User '{username}' not found")
            return
        
        print(f"Adding movies to watchlist for user: {username}")
        print(f"Total movies to process: {len(MOVIES_TO_ADD)}\n")
        
        added_count = 0
        not_found_count = 0
        already_in_watchlist = 0
        errors = []
        
        for movie_title in MOVIES_TO_ADD:
            # Handle special cases
            if movie_title in SPECIAL_CASES:
                if isinstance(SPECIAL_CASES[movie_title], list):
                    # Handle trilogies
                    titles_to_process = SPECIAL_CASES[movie_title]
                else:
                    titles_to_process = [SPECIAL_CASES[movie_title]]
            else:
                titles_to_process = [movie_title]
            
            for title in titles_to_process:
                print(f"Processing: {title}...", end=" ")
                
                # Search and import movie
                movie = await search_and_import_movie(db, title)
                
                if not movie:
                    print(f"NOT FOUND")
                    not_found_count += 1
                    errors.append(f"  - {title}: Not found in TMDB")
                    continue
                
                # Check if already in watchlist
                existing = (
                    db.query(Watchlist)
                    .filter(
                        Watchlist.user_id == user.id,
                        Watchlist.movie_id == movie.id
                    )
                    .first()
                )
                
                if existing:
                    print(f"ALREADY IN WATCHLIST ({movie.title})")
                    already_in_watchlist += 1
                else:
                    # Add to watchlist
                    watchlist_item = Watchlist(
                        user_id=user.id,
                        movie_id=movie.id
                    )
                    db.add(watchlist_item)
                    db.commit()
                    print(f"ADDED ({movie.title})")
                    added_count += 1
                
                # Rate limiting for TMDB
                await asyncio.sleep(0.25)
        
        print(f"\n{'='*60}")
        print(f"Summary:")
        print(f"  Added: {added_count}")
        print(f"  Already in watchlist: {already_in_watchlist}")
        print(f"  Not found: {not_found_count}")
        if errors:
            print(f"\nMovies not found:")
            for error in errors[:20]:  # Show first 20
                print(error)
            if len(errors) > 20:
                print(f"  ... and {len(errors) - 20} more")
        
    except Exception as e:
        db.rollback()
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        db.close()


if __name__ == "__main__":
    username = "sunnyliu"
    asyncio.run(add_movies_to_watchlist(username))

