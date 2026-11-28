# Autonomous Studio

A local-first, human-reviewed video-production agent for documentary Shorts and
horizontal long-form videos. Supply a topic through Telegram or the CLI; the
studio develops the story, plans visuals, prepares narration and media, renders
a review video, and assembles a publication package. A new topic is project data,
not a new renderer or a new agent implementation.

Published examples are available on [CryoKnowledge](https://www.youtube.com/@CryoKnowledge).

This is an actively developed production tool, not an unattended publishing
service. Human approval gates, technical checks, rights records and durable
checkpoints are central to its design. Bugs and editorial limitations remain.

**Building a different video bot?** Start with the detailed
[video-production agent architecture handoff](docs/video-production-agent-architecture-handoff.md).
It separates reusable infrastructure from documentary-specific creative choices
and proposes a starting architecture for comedy and stick-figure animation.
Comedy production is not implemented here yet.

## Supported formats

| Format | Current behavior |
| --- | --- |
| Full Shorts | 1080×1920 vertical video, narration-led imagery and designed shots, music and optional burned-in captions. A 60-second editorial target can expand to 90 seconds automatically; longer results require runtime review, within the configured format limit. |
| Long-form | 1920×1080 horizontal video, approved story direction, whole-story script, speech-first visual beats, mixed imagery and semantic designed scenes. New projects start with a soft 210-second target and a 600-second expansion ceiling in their project policy. |
| Local prototypes | Deterministic mock providers and YAML-driven examples for offline development. Mock narration is timing tones, not intelligible speech. |

These are application policies, not recommendations about YouTube video length.
Existing projects retain their saved policies and model choices.

## Workflow

```text
Topic / brief → research and story → approved script and visual decisions
  → voice + media + motion → render and technical QA → human video review
  → publication package and separate clearance → explicit private upload
```

### Shorts

`/full <topic>` researches and writes one continuous story, then plans typed shots.
Speech is synthesized and measured before script approval. The script review
locks narration and prepared recordings. Visual assets are acquired after
approval; audio mixing and rendering lead to prototype approval, followed by a
separate publication review.

The publication review includes recommended YouTube video tags alongside
the title and description. Revise them with `tags:` and a comma-separated list.
The upload command sends the approved tags as video metadata. Description
hashtags are edited independently.

When enabled, Shorts captions display up to four words on one line in bold.
The renderer caches Whisper word timestamps from the prepared narration and
highlights the active word in gold. Phrases with uncertain timing still appear
without highlighting. On Windows the renderer uses Segoe UI Bold when available.

The Shorts asset planner prefers relevant image backgrounds behind supported
code overlays, including for subject context and visual continuity. Standalone
graphics remain available when imagery would distract, mislead or crowd the
explanation, with the reason recorded in the visual rationale. Related shots can
reuse an image within the existing budget; readability uses the existing contrast
checks.

`/topic <topic>` is the faster prototype path, without the same full-production
script gate. Local YAML workflows retain their staged story/hero approvals;
those are not the default Telegram workflow.

### Long-form

`/longform <topic>` proposes research questions, gathers evidence and presents a
story direction: viewing approach, audience promise, opening, progression and
resolution. Structure approval leads to one request writing the complete story,
followed by continuity/editorial checks and script approval. Research provides
supported material rather than a checklist of claims to narrate. Sections and
speech blocks remain for production; TTS is still block-based. Chapter and beat
counts follow the story: there is no universal five-chapter or 35-beat quota.
When burned-in captions are enabled, the landscape renderer shows up to eight
words on one bold line and highlights the active word using the saved narration
timings. A phrase stays visible without highlighting if its timing is uncertain.
The direction writer receives concise guidance on transformation, investigation,
person/pursuit, consequence and explanation approaches. It can combine them or
choose another suitable approach; these are editorial possibilities, not fixed
templates. Research supports the assertions the writer chooses to make rather
than prescribing essential claims for every chapter. The complete-script audit
checks factual meaning and the approved progression; editorial concerns are
surfaced for human review. Explicitly locked opening wording is preserved.

The whole-story writer has a separate `STUDIO_LONGFORM_SCRIPT_MAX_OUTPUT_TOKENS`
allowance (default 20,000, including reasoning tokens). Chapter timings are
allocated in whole video frames, with deterministic remainder distribution, so
their visual beats fit the same timeline. Saved approved projects retain their writing contract;
new topics and fresh treatment/research replans use the new default. See the
[whole-story writing plan](docs/long-form-whole-story-writing-plan.md).

The visual planner first partitions approved speech, then chooses image-led or
designed scenes. For designed scenes it selects a registered family/treatment,
visible copy, graphic intent and spoken anchors. The registry currently has
20 families and 46 treatments; eligibility depends on available inputs.

Visual-plan approval starts production: measured speech, media, alignment,
illustration resolution, scene compilation and chapter rendering. The semantic
stage fills asset/composition details within approved visual contracts; it is not
a second scriptwriter. Chapters are assembled into one review MP4. Approval of
that video starts a separate publication review.

New long-form projects stop on the first invalid creative draft by default;
repair allowances are stored per project and stage. A retry resumes eligible
provider work or cached checkpoints; it does not make an invalid draft valid.
Spoken audience invitations such as comments, like, share and subscribe do not
need scientific claim IDs. Their motion validation is distinguished from factual
scenes using the approved closing treatment.

## Main capabilities

- SQLite state, ordered events, versioned artifacts, hashes, project locks and
  request journals support restart/resume without conversation history.
- Replaceable research, writing, image, TTS, rendering and HITL adapters; offline
  mocks for development and provider tests.
- Gemini 3.8 Flash TTS/Aoede by default for new live projects; OpenAI remains an
  option. `/ttsprovider` and validated `/geminivoice` preferences apply to both
  formats' future projects, not existing recordings. Long-form writing supplies
  selective block performance notes with the complete script.
- Generated images, rights-compatible Commons photographs, code-rendered graphics,
  an SVG catalog and generated diagram cutouts.
  `/authenticmedia no` skips archival scene-media planning and acquisition for
  future Shorts and long-form projects, using generated images within the normal
  budget. Written research sources and local diagram/branding assets remain available.
- Speech-aware motion: Shorts use estimated word positions within measured audio;
  long-form uses transcribed word timestamps. These are different implementations.
- Music selection by mood first, trim/gain/fades/delays, narration ducking,
  normalization and clipping checks through a dedicated FFmpeg service.
- Typography safe areas, wrapping, conditional contrast treatment and render QA.
  `qualitative_comparison` card labels are vertically centered as complete text
  blocks, including wrapped lines. `metric_pair` values retain single-line
  centering and top alignment for wrapped copy.
- New live long-form projects use deterministic visual variety within four
  existing treatments. Layouts are checked for fit and subtitle clearance, rotated
  across chapters and saved for repeatable rendering. See
  [presentation variants](docs/longform-presentation-variants.md).
- Separate title, description, thumbnail, source/rights manifests, release status
  and usage/cost records.

Research grounds factual content without requiring claim-by-claim narration.
Written sources do not by themselves justify document-themed scenes: visual
treatments follow what the narration communicates. Editorial quality, rights,
identity/context and pronunciation still require human review.

## Setup

Install Git and Python 3.12, then clone or download this repository. From its
folder, run **one setup command**

```powershell
# Windows
py -3.12 bootstrap.py
```

```sh
# macOS / Linux
python3.12 bootstrap.py
```

Setup creates `.venv`, installs the application and dependencies, creates `.env`
from the example when missing, prepares local folders, and checks FFmpeg features,
SVG rendering, the catalog, caption font and logo. It finishes with a checklist
of configuration still needed and the worker command. Re-running setup preserves
your existing `.env`. Downloads require an internet connection.

The remaining manual steps are

1. Fill the API keys and Telegram IDs in `.env`. Review model access and budgets.
2. Import your music library using the instructions below, or copy an existing
   `music/` directory including its catalog, assets and license evidence.
3. Start the worker using the command printed by setup. Complete YouTube consent
   before using uploads.

To repeat just the local checks, run `py -3.12 bootstrap.py --check` on Windows
or `python3.12 bootstrap.py --check` on macOS/Linux. These checks make no paid
provider requests and do not start the worker. A missing credential or music
library appears as an operator action. A failed local rendering prerequisite
returns an error. Account access is verified when you run your first topic.

Windows is the exercised production platform. The installer handles both Windows
and POSIX paths; end-to-end macOS/Linux production still requires verification.

<details>
<summary>Detailed configuration, manual installation and platform notes</summary>

### Installation scope and platform readiness

The studio is a Python application. Its existing installation command is
`python -m pip install -e .`, which installs the application, its Python
dependencies and the `studio` command. Node.js and npm are unnecessary for the
production Shorts/long-form pipeline. Some standalone design experiments use
other tools and have their own requirements.

Windows with Python 3.12 is the exercised production environment. macOS and Linux
have plausible installation paths through the same Python package, bundled
assets and platform-aware file locks, but their complete production pipelines
have **not been verified by this setup review**. Run the local checks below and
one new project through review before treating a new platform as ready.

| Area | Windows | macOS | Linux |
| --- | --- | --- | --- |
| Python | Use 64-bit Python 3.12 with the `py` launcher | Use native Python 3.12 for the Mac's architecture | Use Python 3.12 with the distribution's venv support |
| Application | Editable pip installation from the checkout | Same installation | Same installation |
| FFmpeg | Existing executable, explicit path, or packaged fallback | Same selection logic | Same selection logic |
| Caption font | Segoe UI Bold when available | Bundled Barlow Condensed Bold fallback | Bundled Barlow Condensed Bold fallback |
| Worker | Foreground CLI; optional existing Windows launcher | Foreground CLI; optional future launchd service | Foreground CLI; optional future systemd service |
| Platform validation | Production use and local checks | Still requires testing on a Mac | Still requires testing on Linux |

Use an **editable checkout** for now. In particular, the semantic SVG resolver
derives catalog paths from the repository's `src/` layout. A standalone wheel
installation needs a resource-path review before it can be advertised as
equivalent. Keep the checkout on a writable local disk and run commands from its
root. `.env`, relative music paths and default OAuth paths are resolved from the
working directory.

Use the documented `projects/live` location initially. The semantic asset resolver
also locates some generated illustrations under the checkout's `projects/live`
tree; an arbitrary external project root needs additional path validation.
FFmpeg rendering uses CPU encoding in the current configuration. A dedicated
GPU is unnecessary for the documented path. Allow free disk for downloaded
media, generated illustrations, narration, intermediate chapter videos and final
exports. Capacity depends on project length and how many revisions you retain;
the repository has no enforced RAM/disk minimum or automatic retention policy.

### 1. Install the prerequisites and clone

Install Git and Python 3.12 for your operating system. On Linux, ensure that the
matching Python venv package is installed. Use native Python and native packages
on Apple Silicon. Verify `git --version` and the Python version before continuing.
The package allows Python 3.12 and newer, but 3.12 is the baseline for these
instructions. A compiler/Rust toolchain is needed only if a native dependency
cannot obtain a compatible prebuilt wheel.

```text
git clone https://github.com/nayakswadesh/autonomousvideo.git
cd autonomousvideo
```

Create a fresh environment on the destination machine. Virtual environments
contain platform-specific executables and paths.

Windows PowerShell, from the checkout root

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e .
if (!(Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\studio.exe --help
.\.venv\Scripts\studio.exe doctor
```

macOS or Linux, from the checkout root

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e .
test -f .env || cp .env.example .env
.venv/bin/studio --help
.venv/bin/studio doctor
```

For development and pytest, install `-e ".[dev]"` instead of `-e .`.
`pyproject.toml` defines the dependencies. `requirements-lock.txt` is a snapshot
of a known Windows development environment, with an editable local entry. It is
not a complete, cross-platform, reproducible production lock. The standard
installation above resolves compatible versions on the target machine.

### 2. Verify rendering prerequisites

FFmpeg selection is `STUDIO_FFMPEG`, then `ffmpeg` on `PATH`, then the executable
provided by `imageio-ffmpeg`. The Python dependency supplies binaries for common
platforms, subject to its available wheels. A separate `ffprobe` is unnecessary
for the studio's own inspection path. Pillow composes images and `resvg_py`
rasterizes SVGs. Their Python packages include native components.

The selected FFmpeg build must support H.264 through `libx264`, AAC, the audio
filters used for mixing/loudness, and the `subtitles` filter for burned-in
long-form captions. Installing a binary successfully does not establish all of
these capabilities. `studio doctor` currently checks that FFmpeg runs; its
"Mock pipeline ready" message does not validate credentials, music, captions,
OAuth or the entire rendering pipeline. If a required feature is missing,
install a suitable FFmpeg build and set its absolute path through
`STUDIO_FFMPEG` in the launching process's environment. This renderer reads that
variable directly, so setting it only in `.env` is insufficient for every entry
point, including `studio doctor`.

An offline rendering check, from the checkout root

```powershell
# Windows
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe scripts/smoke_demo.py
```

```sh
# macOS / Linux
.venv/bin/python -m pip check
.venv/bin/python scripts/smoke_demo.py
```

The demo creates a new project under `projects/demo`, simulates its approvals and
renders with mock audio. Inspect the resulting MP4. It checks basic local
production without paid calls. It does not exercise Gemini, YouTube, live
research, or every landscape/caption treatment. Repository fonts, SVGs, maps and
the current channel logo are already supplied. Caption metrics can differ when
the OS uses the bundled font instead of Segoe UI, so inspect wrapped text and
highlighting on the destination platform. For another channel, review the
bundled `src/autonomous_studio/assets/branding/channel-logo.png` before production.

### 3. Complete operator configuration

Fill the ignored `.env` locally:

- `OPENAI_API_KEY` enables research, writing, planning, images and transcription.
- `GEMINI_API_KEY` enables the default Gemini narration provider.
- `TELEGRAM_BOT_TOKEN` is the bot credential obtained from Telegram's BotFather.
- `TELEGRAM_CHAT_ID` is the numeric destination chat ID.
- `TELEGRAM_ALLOWED_USER_IDS` contains comma-separated numeric operator user IDs.
  Start a conversation with the bot so it can send review messages to you.
- Review the `STUDIO_*_MODEL`, TTS provider/voice, image budget and music catalog
  entries in `.env.example` against your provider accounts and spending choices.
  Model IDs describe this deployment and may require account-specific access.

The local `.env` loader runs in the live configuration paths and loads recognized
keys. Exported process variables take precedence. It reads the file in the
current working directory and does not provide shell expansion or a full dotenv
language. Use literal values. Restart the worker after configuration changes.
Saved Telegram preferences in the project database can override environment
defaults for new projects. Check `/settings` after starting the bot.

Outbound HTTPS is required for the configured OpenAI, Gemini, Telegram and
YouTube endpoints, and for public research/media sources used by the project.
Telegram uses long polling, so a public inbound endpoint is unnecessary. Local
YouTube authorization temporarily needs a browser and a localhost callback.
On a remote/headless host, plan a supported desktop/localhost authorization
arrangement first; the current command is a desktop OAuth flow.

Never put credentials in a brief or commit `.env`, `secrets/`, OAuth tokens or
provider caches. `.env.example` intentionally contains blank credential fields.

### Local music library

Download permitted music from YouTube Studio's Audio Library into `music/inbox/`.
Record exact title, artist, genre, mood and license/attribution evidence in a batch
YAML manifest, then import it:

```powershell
.\.venv\Scripts\studio.exe music-import-batch music/inbox/tracks.yaml
```

Import creates the local catalog and assets. Selection prioritizes mood, energy,
tempo and usable duration; track reuse is expected. Downloaded music, operator
catalogs and historical example MP3s are excluded from the source repository.
Mock demos generate their own audio. See the importer CLI help and the
[historical music setup notes](docs/history/readme-before-2026-10-21.md) for details.

On macOS/Linux the same import command is
`.venv/bin/studio music-import-batch music/inbox/tracks.yaml`.
The manifest's `file` paths are relative to its own directory. A minimal manifest
for an actual track whose downloaded license requires no attribution is

```yaml
schema_version: 1
tracks:
  - file: downloaded-track.mp3
    title: Exact title from Audio Library
    artist: Exact artist from Audio Library
    genre: Ambient
    moods: [Calm]
    license_type: standard
    energy: low
```

Use `creative_commons` and an `attribution` field containing the exact required
credit when applicable. The importer accepts MP3/M4A/WAV audio-only tracks of at
least 60 seconds and stores audio plus license evidence under `music/assets/`.
`STUDIO_MUSIC_CATALOG` defaults to `music/youtube-audio-library.yaml`.
Alternatively, transfer the existing **whole** `music/` directory, including the
catalog, assets and license records. Its imported asset paths are relative to
the catalog, so they can move together. Audio acquisition and license selection
remain operator tasks.

### 4. Optional YouTube setup

Rendering and Telegram review can be used before configuring upload. To upload,
configure a Google Cloud project with YouTube Data API access, the consent
screen and any required test users. Enable YouTube Analytics API access if
collecting analytics. Create an OAuth **Desktop app** client, download its JSON
and store it privately as `secrets/youtube-oauth-client.json`. The current
authorization command requests upload, channel-read and analytics-read scopes.
See Google's [Python upload guide](https://developers.google.com/youtube/v3/guides/uploading_a_video)
and [Analytics authorization guide](https://developers.google.com/youtube/analytics/guides/authorization).

From the checkout root, authorize the intended channel

```powershell
.\.venv\Scripts\studio.exe --root projects/live youtube-auth https://www.youtube.com/@YOUR_CHANNEL
```

```sh
.venv/bin/studio --root projects/live youtube-auth https://www.youtube.com/@YOUR_CHANNEL
```

The command writes private token and confirmed-channel files in `secrets/`.
Use your own channel handle. Custom paths are supported through
`YOUTUBE_OAUTH_CLIENT`, `YOUTUBE_OAUTH_TOKEN` and `YOUTUBE_CHANNEL_PROFILE`.
On another machine, the desktop client configuration can be transferred
privately and consent completed again. A copied token may still need renewed
consent. Review the selected channel before an explicit `/uploadyoutube`.

### 5. Start the worker and confirm readiness

Run one foreground worker from the checkout root

```powershell
.\.venv\Scripts\studio.exe --root projects/live worker
```

```sh
.venv/bin/studio --root projects/live worker
```

Send `/settings` in Telegram, confirm preferences, then run a new topic through
the normal approval gates. Start with one project to verify research, narration,
media, caption layout, review delivery and publication output on that machine.
Upload remains an explicit operation after publication approval. Readiness can
be recorded with this checklist

| Item | Installation handles | Operator still completes |
| --- | --- | --- |
| Application and Python dependencies | pip installs package and CLI | Install Python/Git, choose checkout and create venv |
| Visual resources | Fonts, maps, SVG catalog and current logo come with source | Review branding and platform font differences |
| FFmpeg | Dependency offers a fallback binary on supported platforms | Verify encoding/audio/subtitle capabilities |
| Local configuration | Copy command creates `.env` if missing | Fill credentials, IDs, models and budgets |
| Music | Importer copies/probes tracks and records license metadata | Download or transfer tracks and their evidence |
| State and artifacts | Created when the application runs | Choose root, maintain backups and sufficient free disk |
| YouTube | Existing command saves OAuth/channel records | Cloud setup, consent and channel verification |
| Worker | CLI polls Telegram and resumes eligible work | Start it, keep machine awake and verify review delivery |
| Background startup | Existing Windows launcher is optional | Configure a platform service if desired |

`bootstrap.py` automates the fresh environment/install/configuration scaffold and
prints a readiness checklist. Its `--check` option checks the existing environment
without reinstalling dependencies. Credentials, music acquisition, consent and
starting the worker remain operator actions. The lower-level `studio doctor`
command retains its limited FFmpeg check.

For automatic startup, use Windows Task Scheduler, macOS launchd or Linux
systemd with an absolute venv executable, an absolute project root, and the
checkout as the working directory. Configure logs and appropriate restart
behavior. Such service definitions are not currently supplied cross-platform.
The Windows `.exe` launcher and its PowerShell build script are Windows-specific.
Avoid sleep during production. Stop the old bot worker before starting it on
another machine; the filesystem lock protects only processes sharing that
project root, not two independent copies on different hosts.

### Moving existing projects to another machine

A fresh checkout starts without production data. These directories are ignored
by Git, so cloning cannot restore an existing studio. To transfer production
history, stop the worker and other writers at a durable checkpoint, back up the
source, then copy the following privately

| Data | Transfer requirement |
| --- | --- |
| `projects/live/` or your configured root | Whole root, including `studio.sqlite3`, project folders, artifacts, caches and any SQLite WAL/SHM sidecars present |
| `youtube-analytics.sqlite3` and related files | Included in the root when analytics history exists |
| `music/` | Catalog, audio and license evidence together |
| `.env` | Recreate or transfer privately and update machine-specific paths |
| `secrets/` | Transfer privately or reauthorize, then confirm the intended channel |
| Custom briefs/assets outside those roots | Transfer separately and inspect their referenced paths |

SQLite is authoritative. Copying only `<project-id>/project.json` or finished
MP4s cannot resume production or preserve upload receipts. Copy the quiescent
root as one set, including sidecars; a consistent database backup is necessary
if writers cannot be stopped. Keep the old machine stopped during cutover.
Preserve runtime preferences and upload receipts to retain settings and duplicate
upload protection. Existing Telegram controls can still reference that saved
state when the same bot/root is restored.

Artifact paths within a project and imported music asset paths are relative.
Some project policies and provider/cache inputs retain **absolute** paths,
including the music catalog saved at creation. Changing `.env` fixes future
project defaults, but does not rewrite these saved fields. A move to a different
Windows path, or across Windows/macOS/Linux, therefore needs a per-project path
audit before resuming old work. There is no general relocation command today.
Start new projects on the destination if historical continuation is unnecessary.
Recreate `.venv` and Windows launchers rather than copying their executables.

Before calling an OS portable production-ready, verify installation on that OS,
SVG rasterization, a Shorts render, a landscape render with subtitles, Unicode
text, music mixing, project restart/locking, Telegram approvals and an explicitly
authorized private upload. This repository currently has no Windows/macOS/Linux
CI matrix proving that complete set. Dependency maintainers document their
[FFmpeg binary distribution](https://github.com/imageio/imageio-ffmpeg#installation)
and [resvg wheel availability](https://pypi.org/project/resvg-py/#files).

</details>

## Running

```powershell
# Offline demo: no API keys or paid calls.
.\.venv\Scripts\python.exe scripts/smoke_demo.py

# Local mock workflow.
.\.venv\Scripts\studio.exe --root projects/demo create examples/earthquake-countdown.yaml
.\.venv\Scripts\studio.exe --root projects/demo run <project-id>
.\.venv\Scripts\studio.exe --root projects/demo approve <project-id> story

# One Telegram worker for the live project root.
.\.venv\Scripts\studio.exe --root projects/live worker
```

Use the same root when resuming. Start only one polling worker per bot; the worker
also takes an OS lock to prevent duplicates. Restart after code/environment
changes, without interrupting active production.

### Telegram interface

| Command | Purpose |
| --- | --- |
| `/full [rank-count] <topic>` | Full Short; explicit count only for an intended countdown. |
| `/topic <topic>` | Short prototype. |
| `/longform <topic>` | Story direction, whole-story writing and horizontal video production. |
| `/settings` | Show future-project preferences. |
| `/ttsprovider [gemini\|openai\|reset]` | Shared future-project TTS provider; `/longformtts` remains an alias. |
| `/geminivoice [name\|reset]` | Show supported prebuilt voices or set one for future Gemini narration in both formats; invalid names are rejected before saving. |
| `/authenticmedia [yes\|no\|reset]` | Allow authentic scene images or use generated images only, for both future formats. |
| `/imagebudget [1–18\|reset]` | Shorts generation budget. |
| `/longformimagebudget [4–30\|reset]` | Long-form generation budget; default 30. |
| `/closedcaption [yes\|no]` | Optional burned-in captions; `/closed-caption` is an alias. |
| `/status <project-id>` | Durable project status. |
| `/revise <project-id> <version> <feedback>` | Version-bound creative feedback. |
| `/retry <project-id>` | Resume an eligible failed stage, not repair an invalid draft automatically. |
| `/repair <project-id> <version>` | Existing bounded narration-timing repair path. |
| `/uploadyoutube <project-id>` | Upload a completed, cleared Short or long-form video privately. Check processing up to three times, 60 seconds apart, before uploading the thumbnail. Repeat the command to resume a pending thumbnail on the same video. `/uploadyoutubeshorts` is a compatibility alias. |
| `/refreshyoutubeauth` | Refresh saved access token and verify channel; revoked grants need local consent. |
| `/analytics <project-id>` | Collect and summarize read-only YouTube performance data. |
| `/analyticsstatus` | Show the latest analytics collection attempt. |

Approvals use review buttons or CLI commands and bind to a project, gate, version
and artifact set. Old buttons cannot approve newly revised material.

## Outputs and private YouTube upload

Projects live under `projects/live/<project-id>/`, with versioned artifacts,
provider caches, separately saved images and review material. Once video and
publication clearance are approved, stable root exports include:

```text
final-video.mp4
youtube-title.txt
youtube-description.txt
youtube-metadata.json
selected-thumbnail.png
release-status.json
usage-report.json
```

Source/rights manifests remain traceable artifacts. Pending packages do not
overwrite the last cleared release. Oversized long-form reviews are copied
unchanged to the project root for manual review instead of being compressed to
fit Telegram's limit.

Authorize desktop OAuth for the intended channel before uploading:

```powershell
.\.venv\Scripts\studio.exe --root projects/live youtube-auth https://www.youtube.com/@YOUR_CHANNEL
.\.venv\Scripts\studio.exe --root projects/live upload-youtube-short <project-id>
```

## YouTube analytics feedback loop

The studio can collect owner analytics without changing any approved project or uploaded video.
It stores time-series data in `projects/live/youtube-analytics.sqlite3` and writes the latest
human-readable report into each measured project root. Collection works from Telegram, the CLI,
or Windows Task Scheduler; the Telegram worker does not need to remain running. Setup, commands,
metric boundaries, and the scheduler entry point are documented in
[docs/youtube-analytics-feedback-loop.md](docs/youtube-analytics-feedback-loop.md).

The uploader checks channel identity and package hashes, sends the finalized
publication-selected thumbnail and writes a receipt. It requests private
visibility, not-made-for-kids, the saved narration language (English by default),
no paid promotion and synthetic-media disclosure. It never makes a video public.
Thumbnail failures can retry only the thumbnail; uncertain video uploads are not
automatically replayed. See [upload details](docs/youtube-upload-defaults.md).
The actual appearance of a thumbnail in YouTube Studio still needs verification:
API success does not prove visual agreement or processing completion. Root-level
`youtube-upload-diagnostics.jsonl` records the selected file/hash, request results
and processing/thumbnail readbacks. See [thumbnail diagnostics](docs/youtube-thumbnail-upload-diagnostics.md).
The historical command name is not a promise of a separate long-form upload UI;
use the completed-package operations exposed by the current build.

## Repository map

```text
src/autonomous_studio/
  domain/       Project, approval, timing, motion and scene contracts
  workflow/     Durable coordination, script locks, scene compilation, publication
  providers/    Live/mocked research, writing, media, voice and upload adapters
  storage/      SQLite, events, hashes, immutable artifacts and locks
  rendering/    Shorts editorial layouts, long-form visual families and FFmpeg
  audio/        Timing, alignment and mixing
  hitl/         Telegram/local reviews, commands and polling worker
  cli/          Typer operator interface
examples/       Topic fixtures and declarative design studies
tests/          Offline contracts, provider fixtures and real-render regressions
tools/          Design studies, SVG importers and launcher source
scripts/        Demos, diagnostics, previews and targeted operator repairs
docs/           Architecture handoff, operating notes and dated development history
```

Start with the [architecture handoff](docs/video-production-agent-architecture-handoff.md),
[visual registry](docs/visual-family-registry.md),
[TTS settings](docs/longform-gemini-tts.md) and
[recent Shorts notes](docs/shorts-card-cues-and-shared-tts.md).
Historical roadmaps may contain superseded behavior; code and saved project
policy win when they disagree. The previous README is preserved under `docs/history/`.

## Testing and maintenance

```powershell
New-Item -ItemType Directory -Force out/test-runs | Out-Null
.\.venv\Scripts\python.exe -m pytest tests/test_shorts_card_cues.py tests/test_gemini_tts.py tests/test_youtube.py -q --basetemp out/test-runs/readme-smoke
# Whole-story writing, frame timing and non-factual closing-scene contracts.
.\.venv\Scripts\python.exe -m pytest tests/test_whole_story_writing.py tests/test_whole_story_frame_timing.py tests/test_community_close_provenance.py -q --basetemp out/test-runs/whole-story
.\.venv\Scripts\python.exe -m pytest -q
```

The full suite includes actual FFmpeg rendering and takes time. Provider tests
use mocked HTTP, not live paid APIs. If Windows temp permissions interfere, use
a fresh dedicated `--basetemp`; pytest can delete its contents, so never select
a project/data directory as the test temp root.

Two historical visual-planner tests currently expose an unsupported
`propertyNames` schema in the legacy planner route; the full suite is not claimed
to be entirely green. Their names and the verified scope of the whole-story
changes are recorded in the [whole-story implementation notes](docs/long-form-whole-story-writing-plan.md).

On live failure, inspect the saved request/output and identify the upstream cause.
Fix topic-independent studio defects with regression tests before resuming;
preserve approved narration and successful media. Timeouts, moderation rejections,
bad drafts and uncertain uploads are different failures, not interchangeable
reasons for a blind retry. See [AGENTS.md](AGENTS.md).

## Boundaries and licenses

- No promise of viral reach, perfect factual accuracy, human performance,
  error-free visuals, complete archival coverage or automatic rights clearance.
- No automatic public publishing or analytics-driven global learning from feedback.
  Only explicitly persisted settings and project feedback influence later work.
- Budgets are ceilings, not spending targets. Cost stays unknown without reliable
  provider usage/rate information.
- Live caches/journals are not disposable temp files: they preserve evidence and
  prevent duplicate expenditure.

The GitHub repository's existing [CC0 license](LICENSE) is retained. Fonts, icons,
maps and other third-party assets retain their separate licenses/notices. CC0
does not override those terms or grant rights to all generated/acquired media.
