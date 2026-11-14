# YouTube thumbnail upload diagnostics

Added 2026-11-12. This is an observation-only change: upload ordering, private visibility, approval gates, existing idempotency, and thumbnail-only retry behaviour are retained. No existing video is uploaded again or modified by deployment.

## Where to look

After the next upload command, open `youtube-upload-diagnostics.jsonl` in that project's root. Each line is one JSON event with a UTC timestamp, project/version and upload ID. The file appends across explicit attempts. The existing `youtube-upload.json` remains the durable upload result.

The log records:

- The thumbnail artifact selected by the publication package, its original artifact path and SHA-256; the actual root upload file's SHA-256, bytes and image dimensions; recorded publication approvals; video hash and target channel ID.
- Video upload start and return times, elapsed duration and resulting video ID; requested privacy/schedule values, if present.
- One `videos.list` observation immediately before and after a successful `thumbnails.set` request. These include processing status, upload status, privacy/schedule, thumbnail availability, `contentDetails.hasCustomThumbnail` and returned thumbnail URLs, including `shortsAspectRatio` when available.
- Thumbnail request time, target video ID, exact local file hash/size, elapsed duration, returned thumbnail URLs/dimensions and response etag. Failures record exception type, HTTP status and structured API error reasons.
- An already-uploaded skip or thumbnail-only attempt, so a no-op is distinguishable from a new thumbnail request.

Request headers, credentials, full error messages and unrelated video descriptions are not logged. Diagnostic readback failures are recorded without failing or retrying the upload. Log-write failures produce a static warning without changing the upload result.

## Interpreting a mismatch

1. Compare the selected artifact ID/hash with the file hash at `thumbnail_request_started`. Existing package validation requires the root file to match the publication selection.
2. Confirm `video_upload_returned.video_id` matches the thumbnail target and the video being inspected in Studio.
3. Check `processingStatus` immediately before the thumbnail call. Upload acceptance is distinct from processing completion.
4. Compare the returned thumbnail data with the immediate readback, including the Shorts portrait variant. An immediate readback is a snapshot, not a propagation guarantee or visual comparison; a success response alone is not proof of the final Studio image.
5. If there is still a mismatch, provide the project ID and note the time/Studio surface where it was observed. Preserve the log and local selected image for later inspection. There is no automatic retry, delayed poll, remote-image download or visual similarity check in this change.

The real client adds two read-only Data API requests per successful thumbnail attempt (one before and one after). A failed thumbnail request has only the pre-request observation. No new model requests are added.

## Relevant API requirement

YouTube documents that a Short's thumbnail should be set only after `processingDetails.processingStatus` is `succeeded`; an earlier request might not apply. The existing upload code calls `thumbnails.set` after receiving the video ID, without waiting for that processing state. These logs will expose whether that condition occurs on the next upload. Changing sequencing is intentionally deferred.

- [thumbnails.set](https://developers.google.com/youtube/data/reference/rest/v3/thumbnails/set)
- [Video processing and custom-thumbnail fields](https://developers.google.com/youtube/data/reference/rest/v3/videos)
- [Shorts thumbnail variants](https://developers.google.com/youtube/data/reference/rest/v3/thumbnails)
