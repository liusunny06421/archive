from sqlalchemy import Column, Integer, ForeignKey, DateTime, UniqueConstraint, Index
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base


class PairwiseComparison(Base):
    __tablename__ = "pairwise_comparisons"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    movie_a_id = Column(Integer, ForeignKey("movies.id"), nullable=False)
    movie_b_id = Column(Integer, ForeignKey("movies.id"), nullable=False)
    chosen_movie_id = Column(Integer, ForeignKey("movies.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    user = relationship("User", foreign_keys=[user_id])
    movie_a = relationship("Movie", foreign_keys=[movie_a_id])
    movie_b = relationship("Movie", foreign_keys=[movie_b_id])
    chosen_movie = relationship("Movie", foreign_keys=[chosen_movie_id])

    # Indexes for efficient queries
    __table_args__ = (
        Index('idx_user_movies', 'user_id', 'movie_a_id', 'movie_b_id'),
        Index('idx_user_created', 'user_id', 'created_at'),
    )

