# Content_Generator

A research → write → edit agent for long-form and social content. It runs on
**Claude Haiku 5.5** or **GPT-6 Luna**, or both side by side, and works for any
brand (or none) as well as the built-in Al Nafi Group profile.

## How it works

1. **Research.** The model runs its own tool loop: web search (Tavily),
   Wikipedia, full-page reading and today's date. It then writes a structured
   brief with facts, statistics, angles, audience questions, gaps and sources.
2. **Write.** A draft built from the brief, following rules for the content type.
3. **Edit.** A senior-editor pass that audits the draft against a checklist and
   rewrites it.

Social captions skip research and go straight to platform-native posts.

Every run is saved to `outputs/` and to `content_history.db`, with the model,
token counts and estimated cost.

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # add your keys
```

| Key | Needed for |
|---|---|
| `ANTHROPIC_API_KEY` | Claude Haiku 5.5 (or run `ant auth login` instead) |
| `OPENAI_API_KEY` | GPT-6 Luna |
| `TAVILY_API_KEY` | Web search in the research stage (optional) |

## Usage

```bash
python main.py                              # interactive menus
python main.py --model gpt                  # skip the model menu
python main.py --model both --brand general # compare both models
python main.py --history                    # recent generations
python main.py --get 12                     # print a saved generation
```

**Models**

| Option | Model ID | Price per 1M tokens (in / out) |
|---|---|---|
| Claude Haiku 5.5 | `claude-haiku-5-5` | $0.10 / $0.50 (prompts up to 100K tokens) |
| GPT-6 Luna | `gpt-6-luna` | $0.10 / $0.50 |

"Both" researches once and gives the same brief to each model, so the
comparison is about the writing. To move to a newer model later, set
`CLAUDE_MODEL` or `OPENAI_MODEL` in `.env`.

**Brand profiles**

- **General / your own brand.** You enter a brand name, website, voice notes and
  an optional page to promote. Adds Email Newsletter and Landing Page Copy.
- **Al Nafi Group.** The original brand rules and the full catalogue of 120+
  promotable pages across five sites.

**Content types:** Blog Post, Article, Pillar Page, LinkedIn Article, Social
Media Captions (LinkedIn, Instagram, X, Facebook; Threads in General), and in
the General profile, Email Newsletter and Landing Page Copy.

## Project layout

```
main.py           CLI and pipeline
llm.py            Claude + GPT clients, the tool loop, usage and cost
tools.py          research tools (plain functions + JSON Schema)
brands/general.py brand-neutral prompts
brands/alnafi.py  Al Nafi prompts and page catalogue
db.py             SQLite history
```
