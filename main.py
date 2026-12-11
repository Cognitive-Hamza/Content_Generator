"""Content Generation Agent v5.

Research -> write -> edit, with Claude Haiku 5.5 or GPT-6 Luna (or both,
side by side), for the Al Nafi Group or any other brand.

    python main.py                         interactive
    python main.py --model gpt             skip the model menu
    python main.py --model both --brand general
    python main.py --history               recent generations
    python main.py --get 12                print a saved generation
"""

import argparse
import os
import re
import sys
from datetime import datetime

from dotenv import load_dotenv

load_dotenv()  # before importing llm/tools: they read model IDs and keys from the env

import db as _db
from brands import BY_KEY, PROFILES
from llm import MODELS, ModelError, make_client
from tools import RESEARCH_TOOLS

TONES = {
    "1": "Professional",
    "2": "Conversational",
    "3": "Educational",
    "4": "Persuasive",
    "5": "Witty",
    "6": "Authoritative",
}

MODEL_MENU = {
    "1": ["claude"],
    "2": ["gpt"],
    "3": ["claude", "gpt"],
}

# Reasoning effort per stage: research gathers, writing and editing need depth.
EFFORT = {"research": "medium", "write": "high", "edit": "high", "social": "medium"}


# ══════════════════════════════════════════════════════════════════════════════
#  HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def slugify(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s_-]+", "-", text)
    return text[:50]


def save_output(topic: str, content: str, model_key: str) -> str:
    os.makedirs("outputs", exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"outputs/{slugify(topic)}_{model_key}_{timestamp}.md"
    with open(filename, "w", encoding="utf-8") as f:
        f.write(content)
    return filename


def ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    return input(f"  {prompt}{suffix}: ").strip() or default


def pick_key(title: str, options: dict, default: str) -> str:
    """Print a numbered menu and return the chosen key (default on bad input)."""
    print(f"\n  {title}:")
    for k, v in options.items():
        label = f"{v[0]}  ({v[1]})" if isinstance(v, tuple) else v
        marker = "  ← default" if k == default else ""
        print(f"    {k:>2}.  {label}{marker}")
    choice = ask("Choose", default).upper() if default.isalpha() else ask("Choose", default)
    return choice if choice in options else default


def pick(title: str, options: dict, default: str):
    return options[pick_key(title, options, default)]


def banner(text: str):
    print(f"\n{'─' * 64}\n  {text}\n{'─' * 64}")


def show_history():
    rows = _db.list_recent(15)
    if not rows:
        print("  (no previous generations)")
        return
    print(f"\n  {'ID':<5} {'Date':<20} {'Model':<18} {'Type':<22} Topic")
    print("  " + "-" * 100)
    for r in rows:
        print(f"  {r['id']:<5} {r['created_at']:<20} {(r['model'] or '-'):<18} "
              f"{r['content_type']:<22} {r['topic']}")


def show_generation(row_id: int):
    row = _db.get_generation(row_id)
    if not row:
        print("  ✗  Record not found.")
        return
    print(f"\n  Topic:    {row['topic']}\n  Platform: {row['platform']}"
          f"\n  Type:     {row['content_type']}\n  Model:    {row['model'] or '-'}"
          f"\n  Created:  {row['created_at']}\n  File:     {row['filepath']}\n")
    print(row["final_content"])


# ══════════════════════════════════════════════════════════════════════════════
#  INPUT COLLECTION
# ══════════════════════════════════════════════════════════════════════════════

def choose_brand(profile) -> dict:
    """Return the brand fields every prompt template uses."""
    if hasattr(profile, "PLATFORMS"):  # fixed catalogue (Al Nafi)
        sites = {k: f"{name:<34} {domain}" for k, (name, domain, _, _) in profile.PLATFORMS.items()}
        plat_name, plat_domain, pages, page_default = profile.PLATFORMS[pick_key("Platform", sites, "1")]

        print(f"\n  Page to promote  [{plat_name}]:")
        for k, (name, url, _) in pages.items():
            print(f"    {k:>2}.  {name:<45} {url}")
        pk = ask("Choose", page_default)
        name, url, desc = pages.get(pk, pages[page_default])
        return {"plat_name": plat_name, "plat_domain": plat_domain, "voice": "",
                "promo": f"{name} ({plat_name}): {url}\n    {desc}"}

    print("\n  Brand details (press Enter to skip any):")
    plat_name = ask("Brand / author name", "Independent")
    plat_domain = ask("Website", "none")
    voice = ask("Voice notes (e.g. 'warm, plain English, no jargon')",
                "clear, expert, plain-spoken")
    page = ask("Page to promote (URL, or Enter for none)")
    page_desc = ask("What is on that page?") if page else ""
    promo = f"{page}\n    {page_desc}" if page else "None. Do not promote any product or page."
    return {"plat_name": plat_name, "plat_domain": plat_domain, "voice": voice, "promo": promo}


def collect(profile) -> dict | None:
    job = {}
    job["topic"] = input("\n  Topic: ").strip()
    if not job["topic"]:
        print("  ✗  A topic is required.")
        return None
    job["keywords"] = ask("Target keywords (comma-separated)")
    job["audience"] = ask("Target audience", "general readers")

    existing = _db.search_generations(topic=job["topic"], limit=5)
    if existing:
        print(f"\n  Found {len(existing)} earlier generation(s) on this topic:")
        for r in existing:
            print(f"    [{r['id']}] {r['created_at']}  {r['content_type']}  ({r['platform']})")
        reuse = ask("Enter an ID to open it, or press Enter to generate fresh")
        if reuse.isdigit():
            show_generation(int(reuse))
            return None

    job["content_type"], job["word_count"] = pick("Content type", profile.CONTENT_TYPES, "1")

    job["social"] = None
    job["tone"] = "Professional"
    if job["content_type"] == "Social Media Captions":
        plats = {str(i): p for i, p in enumerate(profile.SOCIAL_PLATFORM_RULES, 1)}
        print("\n  Which platforms? (comma-separated numbers)")
        for k, v in plats.items():
            print(f"    {k}.  {v}")
        sel = ask("Choose", ",".join(plats))
        chosen = [plats[s.strip()] for s in sel.split(",") if s.strip() in plats] or list(plats.values())
        job["social"] = {
            "platforms": chosen,
            "post_type": pick("Post type", profile.SOCIAL_POST_TYPES, "1"),
            "goal": pick("Caption goal", {
                "1": "Drive clicks / sign-ups",
                "2": "Build brand awareness",
                "3": "Get comments and engagement",
                "4": "Share knowledge / educate",
            }, "1"),
        }
    else:
        job["tone"] = pick("Tone", TONES, "1")

    job.update(choose_brand(profile))
    return job


# ══════════════════════════════════════════════════════════════════════════════
#  PIPELINE
# ══════════════════════════════════════════════════════════════════════════════

def research(client, profile, job) -> str:
    query = (
        f"Research this topic thoroughly for a {job['content_type']} "
        f"targeting the keywords '{job['keywords']}' for this audience: "
        f"{job['audience']}. Topic: {job['topic']}. "
        f"The content is for {job['plat_name']} ({job['plat_domain']})."
    )
    if profile.KEY == "alnafi":
        query += (f" All solution/learning links must point to {job['plat_domain']}. "
                  "Do NOT reference any competing platforms.")
    return client.run_agent(profile.RESEARCH_SYSTEM, query, RESEARCH_TOOLS,
                            effort=EFFORT["research"])


def write_social(client, profile, job) -> tuple[str, str]:
    s = job["social"]
    fields = dict(job, post_type=s["post_type"], goal=s["goal"],
                  platforms_list="\n".join(f"- {p}" for p in s["platforms"]),
                  platform_rules="\n\n".join(f"{p}:\n{profile.SOCIAL_PLATFORM_RULES[p]}"
                                             for p in s["platforms"]))
    human = profile.SOCIAL_HUMAN.format(**fields)
    return client.generate(profile.SOCIAL_SYSTEM, human, effort=EFFORT["social"]), human


def write_and_edit(client, profile, job, brief) -> tuple[str, str]:
    human = profile.WRITER_HUMAN.format(research=brief, **job)
    print(f"  Writing {job['content_type']} with {client.spec.label}...")
    draft = client.generate(profile.WRITER_SYSTEM, human, effort=EFFORT["write"])

    print(f"  Editing with {client.spec.label}...")
    try:
        final = client.generate(profile.EDITOR_SYSTEM,
                                profile.EDITOR_HUMAN.format(draft=draft, **job),
                                effort=EFFORT["edit"])
    except Exception as e:
        print(f"  ⚠  Editing failed, keeping the draft: {e}")
        final = draft
    return (final or draft), human


def finish(client, profile, job, content, brief, writer_system, writer_human) -> str:
    path = save_output(job["topic"], content, client.spec.key)
    u = client.usage
    _db.save_generation(
        topic=job["topic"], platform=job["plat_name"], page_promoted=job["promo"],
        content_type=job["content_type"], audience=job["audience"], tone=job["tone"],
        keywords=job["keywords"], research_brief=brief,
        writer_system=writer_system, writer_human=writer_human,
        final_content=content, filepath=path, social_meta=job["social"],
        brand=profile.KEY, model=client.spec.model_id,
        input_tokens=u.input_tokens, output_tokens=u.output_tokens, cost_usd=round(u.cost_usd, 6),
    )
    return path


def run(model_keys: list[str], profile, job):
    clients = []
    for key in model_keys:
        try:
            clients.append(make_client(key))
        except ModelError as e:
            print(f"  ✗  {e}")
    if not clients:
        return

    results = []
    if job["content_type"] == "Social Media Captions":
        for c in clients:
            banner(f"Captions for {', '.join(job['social']['platforms'])}  ·  {c.spec.label}")
            try:
                text, human = write_social(c, profile, job)
            except Exception as e:
                print(f"  ✗  {c.spec.label} failed: {describe(e)}")
                continue
            path = finish(c, profile, job, text, "N/A (social captions: no research stage)",
                          profile.SOCIAL_SYSTEM, human)
            results.append((c, path, text))
    else:
        # One research brief, shared, so a side-by-side comparison is about the writing.
        lead = clients[0]
        banner(f"[1/3]  Researching → {job['topic']}  ·  {lead.spec.label}")
        try:
            brief = research(lead, profile, job)
        except Exception as e:
            print(f"\n  ⚠  Research error: {describe(e)}\n  Proceeding with minimal context.")
            brief = ""
        if not brief:
            brief = f"Topic: {job['topic']}. Keywords: {job['keywords']}. (No research available.)"

        for c in clients:
            banner(f"[2-3/3]  Write and edit  ·  {c.spec.label}")
            try:
                content, human = write_and_edit(c, profile, job, brief)
            except Exception as e:
                print(f"  ✗  {c.spec.label} failed: {describe(e)}")
                continue
            path = finish(c, profile, job, content, brief, profile.WRITER_SYSTEM, human)
            results.append((c, path, content))

    print("\n" + "=" * 64)
    for c, path, content in results:
        u = c.usage
        print(f"  ✓  {c.spec.label:<17} → {path}")
        print(f"     {u.requests} requests · {u.input_tokens:,} in / {u.output_tokens:,} out"
              f" · ≈ ${u.cost_usd:.4f}  ·  {len(content.split()):,} words")
    print("=" * 64)
    if len(results) == 1:
        print("\n  ── PREVIEW ─────────────────────────────────────────\n")
        print(results[0][2][:800])
        print("\n  ... [full content in the file above] ...\n")


def describe(e: Exception) -> str:
    """Turn SDK errors into an actionable line."""
    name = type(e).__name__
    if name == "AuthenticationError":
        return ("authentication failed. Check ANTHROPIC_API_KEY / OPENAI_API_KEY in .env "
                "(for Claude you can also run `ant auth login`).")
    if name == "NotFoundError":
        return f"model not found or not available to your account ({e})."
    if name == "RateLimitError":
        return "rate limited even after retries; try again shortly."
    return f"{name}: {e}"


# ══════════════════════════════════════════════════════════════════════════════
#  MAIN
# ══════════════════════════════════════════════════════════════════════════════

def main():
    ap = argparse.ArgumentParser(description="Research, write and edit content with Claude or GPT.")
    ap.add_argument("--model", choices=["claude", "gpt", "both"], help="model to use")
    ap.add_argument("--brand", choices=sorted(BY_KEY), help="brand profile")
    ap.add_argument("--history", action="store_true", help="list recent generations")
    ap.add_argument("--get", type=int, metavar="ID", help="print a saved generation")
    args = ap.parse_args()

    _db.init_db()

    if args.history:
        return show_history()
    if args.get:
        return show_generation(args.get)

    print("\n" + "=" * 64)
    print("           CONTENT GENERATION AGENT  v5")
    print("=" * 64)

    if not (args.model or args.brand):
        mode = pick_key("Options", {"N": "Generate new content", "H": "Browse history",
                                    "R": "Open a generation by ID"}, "N")
        if mode == "H":
            return show_history()
        if mode == "R":
            rid = ask("ID")
            return show_generation(int(rid)) if rid.isdigit() else print("  ✗  Not a number.")

    if args.model:
        model_keys = ["claude", "gpt"] if args.model == "both" else [args.model]
    else:
        model_keys = MODEL_MENU[pick_key("Model", {
            "1": (MODELS["claude"].label, MODELS["claude"].model_id),
            "2": (MODELS["gpt"].label, MODELS["gpt"].model_id),
            "3": ("Both, side by side", "one shared research brief"),
        }, "1")]

    if args.brand:
        profile = BY_KEY[args.brand]
    else:
        profile = PROFILES[pick_key("Brand profile", {k: p.NAME for k, p in PROFILES.items()}, "1")]

    job = collect(profile)
    if job:
        run(model_keys, profile, job)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\n  Cancelled.")
