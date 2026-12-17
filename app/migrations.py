from sqlalchemy import text
from sqlalchemy.engine import Engine
from .database import Base, engine


def ensure_schema(db_engine: Engine = engine) -> None:
    """Safely ensure tables, bot columns, and performance indexes exist in MySQL."""
    Base.metadata.create_all(bind=db_engine)

    with db_engine.begin() as conn:
        user_cols = {
            row[0]
            for row in conn.execute(
                text(
                    """
                    SELECT COLUMN_NAME
                    FROM INFORMATION_SCHEMA.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'users'
                    """
                )
            ).fetchall()
        }

        if "is_bot" not in user_cols:
            conn.execute(
                text("ALTER TABLE users ADD COLUMN is_bot TINYINT(1) NOT NULL DEFAULT 0")
            )

        if "can_post" not in user_cols:
            conn.execute(
                text("ALTER TABLE users ADD COLUMN can_post TINYINT(1) NOT NULL DEFAULT 0")
            )

        user_indexed_cols = {
            row[0]
            for row in conn.execute(
                text(
                    """
                    SELECT COLUMN_NAME
                    FROM INFORMATION_SCHEMA.STATISTICS
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'users'
                    """
                )
            ).fetchall()
        }

        if "is_bot" not in user_indexed_cols:
            conn.execute(text("CREATE INDEX ix_users_is_bot ON users (is_bot)"))

        if "can_post" not in user_indexed_cols:
            conn.execute(text("CREATE INDEX ix_users_can_post ON users (can_post)"))

        post_indexed_cols = {
            row[0]
            for row in conn.execute(
                text(
                    """
                    SELECT COLUMN_NAME
                    FROM INFORMATION_SCHEMA.STATISTICS
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'posts'
                    """
                )
            ).fetchall()
        }

        if "created_at" not in post_indexed_cols:
            conn.execute(text("CREATE INDEX idx_posts_created_at ON posts (created_at)"))

        if "user_id" not in post_indexed_cols:
            conn.execute(text("CREATE INDEX idx_posts_user_id ON posts (user_id)"))
