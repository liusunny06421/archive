from pydantic import BaseModel
from datetime import datetime
from typing import Optional
from app.schemas.user import UserResponse


class FriendshipRequest(BaseModel):
    friend_id: int


class FriendshipResponse(BaseModel):
    id: int
    user_id: int
    friend_id: int
    status: str
    created_at: datetime
    friend: Optional[UserResponse] = None
    user: Optional[UserResponse] = None

    class Config:
        from_attributes = True

