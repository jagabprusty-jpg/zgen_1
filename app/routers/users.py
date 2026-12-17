from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from ..auth import get_current_user, get_optional_user
from ..database import get_db
from ..models import Follow, Post, User
from ..schemas import (
    BioUpdateRequest,
    FollowListResponse,
    FollowToggleResponse,
    FollowUserItem,
    ProfileResponse,
    UserResponse,
    UserSearchItem,
)
from .posts import _serialize_post

router = APIRouter(prefix="/users", tags=["Users & Follows"])


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _get_following_set(
    db: Session, current_user: User | None, target_ids: List[int]
) -> set[int]:
    if not current_user or not target_ids:
        return set()
    rows = (
        db.query(Follow.following_id)
        .filter(
            Follow.follower_id == current_user.id,
            Follow.following_id.in_(target_ids),
        )
        .all()
    )
    return {int(r[0]) for r in rows}


def _build_follow_list_response(
    username: str,
    kind: str,
    limit: int,
    offset: int,
    q: Optional[str],
    db: Session,
    current_user: User | None,
) -> FollowListResponse:
    target = db.query(User).filter(User.username == username.strip().lower()).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")

    if kind == "followers":
        query = (
            db.query(User)
            .join(Follow, Follow.follower_id == User.id)
            .filter(Follow.following_id == target.id)
        )
    else:
        query = (
            db.query(User)
            .join(Follow, Follow.following_id == User.id)
            .filter(Follow.follower_id == target.id)
        )

    if q:
        clean_q = q.strip().lstrip("@").lower()
        if clean_q:
            escaped = _escape_like(clean_q)
            query = query.filter(User.username.like(f"%{escaped}%", escape="\\"))

    total = query.count()
    users = (
        query.order_by(desc(Follow.created_at), desc(User.id))
        .offset(offset)
        .limit(limit)
        .all()
    )

    following_set = _get_following_set(db, current_user, [u.id for u in users])
    items = [
        FollowUserItem(
            id=u.id,
            username=u.username,
            bio=u.bio,
            avatar_url=u.avatar_url,
            is_following=(u.id in following_set),
        )
        for u in users
    ]

    return FollowListResponse(
        total=total,
        limit=limit,
        offset=offset,
        has_more=(offset + len(items) < total),
        users=items,
    )


@router.patch("/me/bio", response_model=UserResponse)
def update_my_bio(
    payload: BioUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Requires login: update the authenticated user's own bio."""
    clean_bio = payload.bio.strip() if payload.bio and payload.bio.strip() else None
    current_user.bio = clean_bio
    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    return current_user


@router.get("/search", response_model=List[UserSearchItem])
def search_users(
    q: str = Query(..., min_length=1, max_length=50),
    limit: int = Query(default=10, ge=1, le=25),
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_optional_user),
):
    """Search users by username prefix (fast B-tree scan) with substring fallback."""
    clean_q = q.strip().lstrip("@").lower()
    if not clean_q:
        return []

    escaped = _escape_like(clean_q)

    # Prefix search first (uses ix_users_username B-tree index)
    matches = (
        db.query(User)
        .filter(User.username.like(f"{escaped}%", escape="\\"))
        .order_by(User.username.asc())
        .limit(limit)
        .all()
    )

    if len(matches) < limit and len(clean_q) >= 2:
        matched_ids = {u.id for u in matches}
        remaining = limit - len(matches)
        extra_query = db.query(User).filter(
            User.username.like(f"%{escaped}%", escape="\\")
        )
        if matched_ids:
            extra_query = extra_query.filter(~User.id.in_(matched_ids))
        extra = extra_query.order_by(User.username.asc()).limit(remaining).all()
        matches.extend(extra)

    if not matches:
        return []

    user_ids = [u.id for u in matches]
    follower_counts = dict(
        db.query(Follow.following_id, func.count(Follow.follower_id))
        .filter(Follow.following_id.in_(user_ids))
        .group_by(Follow.following_id)
        .all()
    )
    following_set = _get_following_set(db, current_user, user_ids)

    return [
        UserSearchItem(
            id=u.id,
            username=u.username,
            bio=u.bio,
            avatar_url=u.avatar_url,
            followers_count=int(follower_counts.get(u.id, 0)),
            is_following=(u.id in following_set),
        )
        for u in matches
    ]


@router.get("/{username}/followers", response_model=FollowListResponse)
def get_user_followers(
    username: str,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    q: Optional[str] = Query(default=None, max_length=50),
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_optional_user),
):
    """Public paginated list of a user's followers."""
    return _build_follow_list_response(
        username=username,
        kind="followers",
        limit=limit,
        offset=offset,
        q=q,
        db=db,
        current_user=current_user,
    )


@router.get("/{username}/following", response_model=FollowListResponse)
def get_user_following(
    username: str,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    q: Optional[str] = Query(default=None, max_length=50),
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_optional_user),
):
    """Public paginated list of accounts a user is following."""
    return _build_follow_list_response(
        username=username,
        kind="following",
        limit=limit,
        offset=offset,
        q=q,
        db=db,
        current_user=current_user,
    )


@router.get("/{username}", response_model=ProfileResponse)
def get_user_profile(
    username: str,
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_optional_user),
):
    """Public profile view: shows user info, follower/following counts, and posts."""
    user = db.query(User).filter(User.username == username.strip().lower()).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    followers_count = db.query(Follow).filter(Follow.following_id == user.id).count()
    following_count = db.query(Follow).filter(Follow.follower_id == user.id).count()

    is_following = False
    if current_user:
        is_following = (
            db.query(Follow)
            .filter(Follow.follower_id == current_user.id, Follow.following_id == user.id)
            .first()
            is not None
        )

    posts = (
        db.query(Post)
        .filter(Post.user_id == user.id)
        .order_by(desc(Post.created_at), desc(Post.id))
        .all()
    )

    return ProfileResponse(
        id=user.id,
        username=user.username,
        bio=user.bio,
        avatar_url=user.avatar_url,
        created_at=user.created_at,
        followers_count=followers_count,
        following_count=following_count,
        posts_count=len(posts),
        is_following=is_following,
        posts=[_serialize_post(p, current_user, db) for p in posts],
    )


@router.post("/{user_id}/follow", response_model=FollowToggleResponse)
def toggle_follow(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Requires login: follow or unfollow another user."""
    if current_user.id == user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot follow yourself."
        )

    target_user = db.query(User).filter(User.id == user_id).first()
    if not target_user:
        raise HTTPException(status_code=404, detail="Target user not found.")

    existing_follow = (
        db.query(Follow)
        .filter(Follow.follower_id == current_user.id, Follow.following_id == user_id)
        .first()
    )

    if existing_follow:
        db.delete(existing_follow)
        following = False
    else:
        db.add(Follow(follower_id=current_user.id, following_id=user_id))
        following = True

    db.commit()
    followers_count = db.query(Follow).filter(Follow.following_id == user_id).count()
    return FollowToggleResponse(user_id=user_id, following=following, followers_count=followers_count)
