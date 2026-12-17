import os
import uuid
from typing import Dict, List, Optional, Set
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import desc, func
from sqlalchemy.orm import Session, joinedload
from ..auth import get_current_user, get_optional_user
from ..database import get_db
from ..models import Comment, Like, Post, User
from ..schemas import (
    CommentCreate,
    CommentResponse,
    LikeToggleResponse,
    PostDetailResponse,
    PostResponse,
    UserSummary,
)

router = APIRouter(prefix="/posts", tags=["Posts, Likes & Comments"])

UPLOAD_DIR = "uploads"
MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB

ALLOWED_MEDIA_MAP = {
    # Images
    "image/jpeg": ("image", ".jpg"),
    "image/png": ("image", ".png"),
    "image/webp": ("image", ".webp"),
    # GIFs
    "image/gif": ("gif", ".gif"),
    # Documents
    "application/pdf": ("document", ".pdf"),
    "application/msword": ("document", ".doc"),
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ("document", ".docx"),
    "text/plain": ("document", ".txt"),
}

BLOCKED_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".flv", ".wmv"}


def _detect_media_type(upload_file: UploadFile, content: bytes) -> tuple[str, str]:
    filename = upload_file.filename or ""
    ext = os.path.splitext(filename)[1].lower()

    if ext in BLOCKED_EXTENSIONS or (upload_file.content_type or "").startswith("video/"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Videos are not allowed. Upload an image, GIF, or document instead."
        )

    content_type = (upload_file.content_type or "").lower()
    if content_type in ALLOWED_MEDIA_MAP:
        media_type, default_ext = ALLOWED_MEDIA_MAP[content_type]
        safe_ext = ext if ext else default_ext
        return media_type, safe_ext

    # Fallback check by extension if browser sends generic content-type
    ext_to_media = {
        ".jpg": "image",
        ".jpeg": "image",
        ".png": "image",
        ".webp": "image",
        ".gif": "gif",
        ".pdf": "document",
        ".doc": "document",
        ".docx": "document",
        ".txt": "document",
    }
    if ext in ext_to_media:
        return ext_to_media[ext], ext

    # Basic magic-byte check for GIF header
    if content.startswith((b"GIF87a", b"GIF89a")):
        return "gif", ".gif"

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Unsupported file type. Allowed: JPG, PNG, WEBP, GIF, PDF, DOC, DOCX, TXT."
    )


def _serialize_post(post: Post, current_user: Optional[User], db: Session) -> PostResponse:
    likes_count = db.query(Like).filter(Like.post_id == post.id).count()
    comments_count = db.query(Comment).filter(Comment.post_id == post.id).count()
    liked_by_me = False
    if current_user:
        liked_by_me = (
            db.query(Like)
            .filter(Like.post_id == post.id, Like.user_id == current_user.id)
            .first()
            is not None
        )

    return PostResponse(
        id=post.id,
        caption=post.caption,
        media_url=post.media_url,
        media_type=post.media_type,
        original_filename=post.original_filename,
        created_at=post.created_at,
        author=UserSummary.model_validate(post.author),
        likes_count=likes_count,
        comments_count=comments_count,
        liked_by_me=liked_by_me,
    )


def _serialize_posts_batch(
    posts: List[Post],
    current_user: Optional[User],
    db: Session,
) -> List[PostResponse]:
    if not posts:
        return []

    post_ids = [post.id for post in posts]

    like_rows = (
        db.query(Like.post_id, func.count(Like.user_id))
        .filter(Like.post_id.in_(post_ids))
        .group_by(Like.post_id)
        .all()
    )
    likes_map: Dict[int, int] = {post_id: int(count) for post_id, count in like_rows}

    comment_rows = (
        db.query(Comment.post_id, func.count(Comment.id))
        .filter(Comment.post_id.in_(post_ids))
        .group_by(Comment.post_id)
        .all()
    )
    comments_map: Dict[int, int] = {post_id: int(count) for post_id, count in comment_rows}

    liked_post_ids: Set[int] = set()
    if current_user:
        liked_rows = (
            db.query(Like.post_id)
            .filter(Like.post_id.in_(post_ids), Like.user_id == current_user.id)
            .all()
        )
        liked_post_ids = {row[0] for row in liked_rows}

    return [
        PostResponse(
            id=post.id,
            caption=post.caption,
            media_url=post.media_url,
            media_type=post.media_type,
            original_filename=post.original_filename,
            created_at=post.created_at,
            author=UserSummary.model_validate(post.author),
            likes_count=likes_map.get(post.id, 0),
            comments_count=comments_map.get(post.id, 0),
            liked_by_me=post.id in liked_post_ids,
        )
        for post in posts
    ]


@router.get("", response_model=List[PostResponse])
def list_posts(
    media_type: Optional[str] = Query(default=None, pattern="^(text|image|gif|document)$"),
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    """Public feed: anyone can view posts without logging in."""
    query = db.query(Post).options(joinedload(Post.author))
    if media_type:
        query = query.filter(Post.media_type == media_type)

    posts = query.order_by(func.rand()).offset(offset).limit(limit).all()
    return _serialize_posts_batch(posts, current_user, db)


@router.post("", response_model=PostResponse, status_code=status.HTTP_201_CREATED)
async def create_post(
    file: Optional[UploadFile] = File(default=None),
    caption: Optional[str] = Form(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Requires login: post text only, file only (image/GIF/doc), or both."""
    clean_caption = caption.strip() if caption and caption.strip() else None
    has_file = file is not None and bool(file.filename)

    if not clean_caption and not has_file:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please write some text or attach an image, GIF, or document."
        )

    media_type = "text"
    media_url = None
    original_filename = None

    if has_file:
        content = await file.read()
        if len(content) == 0:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")
        if len(content) > MAX_FILE_SIZE_BYTES:
            raise HTTPException(status_code=400, detail="File size exceeds the 10 MB limit.")

        media_type, safe_ext = _detect_media_type(file, content)

        os.makedirs(UPLOAD_DIR, exist_ok=True)
        stored_filename = f"{uuid.uuid4().hex}{safe_ext}"
        disk_path = os.path.join(UPLOAD_DIR, stored_filename)

        with open(disk_path, "wb") as f:
            f.write(content)

        media_url = f"/uploads/{stored_filename}"
        original_filename = file.filename

    new_post = Post(
        user_id=current_user.id,
        caption=clean_caption,
        media_url=media_url,
        media_type=media_type,
        original_filename=original_filename,
    )
    db.add(new_post)
    db.commit()
    db.refresh(new_post)

    post_with_author = (
        db.query(Post).options(joinedload(Post.author)).filter(Post.id == new_post.id).first()
    )
    return _serialize_post(post_with_author, current_user, db)


@router.get("/{post_id}", response_model=PostDetailResponse)
def get_post_detail(
    post_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_user),
):
    """Public detail view: anyone can read a post and its comments."""
    post = db.query(Post).options(joinedload(Post.author)).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found.")

    base = _serialize_post(post, current_user, db)
    comments = (
        db.query(Comment)
        .options(joinedload(Comment.author))
        .filter(Comment.post_id == post_id)
        .order_by(Comment.created_at.asc())
        .all()
    )

    return PostDetailResponse(
        **base.model_dump(),
        comments=[CommentResponse.model_validate(c) for c in comments],
    )


@router.delete("/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_post(
    post_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found.")
    if post.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="You can only delete your own posts.")

    # Remove file from disk if present
    if post.media_url and post.media_url.startswith("/uploads/"):
        filename = os.path.basename(post.media_url)
        file_path = os.path.join(UPLOAD_DIR, filename)
        if os.path.exists(file_path):
            os.remove(file_path)

    db.delete(post)
    db.commit()
    return None


@router.post("/{post_id}/like", response_model=LikeToggleResponse)
def toggle_like(
    post_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Requires login: toggle like on a post."""
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found.")

    existing_like = (
        db.query(Like)
        .filter(Like.post_id == post_id, Like.user_id == current_user.id)
        .first()
    )

    if existing_like:
        db.delete(existing_like)
        liked = False
    else:
        db.add(Like(user_id=current_user.id, post_id=post_id))
        liked = True

    db.commit()
    likes_count = db.query(Like).filter(Like.post_id == post_id).count()
    return LikeToggleResponse(post_id=post_id, liked=liked, likes_count=likes_count)


@router.post("/{post_id}/comments", response_model=CommentResponse, status_code=status.HTTP_201_CREATED)
def add_comment(
    post_id: int,
    payload: CommentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Requires login: add a comment to a post."""
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found.")

    comment = Comment(
        user_id=current_user.id,
        post_id=post_id,
        content=payload.content.strip(),
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)

    comment_with_author = (
        db.query(Comment)
        .options(joinedload(Comment.author))
        .filter(Comment.id == comment.id)
        .first()
    )
    return CommentResponse.model_validate(comment_with_author)