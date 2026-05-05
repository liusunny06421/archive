import httpx
from typing import List, Optional, Dict, Any
from datetime import datetime
from app.config import settings


class TMDBClient:
    BASE_URL = "https://api.themoviedb.org/3"
    
    def __init__(self):
        self.api_key = settings.tmdb_api_key
        self.headers = {
            "accept": "application/json"
        }
        # TMDB API key should be passed as query parameter, not Bearer token
        # unless it's a read access token (which starts with eyJ...)
    
    async def search_movies(self, query: str, page: int = 1) -> Dict[str, Any]:
        """Search for movies by title"""
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.BASE_URL}/search/movie",
                headers=self.headers,
                params={"query": query, "page": page, "api_key": self.api_key, "include_adult": "false"}
            )
            response.raise_for_status()
            return response.json()
    
    async def get_movie_details(self, tmdb_id: int) -> Dict[str, Any]:
        """Get detailed information about a movie"""
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.BASE_URL}/movie/{tmdb_id}",
                headers=self.headers,
                params={"api_key": self.api_key, "include_adult": "false"}
            )
            response.raise_for_status()
            return response.json()
    
    async def get_popular_movies(self, page: int = 1) -> Dict[str, Any]:
        """Get popular movies"""
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.BASE_URL}/movie/popular",
                headers=self.headers,
                params={"page": page, "api_key": self.api_key, "include_adult": "false"}
            )
            response.raise_for_status()
            return response.json()
    
    async def get_trending_movies(self, page: int = 1) -> Dict[str, Any]:
        """Get trending movies"""
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.BASE_URL}/trending/movie/week",
                headers=self.headers,
                params={"page": page, "api_key": self.api_key, "include_adult": "false"}
            )
            response.raise_for_status()
            return response.json()
    
    async def get_similar_movies(self, tmdb_id: int, page: int = 1) -> Dict[str, Any]:
        """Get similar movies"""
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.BASE_URL}/movie/{tmdb_id}/similar",
                headers=self.headers,
                params={"page": page, "api_key": self.api_key, "include_adult": "false"}
            )
            response.raise_for_status()
            return response.json()
    
    async def get_discover_movies(
        self, 
        page: int = 1,
        genres: Optional[str] = None,
        country: Optional[str] = None,
        language: Optional[str] = None,
        year: Optional[int] = None,
        year_start: Optional[int] = None,
        year_end: Optional[int] = None
    ) -> Dict[str, Any]:
        """Discover movies with filters"""
        params = {
            "api_key": self.api_key,
            "page": page,
            "sort_by": "popularity.desc",
            "include_adult": "false"
        }
        
        if genres:
            params["with_genres"] = genres
        if country:
            params["region"] = country
        if language:
            params["with_original_language"] = language
        # Prefer date range if provided, else exact year
        if year_start:
            params["primary_release_date.gte"] = f"{year_start}-01-01"
        if year_end:
            params["primary_release_date.lte"] = f"{year_end}-12-31"
        if year and not year_start and not year_end:
            params["primary_release_year"] = year
        
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.BASE_URL}/discover/movie",
                headers=self.headers,
                params=params
            )
            response.raise_for_status()
            return response.json()
    
    async def get_genre_list(self) -> Dict[str, Any]:
        """Get list of official TMDB movie genres"""
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self.BASE_URL}/genre/movie/list",
                headers=self.headers,
                params={"api_key": self.api_key}
            )
            response.raise_for_status()
            return response.json()
    
    def format_movie_data(self, tmdb_data: Dict[str, Any]) -> Dict[str, Any]:
        """Format TMDB movie data to our schema"""
        # Handle genres - can be list of objects with 'name' or list of genre IDs
        genres = []
        genre_list = tmdb_data.get("genres", [])
        if genre_list:
            # Check if it's a list of genre objects (from movie details) or genre IDs (from popular/trending)
            if isinstance(genre_list[0], dict) and "name" in genre_list[0]:
                genres = [genre.get("name", "") for genre in genre_list]
            # If it's genre IDs, we'd need to map them, but for now we'll leave empty
            # The popular/trending endpoints don't include genre names, only IDs
        
        # Convert release_date string to date object if present
        release_date = None
        release_date_str = tmdb_data.get("release_date")
        if release_date_str:
            try:
                release_date = datetime.strptime(release_date_str, "%Y-%m-%d").date()
            except (ValueError, TypeError):
                # If date format is invalid, leave as None
                release_date = None
        
        return {
            "tmdb_id": tmdb_data.get("id"),
            "title": tmdb_data.get("title"),
            "overview": tmdb_data.get("overview"),
            "release_date": release_date,
            "poster_path": tmdb_data.get("poster_path"),
            "genres": genres if genres else None  # Store as None if empty
        }

