# Music Agent

Music Agent is a FastAPI-based music creation service that turns a rough song idea into a structured brief, lyrics, arrangement guidance, optional score export, and a render request for Suno-compatible music providers.

The current project is no longer just a one-shot `compose` wrapper. It now includes:

- a planning-first flow that confirms requirements before spending render budget
- a lyrics-first workflow where you can approve lyrics and render later
- revision, extension, and localized project iteration
- lead-sheet style MusicXML export
- graceful handling when the Suno status endpoint is temporarily unavailable

## What It Does

The system orchestrates two capability layers:

- `LLM provider`
  - understands the user idea
  - produces a structured song spec
  - writes lyric candidates
  - generates arrangement and score drafts
  - revises projects based on feedback
- `Music provider`
  - sends arrangement and lyric payloads to a Suno-compatible upstream
  - checks render status
  - extends tracks
  - returns audio artifacts when available

On top of that, FastAPI exposes both an API and a lightweight browser UI for planning, reviewing, and generating projects.

## Main Flows

### 1. Planning-first generation

Instead of immediately rendering audio, the UI and API can start with a low-cost planning step:

1. user gives a rough idea
2. `POST /v1/plan` returns a creative brief plus structured questions
3. user confirms options step by step
4. user adds any final constraints
5. only then does the system call `POST /v1/compose`

This keeps most iteration on the cheap side, before Suno render credits are consumed.

### 2. Lyrics-first, render-later flow

If the user wants to confirm lyrics before generating audio:

1. create a project in `lyrics_only` mode
2. review lyrics and arrangement
3. call `POST /v1/projects/{project_id}/render`
4. render the existing project later as `full_song` or `instrumental`

### 3. Project revision and continuation

Once a project exists, you can:

- revise the spec, lyrics, arrangement, and score
- extend a track from a chosen timestamp
- export lyrics as `.txt`
- export a reference lead sheet as `.musicxml`

## Current Features

- `plan` stage for requirement confirmation before render
- structured `SongSpec` generation
- multi-candidate lyric drafting
- arrangement prompt generation for Suno-compatible providers
- reference score generation as `ScoreDraft`
- MusicXML export endpoint
- delayed render entrypoint for lyrics-first projects
- project revision with preserved history
- track extension support
- mock providers for offline/demo use
- browser UI with step-by-step planning flow
- tolerant render-status polling when Suno upstream is temporarily unavailable

## Quick Start

### 1. Create and activate a virtual environment

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### 2. Install dependencies

```powershell
python -m pip install -e .[dev]
```

### 3. Configure environment variables

```powershell
Copy-Item .env.example .env
```

Then edit `.env` as needed.

### 4. Start the app

```powershell
music-agent serve --reload
```

App URLs:

- UI: [http://127.0.0.1:8000/](http://127.0.0.1:8000/)
- OpenAPI docs: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- Health check: [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)

## Environment Variables

Example `.env.example`:

```env
MUSIC_AGENT_USE_MOCKS=true
OPENAI_API_KEY=
OPENAI_MODEL=gpt-5.1
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_API_STYLE=auto
SUNO_API_KEY=
SUNO_BASE_URL=https://www.suno-api.io
SUNO_MODEL=suno-v5-5
SUNO_CALLBACK_URL=
SUNO_POLL_INTERVAL_SECONDS=5
SUNO_MAX_WAIT_SECONDS=180
```

Important notes:

- if `MUSIC_AGENT_USE_MOCKS=true`, the app uses mock LLM and mock music providers
- if either OpenAI or Suno keys are missing, the corresponding provider falls back to mock mode
- your current setup can also point `OPENAI_BASE_URL` at an OpenAI-compatible proxy

## Provider Behavior

### LLM provider

By default, the real LLM provider uses an OpenAI-compatible API and structured JSON generation.

It is responsible for:

- planning questions
- song spec generation
- lyric generation
- arrangement generation
- score draft generation
- revision passes

### Suno provider

By default, this repo targets `https://www.suno-api.io`.

It is responsible for:

- creating full-song or instrumental render jobs
- querying render status
- extending existing tracks

When the upstream status query is temporarily unavailable, the project now returns a recoverable `PENDING` state instead of crashing the whole request. This matters because render credits may already have been consumed even if status polling briefly fails.

## API Endpoints

### Planning and composition

- `GET /health`
- `POST /v1/plan`
- `POST /v1/compose`

### Project lifecycle

- `GET /v1/projects/{project_id}`
- `POST /v1/projects/{project_id}/render`
- `POST /v1/projects/{project_id}/revise`
- `POST /v1/projects/{project_id}/replace-section`
- `POST /v1/projects/{project_id}/extend`

### Render status and artifacts

- `GET /v1/renders/{task_id}`
- `GET /v1/renders/{task_id}/artifacts/{audio_id}/download`

### Export endpoints

- `GET /v1/projects/{project_id}/lyrics.txt`
- `GET /v1/projects/{project_id}/score.musicxml`

## Example Requests

### Request planning options

```bash
curl -X POST http://127.0.0.1:8000/v1/plan \
  -H "Content-Type: application/json" \
  -d '{
    "idea": "我想先确认需求，再做一首带希望感的中文流行歌，女声，钢琴为主。",
    "language_hint": "zh-CN",
    "references": ["Mandopop", "cinematic piano pop"]
  }'
```

### Compose immediately

```bash
curl -X POST http://127.0.0.1:8000/v1/compose \
  -H "Content-Type: application/json" \
  -d '{
    "idea": "做一首失恋但有希望感的中文流行歌，女声，钢琴加鼓点，副歌要抓耳。",
    "mode": "full_song",
    "language": "zh-CN",
    "render": true,
    "wait_for_render": false
  }'
```

### Lyrics first, render later

```bash
curl -X POST http://127.0.0.1:8000/v1/compose \
  -H "Content-Type: application/json" \
  -d '{
    "idea": "先给我一版中文歌词，确认后再出歌。",
    "mode": "lyrics_only",
    "render": false
  }'
```

Then later:

```bash
curl -X POST http://127.0.0.1:8000/v1/projects/<project_id>/render \
  -H "Content-Type: application/json" \
  -d '{
    "mode": "full_song",
    "wait_for_render": false
  }'
```

## Repository Layout

- `src/music_agent/agent.py`
  - core orchestration logic
- `src/music_agent/api.py`
  - FastAPI routes
- `src/music_agent/models.py`
  - request, response, and internal data models
- `src/music_agent/prompts.py`
  - system prompts for planning, lyrics, arrangement, revision, and score drafting
- `src/music_agent/providers/`
  - provider abstractions and concrete implementations
- `src/music_agent/score_export.py`
  - MusicXML rendering
- `src/music_agent/store.py`
  - in-memory project store
- `src/music_agent/web/`
  - browser UI
- `tests/`
  - automated tests for core flows and regressions

## Tests

The tests are still useful and should be kept.

They currently validate:

- planning flow responses
- compose and revise behavior
- lyrics-first then render-later flow
- score export generation
- audio download endpoint behavior
- OpenAI provider fallback logic
- Suno status-query degradation behavior when upstream returns temporary failures

Run them with:

```powershell
pytest
```

## Limitations

- project state is currently stored in memory, so it is lost after restart
- `replace-section` is available in the mock provider, but `suno-api.io` does not expose a documented equivalent endpoint
- render status still depends on the upstream provider being eventually available
- generated MusicXML is a reference lead sheet, not a precise transcription of rendered audio

## Suggested Next Steps

- replace the in-memory store with Redis or a database
- persist render history instead of only the latest render
- add authentication and multi-user project storage
- cache last-known render status to smooth over upstream polling outages
- add richer frontend motion and inline editing for planning answers
