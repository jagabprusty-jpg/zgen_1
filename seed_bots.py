from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
import random
import re
import sys
import time
import unicodedata

from faker import Faker
from sqlalchemy import func, insert, update
from sqlalchemy.dialects.mysql import insert as mysql_insert

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.auth import hash_password
from app.bot_engine import (
    NATURAL_CAPTIONS,
    NATURAL_COMMENTS,
    NATURAL_TEXT_POSTS,
    copy_photo_to_uploads,
    get_creator_ids,
    list_bot_photos,
    pick_random_bot_ids,
)
from app.database import SessionLocal
from app.migrations import ensure_schema
from app.models import Comment, Follow, Like, Post, User

TARGET_BOT_COUNT = 20_000
TARGET_CREATOR_COUNT = 65
BATCH_SIZE = 5_000
BOT_PASSWORD_PLAIN = "BotUser@2026"
WARMUP_COMMENTS_PER_CHUNK = 1  # 4 chunks * 25 = ~100 comments for 20,000 bots
WARMUP_LIKES_THRESHOLD = 20_00000
WARMUP_FOLLOWS_THRESHOLD = 90_000

EMAIL_DOMAINS = [
    "gmail.com",
    "outlook.com",
    "yahoo.com",
    "icloud.com",
    "proton.me",
]

BIO_TEMPLATES = [
    "Sharing everyday moments & ideas.",
    "Coffee, code, and weekend photography.",
    "Design enthusiast | Minimalism & architecture.",
    "Exploring cities, food, and creative projects.",
    "Lifelong learner. Always curious.",
    "Tech, travel, and quiet mornings.",
    "Collecting inspiration one frame at a time.",
    "Builder, reader, occasional shutterbug.",
    "Music, books, and late-night thoughts.",
    "Documenting life in small snapshots.",
    None,
    None,
]


def _ascii_slug(text_val: str) -> str:
    normalized = unicodedata.normalize("NFKD", text_val)
    ascii_only = normalized.encode("ascii", "ignore").decode("ascii").lower()
    cleaned = re.sub(r"[^a-z0-9]", "", ascii_only)
    return cleaned or "user"


def _make_username_candidates(
    first_slug: str, last_slug: str, rng: random.Random
) -> list[str]:
    sep = rng.choice([".", "_", ""])
    num = rng.choice(
        [
            "",
            str(rng.randint(1, 99)),
            f"{rng.randint(0, 99):02d}",
            str(rng.randint(100, 999)),
        ]
    )
    suffix = rng.choice(["", "_", ""])

    base1 = f"{first_slug}{sep}{last_slug}{num}{suffix}".strip(".")
    base2 = f"{first_slug}_{last_slug}{rng.randint(10, 9999)}"
    base3 = f"{first_slug}.{last_slug}_{rng.randint(100, 99999)}"
    return [b[:48] for b in (base1, base2, base3) if len(b) >= 3]


def _pick_unique_username_and_email(
    first_slug: str,
    last_slug: str,
    existing_usernames: set[str],
    existing_emails: set[str],
    rng: random.Random,
) -> tuple[str, str]:
    username = ""
    for candidate in _make_username_candidates(first_slug, last_slug, rng):
        if candidate not in existing_usernames:
            username = candidate
            break

    while not username or username in existing_usernames:
        username = f"{first_slug[:18]}_{last_slug[:18]}{rng.randint(1000, 9999999)}"[:48]

    existing_usernames.add(username)

    domain = rng.choice(EMAIL_DOMAINS)
    email_local = re.sub(r"[^a-z0-9._]", "", username).strip("._") or "member"
    email = f"{email_local}@{domain}"[:118]
    while email in existing_emails:
        email = f"{email_local[:40]}{rng.randint(100, 999999)}@{domain}"[:118]

    existing_emails.add(email)
    return username, email


def _ensure_target_bots(db, rng: random.Random) -> list[int]:
    """Ensure at least TARGET_BOT_COUNT bot accounts exist and 65 have can_post=True."""
    existing_bot_count = (
        db.query(func.count(User.id)).filter(User.is_bot.is_(True)).scalar() or 0
    )
    remaining = max(0, TARGET_BOT_COUNT - existing_bot_count)
    print(
        f"Existing bots: {existing_bot_count:,} | Target: {TARGET_BOT_COUNT:,} | To insert: {remaining:,}"
    )

    if remaining > 0:
        print("Loading existing usernames/emails for collision-free generation...")
        existing_rows = db.query(User.username, User.email).all()
        existing_usernames = {r[0].lower() for r in existing_rows}
        existing_emails = {r[1].lower() for r in existing_rows}
        del existing_rows

        print("Precomputing shared bcrypt password hash once...")
        shared_password_hash = hash_password(BOT_PASSWORD_PLAIN)

        fake = Faker(["en_IN", "en_US", "en_GB"])
        locales = ["en_IN", "en_US", "en_GB"]
        locale_weights = [0.45, 0.35, 0.20]

        inserted_total = 0
        while inserted_total < remaining:
            chunk_size = min(BATCH_SIZE, remaining - inserted_total)
            batch = []

            for _ in range(chunk_size):
                loc = rng.choices(locales, weights=locale_weights, k=1)[0]
                loc_fake = fake[loc]
                first_slug = _ascii_slug(loc_fake.first_name())
                last_slug = _ascii_slug(loc_fake.last_name())

                username, email = _pick_unique_username_and_email(
                    first_slug,
                    last_slug,
                    existing_usernames,
                    existing_emails,
                    rng,
                )

                batch.append(
                    {
                        "username": username,
                        "email": email,
                        "password_hash": shared_password_hash,
                        "bio": rng.choice(BIO_TEMPLATES),
                        "avatar_url": None,
                        "is_bot": True,
                        "can_post": False,
                    }
                )

            db.execute(insert(User), batch)
            db.commit()
            inserted_total += chunk_size
            print(
                f"  Inserted batch: {existing_bot_count + inserted_total:,} / {TARGET_BOT_COUNT:,} bots"
            )

        existing_usernames.clear()
        existing_emails.clear()

    creator_ids = get_creator_ids(db)
    current_creators = len(creator_ids)
    if current_creators < TARGET_CREATOR_COUNT:
        needed = TARGET_CREATOR_COUNT - current_creators
        candidate_ids = pick_random_bot_ids(
            db, count=needed, exclude_ids=set(creator_ids)
        )
        if candidate_ids:
            db.execute(
                update(User)
                .where(User.id.in_(candidate_ids))
                .values(can_post=True)
            )
            db.commit()
            creator_ids.extend(candidate_ids)
    elif current_creators > TARGET_CREATOR_COUNT:
        excess = rng.sample(creator_ids, current_creators - TARGET_CREATOR_COUNT)
        db.execute(update(User).where(User.id.in_(excess)).values(can_post=False))
        db.commit()
        excess_set = set(excess)
        creator_ids = [cid for cid in creator_ids if cid not in excess_set]

    print(f"Verified posting creators (can_post=True): {len(creator_ids)}")
    return creator_ids


def _upload_full_photo_pool(
    db, creator_ids: list[int], rng: random.Random
) -> int:
    """Publish every photo in backend/bot_photos/ not yet posted by bots."""
    all_photos = list_bot_photos()
    if not creator_ids:
        return 0

    if not all_photos:
        existing_bot_posts = (
            db.query(func.count(Post.id))
            .join(User, Post.user_id == User.id)
            .filter(User.is_bot.is_(True))
            .scalar()
            or 0
        )
        if existing_bot_posts == 0:
            now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
            fallback_rows = [
                {
                    "user_id": rng.choice(creator_ids),
                    "caption": rng.choice(NATURAL_TEXT_POSTS),
                    "media_url": None,
                    "media_type": "text",
                    "original_filename": None,
                    "created_at": now_naive - timedelta(minutes=rng.randint(10, 14400)),
                }
                for _ in range(25)
            ]
            db.execute(insert(Post), fallback_rows)
            db.commit()
            return len(fallback_rows)
        return 0

    existing_filenames = {
        row[0]
        for row in db.query(Post.original_filename)
        .join(User, Post.user_id == User.id)
        .filter(User.is_bot.is_(True), Post.original_filename.isnot(None))
        .all()
    }

    missing_photos = [p for p in all_photos if p.name not in existing_filenames]
    if not missing_photos:
        print(f"All {len(all_photos)} photos from bot_photos/ are already published.")
        return 0

    rng.shuffle(missing_photos)
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)

    # Ensure newest ~25 posts fall within last 24h; spread remaining across days 1-10
    existing_recent_24h = (
        db.query(func.count(Post.id))
        .join(User, Post.user_id == User.id)
        .filter(
            User.is_bot.is_(True),
            Post.created_at >= now_naive - timedelta(hours=24),
        )
        .scalar()
        or 0
    )
    recent_slots_needed = max(0, 25 - existing_recent_24h)

    post_rows = []
    total_missing = len(missing_photos)
    for idx, photo_path in enumerate(missing_photos):
        media_url, media_type = copy_photo_to_uploads(photo_path)
        if idx < recent_slots_needed:
            created_at = now_naive - timedelta(minutes=rng.randint(5, 24 * 60 - 1))
        else:
            # Spread across 1 to 10 days ago
            created_at = now_naive - timedelta(
                minutes=rng.randint(24 * 60, 10 * 24 * 60)
            )

        post_rows.append(
            {
                "user_id": rng.choice(creator_ids),
                "caption": rng.choice(NATURAL_CAPTIONS),
                "media_url": media_url,
                "media_type": media_type,
                "original_filename": photo_path.name,
                "created_at": created_at,
            }
        )

    for start in range(0, total_missing, BATCH_SIZE):
        db.execute(insert(Post), post_rows[start : start + BATCH_SIZE])
    db.commit()
    print(f"Published {total_missing} remaining photos from backend/bot_photos/.")
    return total_missing


def _run_warmup_wave(
    db, creator_ids: list[int], rng: random.Random, force: bool = False
) -> None:
    """Have seeded bots participate in lightweight likes, follows, and comments."""
    total_likes = db.query(func.count(Like.post_id)).scalar() or 0
    total_follows = db.query(func.count(Follow.follower_id)).scalar() or 0

    if (
        not force
        and total_likes >= WARMUP_LIKES_THRESHOLD
        and total_follows >= WARMUP_FOLLOWS_THRESHOLD
    ):
        print(
            f"Warm-up wave already completed (likes={total_likes:,}, follows={total_follows:,}). Pass --refresh-warmup to re-run."
        )
        return

    bot_posts = (
        db.query(Post.id, Post.created_at)
        .join(User, Post.user_id == User.id)
        .filter(User.is_bot.is_(True))
        .all()
    )
    if not bot_posts:
        print("No bot posts available for engagement warm-up.")
        return

    bot_post_ids = [int(r[0]) for r in bot_posts]
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    post_created_map = {
        int(r[0]): (r[1].replace(tzinfo=None) if r[1] else now_naive - timedelta(days=1))
        for r in bot_posts
    }
    other_bot_pool = pick_random_bot_ids(db, count=200)
    total_bot_rows = (
        db.query(func.count(User.id)).filter(User.is_bot.is_(True)).scalar()
        or TARGET_BOT_COUNT
    )

    print("Running lightweight engagement warm-up wave in 5,000-row chunks...")
    t_wave = time.time()
    last_id = 0
    processed_bots = 0
    like_buffer: list[dict] = []
    follow_buffer: list[dict] = []
    comment_buffer: list[dict] = []

    while True:
        chunk_rows = (
            db.query(User.id)
            .filter(User.is_bot.is_(True), User.id > last_id)
            .order_by(User.id.asc())
            .limit(BATCH_SIZE)
            .all()
        )
        if not chunk_rows:
            break

        chunk_ids = [int(r[0]) for r in chunk_rows]
        last_id = chunk_ids[-1]
        processed_bots += len(chunk_ids)

        max_likes_per_bot = min(2, len(bot_post_ids))
        min_likes_per_bot = min(1, len(bot_post_ids))

        for bot_id in chunk_ids:
            # 1-2 random likes per bot to keep write volume modest
            like_k = rng.randint(min_likes_per_bot, max_likes_per_bot)
            for pid in rng.sample(bot_post_ids, like_k):
                like_buffer.append({"user_id": bot_id, "post_id": pid})

            # 0-1 follow per bot (70% chance of 1 follow, mostly toward the 65 creators)
            if rng.random() < 0.70:
                target_id = None
                for _ in range(5):
                    if creator_ids and rng.random() < 0.85:
                        candidate = rng.choice(creator_ids)
                    elif other_bot_pool:
                        candidate = rng.choice(other_bot_pool)
                    else:
                        candidate = rng.choice(chunk_ids)
                    if candidate != bot_id:
                        target_id = candidate
                        break
                if target_id is not None:
                    follow_buffer.append(
                        {"follower_id": bot_id, "following_id": target_id}
                    )

            if len(like_buffer) >= BATCH_SIZE:
                db.execute(mysql_insert(Like).prefix_with("IGNORE"), like_buffer)
                like_buffer.clear()

            if len(follow_buffer) >= BATCH_SIZE:
                db.execute(mysql_insert(Follow).prefix_with("IGNORE"), follow_buffer)
                follow_buffer.clear()

        commenters = rng.sample(
            chunk_ids, min(WARMUP_COMMENTS_PER_CHUNK, len(chunk_ids))
        )
        for commenter_id in commenters:
            pid = rng.choice(bot_post_ids)
            post_ts = post_created_map[pid]
            delta_mins = max(1, int((now_naive - post_ts).total_seconds() // 60))
            comment_ts = post_ts + timedelta(minutes=rng.randint(1, delta_mins))
            if comment_ts > now_naive:
                comment_ts = now_naive
            comment_buffer.append(
                {
                    "user_id": commenter_id,
                    "post_id": pid,
                    "content": rng.choice(NATURAL_COMMENTS),
                    "created_at": comment_ts,
                }
            )

        db.commit()
        print(f"  Warm-up processed: {processed_bots:,} / {total_bot_rows:,} bots")

    if like_buffer:
        for i in range(0, len(like_buffer), BATCH_SIZE):
            db.execute(
                mysql_insert(Like).prefix_with("IGNORE"),
                like_buffer[i : i + BATCH_SIZE],
            )
        like_buffer.clear()

    if follow_buffer:
        for i in range(0, len(follow_buffer), BATCH_SIZE):
            db.execute(
                mysql_insert(Follow).prefix_with("IGNORE"),
                follow_buffer[i : i + BATCH_SIZE],
            )
        follow_buffer.clear()

    if comment_buffer:
        for i in range(0, len(comment_buffer), BATCH_SIZE):
            db.execute(insert(Comment), comment_buffer[i : i + BATCH_SIZE])
        comment_buffer.clear()

    db.commit()
    print(f"Warm-up wave completed in {time.time() - t_wave:.2f}s.")


def seed_bots(refresh_warmup: bool = False) -> None:
    t_start = time.time()
    print("Ensuring database schema and indexes...")
    ensure_schema()

    rng = random.Random()
    db = SessionLocal()
    try:
        creator_ids = _ensure_target_bots(db, rng)
        _upload_full_photo_pool(db, creator_ids, rng)
        _run_warmup_wave(db, creator_ids, rng, force=refresh_warmup)

        final_bots = (
            db.query(func.count(User.id)).filter(User.is_bot.is_(True)).scalar() or 0
        )
        final_creators = (
            db.query(func.count(User.id))
            .filter(User.is_bot.is_(True), User.can_post.is_(True))
            .scalar()
            or 0
        )
        final_posts = (
            db.query(func.count(Post.id))
            .join(User, Post.user_id == User.id)
            .filter(User.is_bot.is_(True))
            .scalar()
            or 0
        )
        final_likes = db.query(func.count(Like.post_id)).scalar() or 0
        final_comments = db.query(func.count(Comment.id)).scalar() or 0
        final_follows = db.query(func.count(Follow.follower_id)).scalar() or 0

        print(
            f"Summary ({time.time() - t_start:.2f}s) -> "
            f"Bots: {final_bots:,} | Creators: {final_creators} | Bot Posts: {final_posts} | "
            f"Likes: {final_likes:,} | Comments: {final_comments:,} | Follows: {final_follows:,}"
        )
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Seed 20k bots, full photo pool, and lightweight engagement warm-up."
    )
    parser.add_argument(
        "--refresh-warmup",
        action="store_true",
        help="Re-run the initial engagement warm-up wave on already-seeded bots.",
    )
    args = parser.parse_args()
    seed_bots(refresh_warmup=args.refresh_warmup)