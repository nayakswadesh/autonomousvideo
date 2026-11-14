import json
from datetime import datetime, timedelta, timezone

from typer.testing import CliRunner

from autonomous_studio.cli import app
from autonomous_studio.domain.models import YouTubeUpload
from autonomous_studio.providers.youtube_analytics import YouTubeAnalyticsCollector
from autonomous_studio.workflow import Studio


class FakeAnalyticsClient:
    def video_details(self, video_ids):
        return [
            {
                "id": video_ids[0],
                "snippet": {
                    "title": "A measured Short",
                    "channelId": "UC-test",
                    "publishedAt": "2026-10-20T10:00:00Z",
                },
                "status": {"privacyStatus": "public"},
                "statistics": {"viewCount": "1121", "likeCount": "10", "commentCount": "0"},
                "contentDetails": {"duration": "PT58S"},
            }
        ]

    def daily(self, video_id, start_date, end_date):
        return [
            {
                "day": "2026-10-24",
                "views": 1121,
                "engagedViews": 288,
                "estimatedMinutesWatched": 67.2,
                "averageViewDuration": 13.0,
                "averageViewPercentage": 23.1,
                "likes": 10,
                "comments": 0,
                "shares": 0,
                "subscribersGained": 1,
                "subscribersLost": 0,
                "videosAddedToPlaylists": 0,
                "videosRemovedFromPlaylists": 0,
            }
        ]

    def traffic(self, video_id, start_date, end_date):
        return [
            {
                "day": "2026-10-24",
                "insightTrafficSourceType": "SHORTS",
                "views": 1080,
                "engagedViews": 280,
                "estimatedMinutesWatched": 65.0,
                "averageViewDuration": 13.0,
                "averageViewPercentage": 23.0,
            }
        ]

    def retention(self, video_id, start_date, end_date):
        return [
            {
                "elapsedVideoTimeRatio": 0.25,
                "audienceWatchRatio": 0.31,
                "relativeRetentionPerformance": 0.22,
            }
        ]


class DelayedRetentionClient(FakeAnalyticsClient):
    def retention(self, video_id, start_date, end_date):
        raise RuntimeError("retention is not ready")


class PendingOwnerAnalyticsClient(FakeAnalyticsClient):
    def daily(self, video_id, start_date, end_date):
        return []

    def traffic(self, video_id, start_date, end_date):
        return []

    def retention(self, video_id, start_date, end_date):
        return []


def uploaded_project(tmp_path, brief):
    studio = Studio(tmp_path)
    project = studio.create(brief)
    project.youtube_uploads.append(
        YouTubeUpload(
            id="upload-1",
            project_version=project.version,
            status="uploaded",
            video_id="youtube-video-1",
            channel_id="UC-test",
            thumbnail_set=True,
        )
    )
    studio.repo.save(project, "youtube_upload_fixture", {})
    return studio, project


def test_collection_is_durable_and_writes_project_report(tmp_path, brief):
    studio, project = uploaded_project(tmp_path, brief)
    collector = YouTubeAnalyticsCollector(studio.repo, client=FakeAnalyticsClient())

    result = collector.collect(project.id)

    assert result["status"] == "completed"
    report = collector.report(project.id)
    assert report["latest"]["views"] == 1121
    assert report["totals"]["engaged_views"] == 288
    assert round(report["totals"]["engaged_view_proxy_percentage"], 1) == 25.7
    assert report["traffic"][0] == {"source_type": "SHORTS", "views": 1080}
    assert report["retention"][0]["audience_watch_ratio"] == 0.31
    assert (tmp_path / "youtube-analytics.sqlite3").is_file()
    root = studio.repo.project_dir(project.id)
    assert (root / "youtube-analytics-latest.md").is_file()
    saved = json.loads((root / "youtube-analytics-latest.json").read_text(encoding="utf-8"))
    assert saved["video"]["video_id"] == "youtube-video-1"


def test_delayed_retention_is_partial_not_a_failed_collection(tmp_path, brief):
    studio, project = uploaded_project(tmp_path, brief)
    collector = YouTubeAnalyticsCollector(studio.repo, client=DelayedRetentionClient())

    result = collector.collect(project.id)

    assert result["status"] == "partial"
    assert "retention is not ready" in result["warnings"][0]
    assert collector.report(project.id)["latest"]["views"] == 1121


def test_repeated_collection_upserts_daily_rows_and_appends_snapshots(tmp_path, brief):
    studio, project = uploaded_project(tmp_path, brief)
    collector = YouTubeAnalyticsCollector(studio.repo, client=FakeAnalyticsClient())
    collector.collect(project.id)
    collector.collect(project.id)

    with collector.store.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM daily_video_metrics").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM public_snapshots").fetchone()[0] == 2
        assert db.execute("SELECT COUNT(*) FROM creative_snapshots").fetchone()[0] == 1


def test_pending_owner_analytics_are_not_reported_as_zero(tmp_path, brief):
    studio, project = uploaded_project(tmp_path, brief)
    collector = YouTubeAnalyticsCollector(studio.repo, client=PendingOwnerAnalyticsClient())

    collector.collect(project.id)
    report = collector.report(project.id)

    assert report["latest"]["views"] == 1121
    assert report["totals"]["engaged_views"] is None
    assert report["totals"]["engaged_view_proxy_percentage"] is None
    assert report["availability"]["owner_daily_metrics"] == "pending"


def test_project_without_confirmed_upload_is_rejected(tmp_path, brief):
    studio = Studio(tmp_path)
    project = studio.create(brief)
    collector = YouTubeAnalyticsCollector(studio.repo, client=FakeAnalyticsClient())

    try:
        collector.collect(project.id)
    except ValueError as exc:
        assert "no confirmed YouTube upload" in str(exc)
    else:
        raise AssertionError("collection should reject a project without a YouTube video")


def test_collect_cli_accepts_optional_positional_project_id(monkeypatch, tmp_path):
    received = []

    def collect(self, project_id=None, *, trigger="cli"):
        received.append((project_id, trigger))
        return {"run_id": "test", "status": "completed", "projects": [], "warnings": []}

    monkeypatch.setattr(
        "autonomous_studio.providers.youtube_analytics.YouTubeAnalyticsCollector.collect",
        collect,
    )
    result = CliRunner().invoke(
        app,
        ["--root", str(tmp_path), "collect-youtube-analytics", "2e9783841fa7"],
    )

    assert result.exit_code == 0
    assert received == [("2e9783841fa7", "cli")]


def test_scheduled_collection_tapers_with_video_age(tmp_path, brief):
    studio, project = uploaded_project(tmp_path, brief)
    collector = YouTubeAnalyticsCollector(studio.repo, client=FakeAnalyticsClient())
    collector.collect(project.id)
    current = datetime.now(timezone.utc)

    assert collector.store.video_is_due("youtube-video-1", current=current) is False
    with collector.store.connect() as db:
        db.execute(
            "UPDATE videos SET youtube_published_at=?,last_seen_at=? WHERE video_id=?",
            (
                (current - timedelta(days=10)).isoformat(),
                (current - timedelta(hours=25)).isoformat(),
                "youtube-video-1",
            ),
        )
    assert collector.store.video_is_due("youtube-video-1", current=current) is True
    with collector.store.connect() as db:
        db.execute(
            "UPDATE videos SET youtube_published_at=?,last_seen_at=? WHERE video_id=?",
            (
                (current - timedelta(days=60)).isoformat(),
                (current - timedelta(days=2)).isoformat(),
                "youtube-video-1",
            ),
        )
    assert collector.store.video_is_due("youtube-video-1", current=current) is False
