import json
import shutil
from datetime import datetime

import pytest
from google.auth.exceptions import RefreshError

from autonomous_studio.domain.models import PublicationPackage, State
from autonomous_studio.providers.youtube import GoogleYouTubeClient, YouTubePublisher
from autonomous_studio.storage.repository import write_json
from autonomous_studio.workflow import Studio


class FakeYouTube:
    def __init__(self, *, upload_error=None, thumbnail_error=None):
        self.upload_error = upload_error
        self.thumbnail_error = thumbnail_error
        self.uploads = []
        self.thumbnails = []

    def confirmed_channel(self):
        return {"id": "UC-confirmed", "title": "Confirmed Channel"}

    def upload_video(self, video, body):
        self.uploads.append((video, body))
        if self.upload_error:
            raise self.upload_error
        return {"id": "private-video-1", "snippet": {"channelId": "UC-confirmed"}}

    def set_thumbnail(self, video_id, thumbnail):
        self.thumbnails.append((video_id, thumbnail))
        if self.thumbnail_error:
            raise self.thumbnail_error
        return {"items": []}

    def video_state(self, video_id):
        return {"items": [{"id": video_id, "processingDetails": {"processingStatus": "succeeded"}}]}


def test_legacy_upload_scope_remains_usable_until_analytics_reauthorization(
    tmp_path, monkeypatch
):
    from google.oauth2.credentials import Credentials

    from autonomous_studio.providers.youtube import YOUTUBE_SCOPES

    token = tmp_path / "token.json"
    token.write_text("saved token", encoding="utf-8")
    monkeypatch.setattr(
        "autonomous_studio.providers.youtube.oauth_paths",
        lambda: (tmp_path / "client.json", token, tmp_path / "channel.json"),
    )

    class ExistingCredentials:
        expired = False
        valid = True

        def has_scopes(self, scopes):
            return "https://www.googleapis.com/auth/yt-analytics.readonly" not in scopes

    monkeypatch.setattr(
        Credentials,
        "from_authorized_user_file",
        lambda *args, **kwargs: ExistingCredentials(),
    )
    client = GoogleYouTubeClient()
    assert client._credentials().valid is True
    with pytest.raises(ValueError, match="permissions required"):
        client._credentials(YOUTUBE_SCOPES)


def test_manual_token_refresh_verifies_channel_before_saving(tmp_path, monkeypatch):
    import googleapiclient.discovery
    from google.oauth2.credentials import Credentials

    token = tmp_path / "token.json"
    token.write_text("old token", encoding="utf-8")
    channel = tmp_path / "channel.json"
    write_json(channel, {"channel_id": "UC-confirmed"})
    monkeypatch.setattr(
        "autonomous_studio.providers.youtube.oauth_paths",
        lambda: (tmp_path / "client.json", token, channel),
    )

    class FakeCredentials:
        refresh_token = "saved-refresh-token"
        valid = True
        expiry = datetime(2030, 1, 1)
        refreshes = 0

        def refresh(self, request):
            self.refreshes += 1

        def to_json(self):
            return '{"token":"new token"}'

    credentials = FakeCredentials()
    monkeypatch.setattr(
        Credentials, "from_authorized_user_file", lambda *args, **kwargs: credentials
    )
    actual_channel_id = ["UC-confirmed"]

    class FakeChannels:
        def list(self, **kwargs):
            return self

        def execute(self):
            return {
                "items": [
                    {"id": actual_channel_id[0], "snippet": {"title": "CryoKnowledge"}}
                ]
            }

    class FakeService:
        def channels(self):
            return FakeChannels()

    monkeypatch.setattr(googleapiclient.discovery, "build", lambda *args, **kwargs: FakeService())
    result = GoogleYouTubeClient().refresh_saved_access_token()

    assert credentials.refreshes == 1
    assert result["channel_title"] == "CryoKnowledge"
    assert token.read_text(encoding="utf-8") == '{"token":"new token"}'
    token.write_text("old token", encoding="utf-8")
    actual_channel_id[0] = "UC-different"
    with pytest.raises(ValueError, match="differs from the confirmed channel"):
        GoogleYouTubeClient().refresh_saved_access_token()
    assert token.read_text(encoding="utf-8") == "old token"


def test_manual_token_refresh_rejection_keeps_saved_token(tmp_path, monkeypatch):
    from google.oauth2.credentials import Credentials

    token = tmp_path / "token.json"
    token.write_text("old token", encoding="utf-8")
    channel = tmp_path / "channel.json"
    write_json(channel, {"channel_id": "UC-confirmed"})
    monkeypatch.setattr(
        "autonomous_studio.providers.youtube.oauth_paths",
        lambda: (tmp_path / "client.json", token, channel),
    )

    class RejectedCredentials:
        refresh_token = "saved-refresh-token"

        def refresh(self, request):
            raise RefreshError("invalid_grant")

    monkeypatch.setattr(
        Credentials, "from_authorized_user_file", lambda *args, **kwargs: RejectedCredentials()
    )
    with pytest.raises(ValueError, match="Google rejected"):
        GoogleYouTubeClient().refresh_saved_access_token()
    assert token.read_text(encoding="utf-8") == "old token"


def completed_project(tmp_path, brief):
    studio = Studio(tmp_path)
    project = studio.create(brief)
    project.state = State.COMPLETED
    output = studio.repo.attempt_dir(project, "publication-test")
    video = output / "final-video.mp4"
    video.write_bytes(b"deterministic-video")
    metadata = output / "youtube-metadata.json"
    write_json(
        metadata,
        {
            "upload": {
                "snippet": {
                    "title": "A private test",
                    "description": "Description",
                    "tags": ["Earthquake history", "seismology"],
                    "categoryId": "27",
                    "defaultLanguage": "en",
                },
                "status": {
                    "privacyStatus": "private",
                    "selfDeclaredMadeForKids": False,
                    "containsSyntheticMedia": True,
                },
            }
        },
    )
    thumbnail = output / "selected-thumbnail.png"
    thumbnail.write_bytes(b"deterministic-thumbnail")
    release = output / "release-status.json"
    write_json(
        release,
        {"status": "cleared", "project_id": project.id, "project_version": project.version},
    )
    artifacts = [
        studio.repo.artifact(project, video, "prototype"),
        studio.repo.artifact(project, metadata, "youtube_metadata"),
        studio.repo.artifact(project, thumbnail, "thumbnail_candidate"),
        studio.repo.artifact(project, release, "release_status"),
    ]
    project.artifacts.extend(artifacts)
    project.publication = PublicationPackage(
        title="A private test",
        description="Description",
        hashtags=["#science"],
        title_artifact_id=artifacts[1].id,
        description_artifact_id=artifacts[1].id,
        metadata_artifact_id=artifacts[1].id,
        thumbnail_artifact_id=artifacts[2].id,
        usage_artifact_id=artifacts[1].id,
        release_status_artifact_id=artifacts[3].id,
    )
    root = studio.repo.project_dir(project.id)
    for name, source in {
        "final-video.mp4": video,
        "youtube-metadata.json": metadata,
        "selected-thumbnail.png": thumbnail,
        "release-status.json": release,
    }.items():
        shutil.copyfile(source, root / name)
    studio.repo.save(project, "completed_fixture", {})
    return studio, project


def test_private_upload_uses_cleared_package_and_is_idempotent(tmp_path, brief):
    studio, project = completed_project(tmp_path, brief)
    client = FakeYouTube()
    publisher = YouTubePublisher(studio.repo, client)

    result = publisher.publish(project.id)

    assert result.status == "uploaded" and result.video_id == "private-video-1"
    assert result.channel_id == "UC-confirmed" and result.thumbnail_set is True
    assert client.uploads[0][1]["status"] == {
        "privacyStatus": "private",
        "selfDeclaredMadeForKids": False,
        "containsSyntheticMedia": True,
    }
    assert len(client.thumbnails) == 1
    payload = client.uploads[0][1]
    assert payload["snippet"]["tags"] == ["Earthquake history", "seismology"]
    assert payload["snippet"]["defaultLanguage"] == "en"
    assert payload["snippet"]["defaultAudioLanguage"] == "en"
    assert payload["paidProductPlacementDetails"] == {"hasPaidProductPlacement": False}
    repeated = publisher.publish(project.id)
    assert repeated.video_id == result.video_id and len(client.uploads) == 1
    receipt = json.loads(
        (studio.repo.project_dir(project.id) / "youtube-upload.json").read_text(encoding="utf-8")
    )
    assert receipt["status"] == "uploaded" and receipt["made_for_kids"] is False


def test_unknown_upload_outcome_is_not_replayed(tmp_path, brief):
    studio, project = completed_project(tmp_path, brief)
    client = FakeYouTube(upload_error=TimeoutError("connection ended"))
    publisher = YouTubePublisher(studio.repo, client)

    result = publisher.publish(project.id)

    assert result.status == "ambiguous" and not result.video_id
    with pytest.raises(ValueError, match="unresolved outcome"):
        publisher.publish(project.id)
    assert len(client.uploads) == 1


def test_thumbnail_failure_retries_thumbnail_without_duplicate_video(tmp_path, brief):
    studio, project = completed_project(tmp_path, brief)
    client = FakeYouTube(thumbnail_error=RuntimeError("thumbnail unavailable"))
    publisher = YouTubePublisher(studio.repo, client)
    first = publisher.publish(project.id)
    assert first.status == "uploaded_thumbnail_failed" and len(client.uploads) == 1

    client.thumbnail_error = None
    second = publisher.publish(project.id)

    assert second.status == "uploaded" and second.thumbnail_set is True
    assert len(client.uploads) == 1 and len(client.thumbnails) == 2


def test_upload_rejects_incomplete_project(tmp_path, brief):
    studio = Studio(tmp_path)
    project = studio.create(brief)
    with pytest.raises(ValueError, match="completed project"):
        YouTubePublisher(studio.repo, FakeYouTube()).publish(project.id)


def test_upload_uses_final_selected_thumbnail_not_earlier_candidate(tmp_path, brief):
    from autonomous_studio.storage.repository import digest

    studio, project = completed_project(tmp_path, brief)
    original = project.publication.thumbnail_artifact_id
    output = studio.repo.attempt_dir(project, "final-thumbnail-selection")
    selected = output / "approved-thumbnail.png"
    selected.write_bytes(b"new final publication selection")
    artifact = studio.repo.artifact(project, selected, "thumbnail_candidate")
    project.artifacts.append(artifact)
    project.publication.thumbnail_artifact_id = artifact.id
    root = studio.repo.project_dir(project.id)
    shutil.copyfile(selected, root / "selected-thumbnail.png")
    metadata_before = (root / "youtube-metadata.json").read_bytes()
    studio.repo.save(project, "final_thumbnail_selected", {})
    client = FakeYouTube()
    upload = YouTubePublisher(studio.repo, client).publish(project.id)
    assert project.publication.thumbnail_artifact_id != original
    assert client.thumbnails[0][1].read_bytes() == selected.read_bytes()
    assert upload.source_sha256["thumbnail"] == digest(selected)
    assert (root / "youtube-metadata.json").read_bytes() == metadata_before
    selection = diagnostic_records(studio.repo, project.id)[0]
    assert selection["thumbnail_artifact_id"] == artifact.id
    assert selection["thumbnail_artifact_sha256"] == digest(selected)


def test_upload_rejects_thumbnail_that_differs_from_final_selection(tmp_path, brief):
    studio, project = completed_project(tmp_path, brief)
    root = studio.repo.project_dir(project.id)
    (root / "selected-thumbnail.png").write_bytes(b"unapproved replacement")
    client = FakeYouTube()
    with pytest.raises(ValueError, match="selected-thumbnail.png"):
        YouTubePublisher(studio.repo, client).publish(project.id)
    assert not client.uploads and not client.thumbnails


def test_google_upload_requests_the_paid_placement_part(tmp_path, monkeypatch):
    video = tmp_path / "video.mp4"
    video.write_bytes(b"fixture")
    calls = []

    class Service:
        def videos(self):
            return self

        def insert(self, **kwargs):
            calls.append(kwargs)
            return self

        def next_chunk(self):
            return None, {"id": "test-video"}

    client = GoogleYouTubeClient()
    monkeypatch.setattr(client, "_service", lambda: Service())
    body = {"paidProductPlacementDetails": {"hasPaidProductPlacement": False}}
    assert client.upload_video(video, body)["id"] == "test-video"
    assert calls[0]["part"] == "snippet,status,paidProductPlacementDetails"
    assert calls[0]["body"] == body


def diagnostic_records(repo, project_id):
    path = repo.project_dir(project_id) / "youtube-upload-diagnostics.jsonl"
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()]


class ObservedYouTube(FakeYouTube):
    def __init__(self, *, statuses=(), **kwargs):
        super().__init__(**kwargs)
        self.calls = []
        self.statuses = iter(statuses)

    def upload_video(self, video, body):
        self.calls.append("video_upload")
        return super().upload_video(video, body)

    def video_state(self, video_id):
        self.calls.append("video_state")
        return {"items": [{"id": video_id,
            "status": {"uploadStatus": "uploaded", "privacyStatus": "private"},
            "processingDetails": {"processingStatus": next(self.statuses, "succeeded"),
                                  "thumbnailsAvailability": "inProgress"},
            "contentDetails": {"hasCustomThumbnail": False},
            "snippet": {"description": "DO_NOT_LOG_THIS", "thumbnails": {
                "high": {"url": "https://i.ytimg.com/vi/test/hqdefault.jpg",
                         "width": 480, "height": 360},
                "shortsAspectRatio": {"url": "https://i.ytimg.com/vi/test/short.jpg",
                                      "width": 720, "height": 1280}}}}]}

    def set_thumbnail(self, video_id, thumbnail):
        self.calls.append("thumbnail_set")
        super().set_thumbnail(video_id, thumbnail)
        return {"kind": "youtube#thumbnailSetResponse", "etag": "test-etag",
                "credentials": "DO_NOT_LOG_THIS", "items": [{"high": {
                    "url": "https://i.ytimg.com/vi/test/hqdefault_custom.jpg",
                    "width": 1280, "height": 720}}]}


def test_thumbnail_waits_for_processing_and_uploads_approved_image(tmp_path, brief, monkeypatch):
    from autonomous_studio.storage.repository import digest

    studio, project = completed_project(tmp_path, brief)
    client = ObservedYouTube(statuses=["processing", "processing", "succeeded"])
    delays = []

    def wait(seconds):
        delays.append(seconds)
        saved = studio.repo.load(project.id).youtube_uploads[-1]
        assert saved.status == "thumbnail_pending" and saved.video_id == "private-video-1"
        assert not client.thumbnails

    monkeypatch.setattr("autonomous_studio.providers.youtube.sleep", wait)
    upload = YouTubePublisher(studio.repo, client).publish(project.id)
    assert upload.status == "uploaded"
    assert delays == [60, 60]
    assert client.calls == ["video_upload", "video_state", "video_state", "video_state", "thumbnail_set"]
    records = diagnostic_records(studio.repo, project.id)
    assert [r["event"] for r in records] == [
        "publication_files_verified", "video_upload_started", "video_upload_returned",
        "video_state_observed", "video_state_observed", "video_state_observed",
        "thumbnail_request_started", "thumbnail_request_returned"]
    selected = records[0]
    assert selected["thumbnail_artifact_id"] == project.publication.thumbnail_artifact_id
    assert selected["thumbnail_artifact_sha256"] == selected["thumbnail_file_sha256"]
    assert selected["thumbnail_file_sha256"] == digest(client.thumbnails[0][1])
    assert records[3]["items"][0]["processing"]["processingStatus"] == "processing"
    assert records[3]["items"][0]["has_custom_thumbnail"] is False
    assert records[3]["items"][0]["thumbnails"]["shortsAspectRatio"]["width"] == 720
    assert records[5]["items"][0]["processing"]["processingStatus"] == "succeeded"
    assert records[-1]["items"][0]["high"]["width"] == 1280
    assert records[-1]["visual_match_verified"] is False
    assert "DO_NOT_LOG_THIS" not in json.dumps(records)
    assert all(r["upload_id"] == upload.id and r["timestamp_utc"] for r in records)
    YouTubePublisher(studio.repo, client).publish(project.id)
    assert len(client.uploads) == len(client.thumbnails) == 1


@pytest.mark.parametrize("still_processing", [True, False])
def test_unconfirmed_processing_leaves_retryable_thumbnail(tmp_path, brief, monkeypatch, still_processing):
    studio, project = completed_project(tmp_path, brief)
    client = ObservedYouTube(statuses=["processing"] * 3)
    delays = []
    monkeypatch.setattr("autonomous_studio.providers.youtube.sleep", delays.append)

    def broken(video_id):
        raise RuntimeError("DO_NOT_LOG_SECRET")

    if not still_processing:
        monkeypatch.setattr(client, "video_state", broken)
    result = YouTubePublisher(studio.repo, client).publish(project.id)
    assert result.status == "thumbnail_pending" and not result.thumbnail_set
    assert result.video_id == "private-video-1"
    assert ("still processing" in result.message) is still_processing
    assert delays == [60, 60]
    assert len(client.uploads) == 1 and not client.thumbnails
    records = diagnostic_records(studio.repo, project.id)
    failures = [r for r in records if r["event"] == "video_state_observation_failed"]
    assert len(failures) == (0 if still_processing else 3)
    assert "DO_NOT_LOG_SECRET" not in json.dumps(records)
    client.statuses = iter(["succeeded"])
    client.video_state = ObservedYouTube.video_state.__get__(client)
    assert YouTubePublisher(studio.repo, client).publish(project.id).status == "uploaded"
    assert len(client.uploads) == len(client.thumbnails) == 1


def test_thumbnail_failure_logs_structured_error_and_retry_preserves_video(tmp_path, brief):
    from googleapiclient.errors import HttpError
    from httplib2 import Response

    studio, project = completed_project(tmp_path, brief)
    error = HttpError(Response({"status": "403"}), json.dumps({"error": {
        "message": "DO_NOT_LOG_SECRET", "errors": [{"reason": "forbidden"}]
    }}).encode(), uri="https://example.test/?token=DO_NOT_LOG_SECRET")
    client = ObservedYouTube(thumbnail_error=error)
    publisher = YouTubePublisher(studio.repo, client)
    assert publisher.publish(project.id).status == "uploaded_thumbnail_failed"
    records = diagnostic_records(studio.repo, project.id)
    failure = next(r for r in records if r["event"] == "thumbnail_request_failed")
    assert failure["error"] == {"type": "HttpError", "http_status": 403,
                                "reasons": ["forbidden"]}
    assert "DO_NOT_LOG_SECRET" not in json.dumps(records)
    client.thumbnail_error = None
    assert publisher.publish(project.id).status == "uploaded"
    assert len(client.uploads) == 1 and len(client.thumbnails) == 2
    assert any(r.get("action") == "thumbnail_only" for r in diagnostic_records(studio.repo, project.id))


def test_google_processing_readback_is_a_read_only_videos_list(monkeypatch):
    calls = []

    class Service:
        def videos(self):
            return self

        def list(self, **kwargs):
            calls.append(kwargs)
            return self

        def execute(self):
            return {"items": []}

    client = GoogleYouTubeClient()
    monkeypatch.setattr(client, "_service", lambda: Service())
    assert client.video_state("video-123") == {"items": []}
    assert calls == [{"part": "snippet,status,processingDetails,contentDetails",
                      "id": "video-123", "maxResults": 1}]


def test_diagnostic_lock_contention_does_not_break_upload(tmp_path, brief, monkeypatch):
    from types import SimpleNamespace

    studio, project = completed_project(tmp_path, brief)
    publisher = YouTubePublisher(studio.repo, FakeYouTube())

    def busy(*args):
        raise RuntimeError("project is busy in another process; retry later")

    monkeypatch.setattr(studio.repo, "lock", busy)
    publisher._diagnostic(project.id, SimpleNamespace(project_version=1, id="test"), "test")
