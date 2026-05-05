from pydantic import BaseModel
from datetime import date
from typing import Optional, List


class MovieBase(BaseModel):
    tmdb_id: int
    title: str
    overview: Optional[str] = None
    release_date: Optional[date] = None
    poster_path: Optional[str] = None
    genres: Optional[List[str]] = None


class MovieCreate(MovieBase):
    pass


class MovieResponse(MovieBase):
    id: int

    class Config:
        from_attributes = True


class Movie(MovieBase):
    id: int

    class Config:
        from_attributes = True

