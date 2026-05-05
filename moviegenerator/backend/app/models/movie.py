from sqlalchemy import Column, Integer, String, Date, Text, JSON, Boolean
from sqlalchemy.orm import relationship
from app.database import Base


class Movie(Base):
    __tablename__ = "movies"

    id = Column(Integer, primary_key=True, index=True)
    tmdb_id = Column(Integer, unique=True, index=True, nullable=False)
    title = Column(String, nullable=False, index=True)
    overview = Column(Text)
    release_date = Column(Date)
    poster_path = Column(String)
    genres = Column(JSON)  # Use JSON instead of ARRAY for SQLite compatibility
    is_adult = Column(Boolean, default=False, nullable=False, index=True)  # Flag for adult/pornographic content

    # Relationships
    ratings = relationship("Rating", back_populates="movie", cascade="all, delete-orphan")
    watchlist_items = relationship("Watchlist", back_populates="movie", cascade="all, delete-orphan")
    excluded_recommendations = relationship("ExcludedRecommendation", back_populates="movie", cascade="all, delete-orphan")

