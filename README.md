# history-shorts

Generate short-form history videos (YouTube Shorts / TikTok / Reels) end to end:

1. **Script** — Claude (or any local OpenAI-compatible model) writes a punchy 45-60s narration, split into scenes.
2. **Narration** — free `edge-tts` voices speak each scene.
3. **Visuals** — public-domain images pulled from Wikimedia Commons (with a styled fallback card).
4. **Render** — ffmpeg adds a Ken Burns zoom, burns in captions, and outputs a vertical 1080x1920 MP4.

## Setup

Requires Python 3.10+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
cp .env.example .env   # then put your Anthropic API key in .env
```

`.env` is git-ignored. Never commit real keys.

**WSL note:** keep the virtualenv on the Linux filesystem (imports from `/mnt/c` are extremely slow):

```bash
export UV_PROJECT_ENVIRONMENT=$HOME/.venvs/history-shorts
uv sync
```

The included `run.sh` wrapper does this for you.

## Usage

```bash
./run.sh "The fall of the Berlin Wall"
./run.sh "The Rosetta Stone" --scenes 5 --voice en-US-GuyNeural --out output
./run.sh "The Rosetta Stone" --demo        # built-in sample script, no API call
```

Output lands in `output/<title-slug>/final.mp4`, alongside the script JSON, audio, images, and per-scene clips.

## Script backends

| `SCRIPT_BACKEND` | Needs | Notes |
| --- | --- | --- |
| `anthropic` (default) | `ANTHROPIC_API_KEY` + API credits | Uses `ANTHROPIC_MODEL` |
| `openai` | Any OpenAI-compatible server | Free with LM Studio (`http://127.0.0.1:1234/v1`) or Ollama (`http://127.0.0.1:11434/v1`) |

For a local backend, set in `.env`:

```
SCRIPT_BACKEND=openai
OPENAI_BASE_URL=http://127.0.0.1:1234/v1
OPENAI_MODEL=<model loaded in LM Studio / Ollama>
```

### Fully local (free) setup used on this machine

Ollama runs inside WSL (binary at `~/.local/ollama-dist/bin/ollama`, models in `~/models/*.gguf`):

- `qwen2.5-3b` — better scripts, ~1 token/s on a Ryzen 7 2700U (several minutes per script)
- `qwen2.5-1.5b` — faster, weaker writing; fine for quick tests

GGUFs were downloaded from Hugging Face (the Ollama registry CDN was slow here) and imported with `ollama create`. `run.sh` auto-starts Ollama when the local backend is configured; `scripts/start-ollama.sh` can also be run manually. To use LM Studio instead, point `OPENAI_BASE_URL` at its server port.

Note: the Anthropic API requires a positive credit balance (Messages API is not covered by Claude subscriptions). If you see `credit balance is too low`, add credits at platform.claude.com or switch to a local backend.

## Configuration

Set in `.env`:

| Variable | Default | Meaning |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | — | Your Anthropic key |
| `ANTHROPIC_MODEL` | `claude-sonnet-5-5` | Script-writing model |
| `TTS_VOICE` | `en-US-GuyNeural` | Any `edge-tts` voice |

List voices with `uv run edge-tts --list-voices`.

## Notes

- ffmpeg is provided by the `imageio-ffmpeg` wheel — no system install needed.
- Images come from Wikimedia Commons; verify licensing/attribution before publishing commercially.
- Narration uses Microsoft Edge's free TTS endpoint (network required).