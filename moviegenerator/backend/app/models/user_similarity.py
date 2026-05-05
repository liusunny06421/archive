from sqlalchemy import Column, Integer, ForeignKey, Float, DateTime, UniqueConstraint
from sqlalchemy.sql import func
from app.database import Base


class UserSimilarity(Base):
    __tablename__ = "user_similarities"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    similar_user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    similarity_score = Column(Float, nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Unique constraint: one similarity record per user pair
    __table_args__ = (
        UniqueConstraint('user_id', 'similar_user_id', name='unique_user_similarity'),
    )

