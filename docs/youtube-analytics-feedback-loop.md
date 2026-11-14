# YouTube analytics feedback loop

Autonomous Studio stores read-only YouTube performance data separately from production workflow
state. Collection never revises a script, visual plan, publication package, or uploaded video.

## Authorization

Enable **YouTube Analytics API** in the Google Cloud project that owns the existing desktop OAuth
credential, then authorize this laptop again:

```powershell
.\.venv\Scripts\studio.exe youtube-auth https://www.youtube.com/@CryoKnowledge
```

The token requests upload, YouTube read-only, and `yt-analytics.readonly` access. Monetary analytics
are not requested.

## Collect and read

```powershell
# Every confirmed Studio upload
.\.venv\Scripts\studio.exe --root projects/live collect-youtube-analytics

# One project
.\.venv\Scripts\studio.exe --root projects/live collect-youtube-analytics 2e9783841fa7

# Rebuild a report from already stored data; no network request
.\.venv\Scripts\studio.exe --root projects/live youtube-analytics-report 2e9783841fa7

# Last collection attempt
.\.venv\Scripts\studio.exe --root projects/live youtube-analytics-status
```

Telegram provides `/analytics <project-id>` and `/analyticsstatus`. Collection runs in a separate
task, so the bot can continue receiving updates.

The database is `projects/live/youtube-analytics.sqlite3`. Each measured project receives
`youtube-analytics-latest.md` and `youtube-analytics-latest.json` in its root directory.

## Scheduled collection

`scripts/collect-youtube-analytics.cmd` is a noninteractive entry point for Windows Task Scheduler.
Configure it to run every three hours and enable **Run task as soon as possible after a scheduled
start is missed**. Choose **Do not start a new instance** if the prior task is still running. The
collector also owns a filesystem lock, so a Telegram request and scheduled run cannot overlap.

If the laptop is off or asleep, intraday snapshots are missed. The next successful run still
backfills daily owner analytics from YouTube.

## Stored data

- public cumulative counters at each collection time;
- daily owner metrics including engaged views, watch time, average duration and percentage;
- traffic-source totals;
- audience-retention points when YouTube makes them available;
- an immutable creative snapshot linking the metrics to the approved hook, scenes, TTS provider,
  captions, thumbnail hash, project version, and format;
- every collection attempt and partial-report warning.

The derived `engaged views / public views` percentage is labelled as a proxy. It is not presented
as YouTube Studio's exact **Stayed to watch** metric.
