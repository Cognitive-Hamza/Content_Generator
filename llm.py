"""Model clients: Claude (Anthropic SDK) and GPT (OpenAI Responses API).

Both expose the same two calls, so the pipeline does not care which model runs:
    generate(system, prompt, effort)        -> str   one-shot writing
    run_agent(system, prompt, tools, ...)   -> str   research loop with tools

Model IDs can be overridden in .env (CLAUDE_MODEL, OPENAI_MODEL) so a newer
model needs no code change.
"""

import json
import os
from dataclasses import dataclass, field

from tools import Tool


@dataclass(frozen=True)
class ModelSpec:
    key: str
    label: str
    provider: str          # "anthropic" | "openai"
    model_id: str
    input_per_m: float     # USD per 1M input tokens
    output_per_m: float    # USD per 1M output tokens
    long_input_per_m: float | None = None   # rate when one request's input exceeds long_threshold
    long_output_per_m: float | None = None
    long_threshold: int = 0


MODELS = {
    "claude": ModelSpec(
        key="claude", label="Claude Haiku 5.5", provider="anthropic",
        model_id=os.getenv("CLAUDE_MODEL", "claude-haiku-5-5"),
        input_per_m=0.10, output_per_m=0.50,
        # Haiku 5.5 is $0.50 / $2.50 for prompts over 100K tokens
        long_input_per_m=0.50, long_output_per_m=2.50, long_threshold=100_000,
    ),
    "gpt": ModelSpec(
        key="gpt", label="GPT-6 Luna", provider="openai",
        model_id=os.getenv("OPENAI_MODEL", "gpt-6-luna"),
        input_per_m=0.10, output_per_m=0.50,
    ),
}


@dataclass
class Usage:
    requests: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0

    def add(self, spec: ModelSpec, inp: int, out: int):
        self.requests += 1
        self.input_tokens += inp
        self.output_tokens += out
        long = spec.long_threshold and inp > spec.long_threshold
        rin = spec.long_input_per_m if long else spec.input_per_m
        rout = spec.long_output_per_m if long else spec.output_per_m
        self.cost_usd += inp / 1e6 * rin + out / 1e6 * rout


class ModelError(RuntimeError):
    """A failure the pipeline should report plainly (refusal, auth, truncation)."""


@dataclass
class Client:
    spec: ModelSpec
    usage: Usage = field(default_factory=Usage)
    log: callable = print

    def generate(self, system: str, prompt: str, effort: str = "high",
                 max_tokens: int = 64_000) -> str:
        raise NotImplementedError

    def run_agent(self, system: str, prompt: str, tools: list[Tool],
                  effort: str = "medium", max_steps: int = 8) -> str:
        raise NotImplementedError


def _run_tool(tools: dict[str, Tool], name: str, args: dict) -> tuple[str, bool]:
    tool = tools.get(name)
    if tool is None:
        return f"Unknown tool: {name}", True
    try:
        return str(tool.func(**args)), False
    except Exception as e:  # a failing tool should not end the research run
        return f"Tool error ({name}): {e}", True


WRAP_UP = ("Tool budget reached. Do not call any more tools. Write the complete "
           "research brief now from what you have gathered.")


# ─────────────────────────────────────────────────────────────── Claude
class ClaudeClient(Client):
    def __post_init__(self):
        import anthropic
        self._sdk = anthropic
        self._client = anthropic.Anthropic()  # ANTHROPIC_API_KEY or an `ant auth login` profile

    def _record(self, msg):
        u = msg.usage
        inp = (u.input_tokens + (u.cache_read_input_tokens or 0)
               + (u.cache_creation_input_tokens or 0))
        self.usage.add(self.spec, inp, u.output_tokens)

    def _check(self, msg):
        if msg.stop_reason == "refusal":
            cat = getattr(msg.stop_details, "category", None) if msg.stop_details else None
            raise ModelError(f"{self.spec.label} declined this request"
                             + (f" (category: {cat})" if cat else "") + ".")
        if msg.stop_reason == "max_tokens":
            self.log(f"  ⚠  {self.spec.label} hit the output limit; the text may be cut short.")

    @staticmethod
    def _text(msg) -> str:
        return "".join(b.text for b in msg.content if b.type == "text").strip()

    def generate(self, system, prompt, effort="high", max_tokens=64_000):
        # Streaming keeps long outputs clear of HTTP timeouts.
        with self._client.messages.stream(
            model=self.spec.model_id,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_config={"effort": effort},
            cache_control={"type": "ephemeral"},
        ) as stream:
            msg = stream.get_final_message()
        self._record(msg)
        self._check(msg)
        return self._text(msg)

    def run_agent(self, system, prompt, tools, effort="medium", max_steps=8):
        by_name = {t.name: t for t in tools}
        schemas = [{
            "name": t.name, "description": t.description,
            "input_schema": t.schema, "strict": True,
        } for t in tools]
        messages = [{"role": "user", "content": prompt}]

        for step in range(max_steps + 1):
            final = step == max_steps
            msg = self._client.messages.create(
                model=self.spec.model_id,
                max_tokens=16_000,
                system=system,
                tools=schemas,
                tool_choice={"type": "none"} if final else {"type": "auto"},
                messages=messages,
                output_config={"effort": effort},
                cache_control={"type": "ephemeral"},  # the growing loop prefix is reused each step
            )
            self._record(msg)
            self._check(msg)
            # Append the full content (thinking blocks included) unchanged.
            messages.append({"role": "assistant", "content": msg.content})

            calls = [b for b in msg.content if b.type == "tool_use"]
            if msg.stop_reason != "tool_use" or not calls:
                return self._text(msg)

            self.log(f"  Step {step + 1}: {[c.name for c in calls]}")
            results = []
            for c in calls:
                out, err = _run_tool(by_name, c.name, c.input)
                results.append({"type": "tool_result", "tool_use_id": c.id,
                                "content": out, "is_error": err})
            if step + 1 == max_steps:
                results.append({"type": "text", "text": WRAP_UP})
            messages.append({"role": "user", "content": results})
        return ""


# ─────────────────────────────────────────────────────────────── GPT
class OpenAIClient(Client):
    def __post_init__(self):
        if not os.getenv("OPENAI_API_KEY"):
            raise ModelError("OPENAI_API_KEY is not set. Add it to .env to use "
                             f"{self.spec.label}.")
        import openai
        self._client = openai.OpenAI()

    def _record(self, resp):
        u = resp.usage
        if u:
            self.usage.add(self.spec, u.input_tokens, u.output_tokens)

    def _check(self, resp) -> str:
        for item in resp.output:
            if item.type == "message":
                for part in item.content:
                    if part.type == "refusal":
                        raise ModelError(f"{self.spec.label} declined: {part.refusal}")
        if resp.status == "incomplete":
            reason = getattr(resp.incomplete_details, "reason", "unknown")
            self.log(f"  ⚠  {self.spec.label} response incomplete ({reason}); "
                     "the text may be cut short.")
        return (resp.output_text or "").strip()

    def generate(self, system, prompt, effort="high", max_tokens=64_000):
        resp = self._client.responses.create(
            model=self.spec.model_id,
            instructions=system,
            input=prompt,
            reasoning={"effort": effort},
            max_output_tokens=max_tokens,
        )
        self._record(resp)
        return self._check(resp)

    def run_agent(self, system, prompt, tools, effort="medium", max_steps=8):
        by_name = {t.name: t for t in tools}
        schemas = [{
            "type": "function", "name": t.name, "description": t.description,
            "parameters": t.schema, "strict": True,
        } for t in tools]
        items: list = [{"role": "user", "content": prompt}]

        for step in range(max_steps + 1):
            final = step == max_steps
            resp = self._client.responses.create(
                model=self.spec.model_id,
                instructions=system,
                input=items,
                tools=schemas,
                tool_choice="none" if final else "auto",
                reasoning={"effort": effort},
                max_output_tokens=16_000,
            )
            self._record(resp)
            text = self._check(resp)
            items += resp.output  # keeps reasoning items paired with their calls

            calls = [i for i in resp.output if i.type == "function_call"]
            if not calls:
                return text

            self.log(f"  Step {step + 1}: {[c.name for c in calls]}")
            for c in calls:
                try:
                    args = json.loads(c.arguments or "{}")
                except json.JSONDecodeError:
                    out = "Invalid JSON arguments; call the tool again with valid JSON."
                else:
                    out, _ = _run_tool(by_name, c.name, args)
                items.append({"type": "function_call_output",
                              "call_id": c.call_id, "output": out})
            if step + 1 == max_steps:
                items.append({"role": "user", "content": WRAP_UP})
        return ""


def make_client(key: str, log=print) -> Client:
    spec = MODELS[key]
    cls = ClaudeClient if spec.provider == "anthropic" else OpenAIClient
    return cls(spec=spec, log=log)
