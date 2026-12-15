# Content_Generator

**A research → write → edit agent for blogs, articles and social content.**

Give it a topic and it researches the web, drafts the piece, then runs a
senior-editor pass over it. It runs on **Claude Haiku 5.5**, **GPT-6 Luna**, or
both side by side, and works for any brand, or for no brand at all.

`Python` `Claude` `OpenAI` `Tavily` `SQLite`

## What you get

- **Three-stage pipeline** that produces a researched, edited draft instead of
  a single raw completion.
- **Two models, one brief.** Compare Claude and GPT on identical research.
- **Any brand.** Bring your own name, website, voice and an optional page to promote.
- **Seven content types**, from blog posts to landing page copy.
- **Full run history** with model, token counts and estimated cost.

## How it works

```
Topic ──► Research ──► Write ──► Edit ──► outputs/*.md + history DB
```

1. **Research.** The model runs its own tool loop: web search (Tavily),
   Wikipedia, full-page reading and today's date. It then writes a structured
   brief with facts, statistics, angles, audience questions, gaps and sources.
2. **Write.** A draft built from the brief, following rules for the content type.
3. **Edit.** A senior-editor pass that audits the draft against a checklist and
   rewrites it.

Social captions skip research and go straight to platform-native posts.

## Quick start

```bash
git clone https://github.com/Cognitive-Hamza/Content_Generator.git
cd Content_Generator

python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env    # add your keys
python main.py
```

| Key | Needed for |
|---|---|
| `ANTHROPIC_API_KEY` | Claude Haiku 5.5 (or run `ant auth login` instead) |
| `OPENAI_API_KEY` | GPT-6 Luna |
| `TAVILY_API_KEY` | Web search in the research stage (optional; Wikipedia and page fetching work without it) |

You only need the key for the model you plan to use.

## Usage

```bash
python main.py                              # interactive menus
python main.py --model gpt                  # skip the model menu
python main.py --model both               # compare both models
python main.py --history                    # recent generations
python main.py --get 12                     # print a saved generation
```

| Flag | Values | Purpose |
|---|---|---|
| `--model` | `claude`, `gpt`, `both` | Which model writes the content |
| `--brand` | `general` | Which brand profile to use (only needed once you add your own) |
| `--history` | | List recent generations |
| `--get ID` | | Print a saved generation |

### Models

| Option | Model ID | Price per 1M tokens (in / out) |
|---|---|---|
| Claude Haiku 5.5 | `claude-haiku-5-5` | $0.10 / $0.50 (prompts up to 100K tokens) |
| GPT-6 Luna | `gpt-6-luna` | $0.10 / $0.50 |

"Both" researches once and gives the same brief to each model, so the
comparison is about the writing. To move to a newer model later, set
`CLAUDE_MODEL` or `OPENAI_MODEL` in `.env`.

### Brand profiles

At run time you enter a brand name, website, voice notes and an optional page
to promote; press Enter to skip any of them. With no page given, the piece ends
with practical next steps and promotes nothing.

To give a brand its own fixed rules (banned phrases, approved CTAs, house
style), copy `brands/general.py`, change `KEY` and `NAME`, edit the prompts,
and register it in `brands/__init__.py`. A menu appears once there is more than
one profile.

### Content types

| Type | Notes |
|---|---|
| Blog Post | |
| Article | |
| Pillar Page | |
| LinkedIn Article | |
| Social Media Captions | LinkedIn, Instagram, X, Facebook, Threads. No research stage. |
| Email Newsletter | |
| Landing Page Copy | |

## Output

Every run is saved in two places:

- `outputs/` holds the finished piece as Markdown.
- `content_history.db` (created on first run, gitignored) is a SQLite log of each run with the model, token
  counts and estimated cost. Browse it with `--history` and `--get`.

## Project layout

```
main.py            CLI and pipeline
llm.py             Claude + GPT clients, the tool loop, usage and cost
tools.py           research tools (plain functions + JSON Schema)
brands/general.py  brand-neutral prompts (copy it to add your own profile)
db.py              SQLite history
```
