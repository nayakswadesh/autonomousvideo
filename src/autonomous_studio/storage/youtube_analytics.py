"""Durable, rebuildable storage for owner YouTube analytics."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


class YouTubeAnalyticsStore:
    """External analytics are isolated from the production workflow database."""

    def __init__(self, root: Path):
        self.path = root.resolve() / "youtube-analytics.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS videos (
                    video_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    project_version INTEGER NOT NULL,
                    channel_id TEXT,
                    title TEXT NOT NULL DEFAULT '',
                    duration_seconds REAL,
                    format TEXT NOT NULL,
                    privacy_status TEXT,
                    youtube_published_at TEXT,
                    first_seen_public_at TEXT,
                    last_seen_at TEXT NOT NULL,
                    thumbnail_sha256 TEXT,
                    UNIQUE(project_id, project_version)
                );
                CREATE TABLE IF NOT EXISTS collection_runs (
                    run_id TEXT PRIMARY KEY,
                    trigger TEXT NOT NULL,
                    requested_project_id TEXT,
                    started_at TEXT NOT NULL,
                    completed_at TEXT,
                    status TEXT NOT NULL,
                    data_through_date TEXT,
                    error TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS public_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    video_id TEXT NOT NULL,
                    collected_at TEXT NOT NULL,
                    age_hours REAL,
                    views INTEGER,
                    likes INTEGER,
                    comments INTEGER,
                    privacy_status TEXT,
                    UNIQUE(run_id, video_id)
                );
                CREATE TABLE IF NOT EXISTS daily_video_metrics (
                    video_id TEXT NOT NULL,
                    metric_date TEXT NOT NULL,
                    views INTEGER,
                    engaged_views INTEGER,
                    estimated_minutes_watched REAL,
                    average_view_duration REAL,
                    average_view_percentage REAL,
                    likes INTEGER,
                    comments INTEGER,
                    shares INTEGER,
                    subscribers_gained INTEGER,
                    subscribers_lost INTEGER,
                    videos_added_to_playlists INTEGER,
                    videos_removed_from_playlists INTEGER,
                    collected_at TEXT NOT NULL,
                    PRIMARY KEY(video_id, metric_date)
                );
                CREATE TABLE IF NOT EXISTS traffic_sources (
                    video_id TEXT NOT NULL,
                    metric_date TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    views INTEGER,
                    engaged_views INTEGER,
                    estimated_minutes_watched REAL,
                    average_view_duration REAL,
                    average_view_percentage REAL,
                    collected_at TEXT NOT NULL,
                    PRIMARY KEY(video_id, metric_date, source_type)
                );
                CREATE TABLE IF NOT EXISTS retention_points (
                    video_id TEXT NOT NULL,
                    elapsed_ratio REAL NOT NULL,
                    audience_watch_ratio REAL,
                    relative_retention REAL,
                    collected_at TEXT NOT NULL,
                    PRIMARY KEY(video_id, elapsed_ratio)
                );
                CREATE TABLE IF NOT EXISTS creative_snapshots (
                    video_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    project_version INTEGER NOT NULL,
                    captured_at TEXT NOT NULL,
                    payload TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_snapshots_video_time
                    ON public_snapshots(video_id, collected_at);
                CREATE INDEX IF NOT EXISTS idx_daily_video_date
                    ON daily_video_metrics(video_id, metric_date);
                """
            )

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=20)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    @contextmanager
    def collection_lock(self):
        """Prevent a scheduled run and Telegram request collecting simultaneously."""
        path = self.path.with_suffix(".lock")
        with path.open("a+b") as stream:
            stream.seek(0, 2)
            if stream.tell() == 0:
                stream.write(b"0")
                stream.flush()
            stream.seek(0)
            try:
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise RuntimeError("YouTube analytics collection is already running") from exc
            try:
                yield
            finally:
                stream.seek(0)
                if os.name == "nt":
                    msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(stream.fileno(), fcntl.LOCK_UN)

    def begin_run(self, run_id, trigger, project_id, started_at):
        with self.connect() as db:
            db.execute(
                "INSERT INTO collection_runs VALUES (?,?,?,?,NULL,'running',NULL,'')",
                (run_id, trigger, project_id, started_at),
            )

    def finish_run(self, run_id, completed_at, status, data_through_date=None, error=""):
        with self.connect() as db:
            db.execute(
                "UPDATE collection_runs SET completed_at=?,status=?,data_through_date=?,error=? "
                "WHERE run_id=?",
                (completed_at, status, data_through_date, error[:4000], run_id),
            )

    def upsert_video(self, row):
        with self.connect() as db:
            db.execute(
                """
                INSERT INTO videos(
                    video_id,project_id,project_version,channel_id,title,duration_seconds,
                    format,privacy_status,youtube_published_at,first_seen_public_at,last_seen_at,
                    thumbnail_sha256
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(video_id) DO UPDATE SET
                    channel_id=excluded.channel_id,title=excluded.title,
                    duration_seconds=excluded.duration_seconds,
                    privacy_status=excluded.privacy_status,
                    youtube_published_at=COALESCE(excluded.youtube_published_at,videos.youtube_published_at),
                    first_seen_public_at=COALESCE(videos.first_seen_public_at,excluded.first_seen_public_at),
                    last_seen_at=excluded.last_seen_at
                """,
                tuple(row[key] for key in (
                    "video_id", "project_id", "project_version", "channel_id", "title",
                    "duration_seconds", "format", "privacy_status", "youtube_published_at",
                    "first_seen_public_at", "last_seen_at", "thumbnail_sha256",
                )),
            )

    def save_creative_snapshot(self, video_id, project_id, version, captured_at, payload):
        with self.connect() as db:
            db.execute(
                "INSERT OR IGNORE INTO creative_snapshots VALUES (?,?,?,?,?)",
                (
                    video_id,
                    project_id,
                    version,
                    captured_at,
                    json.dumps(payload, ensure_ascii=False),
                ),
            )

    def add_public_snapshot(self, run_id, video_id, collected_at, age_hours, statistics, privacy):
        def integer(name):
            value = statistics.get(name)
            return int(value) if value is not None else None

        with self.connect() as db:
            db.execute(
                "INSERT OR IGNORE INTO public_snapshots VALUES (NULL,?,?,?,?,?,?,?,?)",
                (
                    run_id, video_id, collected_at, age_hours, integer("viewCount"),
                    integer("likeCount"), integer("commentCount"), privacy,
                ),
            )

    def upsert_daily(self, video_id, rows, collected_at):
        columns = (
            "views", "engagedViews", "estimatedMinutesWatched", "averageViewDuration",
            "averageViewPercentage", "likes", "comments", "shares", "subscribersGained",
            "subscribersLost", "videosAddedToPlaylists", "videosRemovedFromPlaylists",
        )
        with self.connect() as db:
            for row in rows:
                values = [row.get(name) for name in columns]
                db.execute(
                    """
                    INSERT INTO daily_video_metrics VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(video_id,metric_date) DO UPDATE SET
                        views=excluded.views,engaged_views=excluded.engaged_views,
                        estimated_minutes_watched=excluded.estimated_minutes_watched,
                        average_view_duration=excluded.average_view_duration,
                        average_view_percentage=excluded.average_view_percentage,
                        likes=excluded.likes,comments=excluded.comments,shares=excluded.shares,
                        subscribers_gained=excluded.subscribers_gained,
                        subscribers_lost=excluded.subscribers_lost,
                        videos_added_to_playlists=excluded.videos_added_to_playlists,
                        videos_removed_from_playlists=excluded.videos_removed_from_playlists,
                        collected_at=excluded.collected_at
                    """,
                    (video_id, row["day"], *values, collected_at),
                )

    def upsert_traffic(self, video_id, rows, collected_at):
        with self.connect() as db:
            for row in rows:
                db.execute(
                    """
                    INSERT INTO traffic_sources VALUES (?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(video_id,metric_date,source_type) DO UPDATE SET
                        views=excluded.views,engaged_views=excluded.engaged_views,
                        estimated_minutes_watched=excluded.estimated_minutes_watched,
                        average_view_duration=excluded.average_view_duration,
                        average_view_percentage=excluded.average_view_percentage,
                        collected_at=excluded.collected_at
                    """,
                    (
                        video_id, row["day"], row["insightTrafficSourceType"],
                        row.get("views"), row.get("engagedViews"),
                        row.get("estimatedMinutesWatched"), row.get("averageViewDuration"),
                        row.get("averageViewPercentage"), collected_at,
                    ),
                )

    def replace_retention(self, video_id, rows, collected_at):
        with self.connect() as db:
            db.execute("DELETE FROM retention_points WHERE video_id=?", (video_id,))
            db.executemany(
                "INSERT INTO retention_points VALUES (?,?,?,?,?)",
                [
                    (
                        video_id, row["elapsedVideoTimeRatio"], row.get("audienceWatchRatio"),
                        row.get("relativeRetentionPerformance"), collected_at,
                    )
                    for row in rows
                ],
            )

    def project_video(self, project_id):
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM videos WHERE project_id=? ORDER BY project_version DESC LIMIT 1",
                (project_id,),
            ).fetchone()
        return dict(row) if row else None

    def video_is_due(self, video_id, current=None):
        """Use denser snapshots for new releases and taper collection as they age."""
        current = current or datetime.now(timezone.utc)
        with self.connect() as db:
            row = db.execute(
                "SELECT youtube_published_at,last_seen_at FROM videos WHERE video_id=?",
                (video_id,),
            ).fetchone()
        if not row:
            return True

        def parsed(value):
            return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None

        last_seen = parsed(row["last_seen_at"])
        published = parsed(row["youtube_published_at"])
        if not last_seen:
            return True
        age_hours = (current - published).total_seconds() / 3600 if published else 0
        interval_hours = 3 if age_hours <= 72 else 24 if age_hours <= 28 * 24 else 7 * 24
        return (current - last_seen).total_seconds() >= interval_hours * 3600

    def report_data(self, project_id):
        video = self.project_video(project_id)
        if not video:
            raise ValueError(f"project {project_id} has no collected YouTube video")
        with self.connect() as db:
            latest = db.execute(
                "SELECT * FROM public_snapshots WHERE video_id=? "
                "ORDER BY collected_at DESC LIMIT 1",
                (video["video_id"],),
            ).fetchone()
            daily = db.execute(
                "SELECT * FROM daily_video_metrics WHERE video_id=? ORDER BY metric_date",
                (video["video_id"],),
            ).fetchall()
            traffic = db.execute(
                "SELECT source_type,SUM(COALESCE(views,0)) views FROM traffic_sources "
                "WHERE video_id=? GROUP BY source_type ORDER BY views DESC",
                (video["video_id"],),
            ).fetchall()
            retention = db.execute(
                "SELECT * FROM retention_points WHERE video_id=? ORDER BY elapsed_ratio",
                (video["video_id"],),
            ).fetchall()
        return {
            "video": video,
            "latest": dict(latest) if latest else None,
            "daily": [dict(row) for row in daily],
            "traffic": [dict(row) for row in traffic],
            "retention": [dict(row) for row in retention],
        }

    def last_run(self):
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM collection_runs ORDER BY started_at DESC LIMIT 1"
            ).fetchone()
        return dict(row) if row else None
