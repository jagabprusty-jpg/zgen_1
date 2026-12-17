from datetime import datetime
from typing import List, Literal, Optional
from pydantic import BaseModel, EmailStr, Field


class UserRegister(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)
    bio: Optional[str] = Field(default=None, max_length=255)


class UserLogin(BaseModel):
    identifier: str
    password: str


class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    bio: Optional[str] = None
    avatar_url: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class UserSummary(BaseModel):
    id: int
    username: str
    bio: Optional[str] = None
    avatar_url: Optional[str] = None

    class Config:
        from_attributes = True


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class CommentCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=1000)


class CommentResponse(BaseModel):
    id: int
    post_id: int
    content: str
    created_at: datetime
    author: UserSummary

    class Config:
        from_attributes = True


class PostResponse(BaseModel):
    id: int
    caption: Optional[str] = None
    media_url: Optional[str] = None
    media_type: Literal["text", "image", "gif", "document"]
    original_filename: Optional[str] = None
    created_at: datetime
    author: UserSummary
    likes_count: int = 0
    comments_count: int = 0
    liked_by_me: bool = False

    class Config:
        from_attributes = True

class PostDetailResponse(PostResponse):
    comments: List[CommentResponse] = []


class LikeToggleResponse(BaseModel):
    post_id: int
    liked: bool
    likes_count: int


class FollowToggleResponse(BaseModel):
    user_id: int
    following: bool
    followers_count: int


class ProfileResponse(BaseModel):
    id: int
    username: str
    bio: Optional[str] = None
    avatar_url: Optional[str] = None
    created_at: datetime
    followers_count: int
    following_count: int
    posts_count: int
    is_following: bool = False
    posts: List[PostResponse] = []


class FollowUserItem(BaseModel):
    id: int
    username: str
    bio: Optional[str] = None
    avatar_url: Optional[str] = None
    is_following: bool = False

    class Config:
        from_attributes = True


class FollowListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    has_more: bool
    users: List[FollowUserItem] = []


class UserSearchItem(BaseModel):
    id: int
    username: str
    bio: Optional[str] = None
    avatar_url: Optional[str] = None
    followers_count: int = 0
    is_following: bool = False

    class Config:
        from_attributes = True


class BioUpdateRequest(BaseModel):
    bio: Optional[str] = Field(default=None, max_length=255)