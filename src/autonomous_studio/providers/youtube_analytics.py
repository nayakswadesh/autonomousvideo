"""Read-only collection of YouTube performance data."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from uuid import uuid4

from autonomous_studio.domain.models import now
from autonomous_studio.providers.youtube import YOUTUBE_SCOPES, GoogleYouTubeClient
from autonomous_studio.storage.youtube_analytics import YouTubeAnalyticsStore

DAILY_METRICS = (
    "views,engagedViews,estimatedMinutesWatched,averageViewDuration,"
    "averageViewPercentage,likes,comments,shares,subscribersGained,subscribersLost,"
    "videosAddedToPlaylists,videosRemovedFromPlaylists"
)
TRAFFIC_METRICS = (
    "views,engagedViews,estimatedMinutesWatched,averageViewDuration,averageViewPercentage"
)


def _rows(response):
    names = [header["name"] for header in response.get("columnHeaders", [])]
    return [dict(zip(names, row, strict=True)) for row in response.get("rows", [])]


def _duration_seconds(value):
    match = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:([\d.]+)S)?", value or "")
    if not match:
        return None
    hours, minutes, seconds = match.groups()
    return int(hours or 0) * 3600 + int(minutes or 0) * 60 + float(seconds or 0)


def _parse_time(value):
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class GoogleYouTubeAnalyticsClient:
    def __init__(self, youtube=None):
        self.youtube = youtube or GoogleYouTubeClient()
        self._analytics_service = None

    def video_details(self, video_ids):
        service = self.youtube._service()
        result = []
        for offset in range(0, len(video_ids), 50):
            response = service.videos().list(
                part="id,snippet,status,statistics,contentDetails",
                id=",".join(video_ids[offset : offset + 50]),
                maxResults=50,
            ).execute()
            result.extend(response.get("items", []))
        return result

    def _analytics(self):
        from googleapiclient.discovery import build

        if self._analytics_service is None:
            self._analytics_service = build(
                "youtubeAnalytics",
                "v2",
                credentials=self.youtube._credentials(YOUTUBE_SCOPES),
                cache_discovery=False,
            )
        return self._analytics_service

    def report(self, *, video_id, start_date, end_date, metrics, dimensions):
        response = self._analytics().reports().query(
            ids="channel==MINE",
            startDate=start_date,
            endDate=end_date,
            metrics=metrics,
            dimensions=dimensions,
            filters=f"video=={video_id}",
            sort=dimensions,
        ).execute()
        return _rows(response)

    def daily(self, video_id, start_date, end_date):
        return self.report(
            video_id=video_id, start_date=start_date, end_date=end_date,
            metrics=DAILY_METRICS, dimensions="day",
        )

    def traffic(self, video_id, start_date, end_date):
        return self.report(
            video_id=video_id, start_date=start_date, end_date=end_date,
            metrics=TRAFFIC_METRICS, dimensions="day,insightTrafficSourceType",
        )

    def retention(self, video_id, start_date, end_date):
        return self.report(
            video_id=video_id, start_date=start_date, end_date=end_date,
            metrics="audienceWatchRatio,relativeRetentionPerformance",
            dimensions="elapsedVideoTimeRatio",
        )


class YouTubeAnalyticsCollector:
    """Collect owner metrics without mutating production project state."""

    def __init__(self, repo, client=None, store=None):
        self.repo = repo
        self.client = client or GoogleYouTubeAnalyticsClient()
        self.store = store or YouTubeAnalyticsStore(repo.root)

    @staticmethod
    def _creative(project):
        spec = project.spec
        shots = getattr(spec, "shots", [])
        if not shots:
            shots = [
                beat
                for chapter in getattr(spec, "chapters", [])
                for beat in chapter.visual_beats
            ]
        return {
            "format": spec.format,
            "topic": spec.brief.topic,
            "title": spec.brief.title,
            "hook": getattr(spec, "hook", "") or getattr(spec.brief, "hook", ""),
            "payoff": getattr(spec, "payoff", "") or getattr(spec.brief, "payoff", ""),
            "narration": getattr(spec, "narration_script", ""),
            "scene_count": len(shots),
            "scene_types": [
                getattr(shot, "type", getattr(shot, "shot_type", "unknown")) for shot in shots
            ],
            "closed_captions": spec.closed_captions,
            "tts_provider": project.creation_settings.get("tts_provider"),
        }

    def _uploads(self, project_id=None):
        projects = [self.repo.load(project_id)] if project_id else self.repo.all_projects()
        found = []
        for project in projects:
            uploads = [item for item in project.youtube_uploads if item.video_id]
            if uploads:
                found.append((project, uploads[-1]))
        if project_id and not found:
            raise ValueError(f"project {project_id} has no confirmed YouTube upload")
        if project_id is None:
            current = datetime.now(timezone.utc)
            found = [
                pair
                for pair in found
                if self.store.video_is_due(pair[1].video_id, current=current)
            ]
        return found

    def collect(self, project_id=None, *, trigger="cli"):
        with self.store.collection_lock():
            return self._collect(project_id, trigger=trigger)

    def _collect(self, project_id=None, *, trigger="cli"):
        run_id = uuid4().hex
        started = now()
        self.store.begin_run(run_id, trigger, project_id, started)
        warnings = []
        collected = []
        try:
            uploads = self._uploads(project_id)
            details = {
                item["id"]: item
                for item in self.client.video_details([upload.video_id for _, upload in uploads])
            }
            collected_at = now()
            current = datetime.now(timezone.utc)
            for project, upload in uploads:
                item = details.get(upload.video_id)
                if item is None:
                    warnings.append(f"{upload.video_id}: YouTube returned no video resource")
                    continue
                snippet = item.get("snippet", {})
                status = item.get("status", {})
                published = snippet.get("publishedAt")
                published_time = _parse_time(published)
                age_hours = (
                    (current - published_time).total_seconds() / 3600 if published_time else None
                )
                privacy = status.get("privacyStatus")
                thumbnail = None
                if project.publication:
                    artifact = next(
                        (
                            a
                            for a in project.artifacts
                            if a.id == project.publication.thumbnail_artifact_id
                        ),
                        None,
                    )
                    thumbnail = artifact.sha256 if artifact else None
                self.store.upsert_video(
                    {
                        "video_id": upload.video_id,
                        "project_id": project.id,
                        "project_version": upload.project_version,
                        "channel_id": snippet.get("channelId") or upload.channel_id,
                        "title": snippet.get("title", ""),
                        "duration_seconds": _duration_seconds(
                            item.get("contentDetails", {}).get("duration")
                        ),
                        "format": project.spec.format,
                        "privacy_status": privacy,
                        "youtube_published_at": published,
                        "first_seen_public_at": collected_at if privacy == "public" else None,
                        "last_seen_at": collected_at,
                        "thumbnail_sha256": thumbnail,
                    }
                )
                self.store.save_creative_snapshot(
                    upload.video_id, project.id, upload.project_version, collected_at,
                    self._creative(project),
                )
                self.store.add_public_snapshot(
                    run_id, upload.video_id, collected_at, age_hours,
                    item.get("statistics", {}), privacy,
                )
                start_date = (published_time or current).date().isoformat()
                end_date = current.date().isoformat()
                for name, fetch, save in (
                    ("daily", self.client.daily, self.store.upsert_daily),
                    ("traffic", self.client.traffic, self.store.upsert_traffic),
                    ("retention", self.client.retention, self.store.replace_retention),
                ):
                    try:
                        save(
                            upload.video_id,
                            fetch(upload.video_id, start_date, end_date),
                            collected_at,
                        )
                    except Exception as exc:
                        warnings.append(f"{upload.video_id} {name}: {str(exc)[:300]}")
                self.write_project_report(project.id)
                collected.append(project.id)
            status = "partial" if warnings else "completed"
            self.store.finish_run(
                run_id, now(), status, current.date().isoformat(), "\n".join(warnings)
            )
            return {"run_id": run_id, "status": status, "projects": collected, "warnings": warnings}
        except Exception as exc:
            self.store.finish_run(run_id, now(), "failed", error=str(exc))
            raise

    def report(self, project_id):
        data = self.store.report_data(project_id)
        daily = data["daily"]
        total_keys = (
            "views", "engaged_views", "estimated_minutes_watched", "likes", "comments",
            "shares", "subscribers_gained", "subscribers_lost",
        )
        totals = {key: None for key in total_keys}
        if daily:
            for key in total_keys:
                totals[key] = sum((row.get(key) or 0) for row in daily)
            weighted = sum((row.get("views") or 0) for row in daily)
            for key in ("average_view_duration", "average_view_percentage"):
                totals[key] = (
                    sum((row.get(key) or 0) * (row.get("views") or 0) for row in daily) / weighted
                    if weighted else None
                )
        latest = data["latest"] or {}
        public_views = latest.get("views") or 0
        engaged = totals.get("engaged_views")
        totals["engaged_view_proxy_percentage"] = (
            engaged / public_views * 100
            if engaged is not None and public_views
            else None
        )
        availability = {
            "public_counters": "available" if data["latest"] else "pending",
            "owner_daily_metrics": "available" if daily else "pending",
            "traffic_sources": "available" if data["traffic"] else "pending",
            "audience_retention": "available" if data["retention"] else "pending",
        }
        return {
            **data,
            "totals": totals,
            "availability": availability,
            "generated_at": now(),
        }

    def write_project_report(self, project_id):
        data = self.report(project_id)
        root = self.repo.project_dir(project_id)
        json_path = root / "youtube-analytics-latest.json"
        md_path = root / "youtube-analytics-latest.md"
        temporary = json_path.with_name(f".{json_path.name}.{uuid4().hex}.tmp")
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temporary, json_path)
        latest, totals = data["latest"] or {}, data["totals"]
        proxy = totals.get("engaged_view_proxy_percentage")
        lines = [
            f"# YouTube analytics — {data['video']['title']}", "",
            f"Generated: {data['generated_at']}",
            f"Video: https://www.youtube.com/watch?v={data['video']['video_id']}", "",
            "## Current counters", "",
            f"- Views: {latest.get('views', 'unavailable')}",
            f"- Likes: {latest.get('likes', 'unavailable')}",
            f"- Comments: {latest.get('comments', 'unavailable')}", "",
            "## Owner analytics", "",
            f"- Engaged views: {totals.get('engaged_views') or 'unavailable'}",
            f"- Average view duration: {totals.get('average_view_duration') or 'unavailable'}",
            "- Average percentage viewed: "
            f"{totals.get('average_view_percentage') or 'unavailable'}",
            "- Shares: "
            + (
                str(totals.get("shares"))
                if totals.get("shares") is not None
                else "unavailable"
            ),
            "- Subscribers gained: "
            + (
                str(totals.get("subscribers_gained"))
                if totals.get("subscribers_gained") is not None
                else "unavailable"
            ),
            "- Engaged/views proxy: " + (f"{proxy:.1f}%" if proxy is not None else "unavailable"),
            "",
            "The engaged/views value is a derived proxy, not YouTube Studio's exact "
            "Stayed to watch metric.",
            "",
            "Owner analytics availability: " + data["availability"]["owner_daily_metrics"],
        ]
        temporary = md_path.with_name(f".{md_path.name}.{uuid4().hex}.tmp")
        temporary.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.replace(temporary, md_path)
        return data

    def status(self):
        return {"database": str(self.store.path), "last_run": self.store.last_run()}
