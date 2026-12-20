"""AI-assisted reading of cipher scans with Claude (vision).

Each line strip produced by `segment.strips` (three overlapping pieces of one line,
stacked top to bottom) is sent to Claude, which returns the glyph sequence in the
project's transcription alphabet. The output is a draft: check it against the scan
(uncertain signs come back as [ab] alternatives, which the decoder understands).

Credentials: `ant auth login` (or set ANTHROPIC_API_KEY).
Model: set GDCIPHER_MODEL to the Claude model id to use (a current vision model).
"""
import base64
import os

import anthropic

MODEL = os.environ.get("GDCIPHER_MODEL", "")  # set to a Claude model id with vision

SYSTEM = """You transcribe hand-written cipher text from 1897–1903 letters of the Bulgarian
revolutionary Gotse Delchev. The cipher replaces each Bulgarian letter by a sign that
looks like a cursive Latin letter. You only copy the signs; you do not decipher.

Output alphabet:
- lowercase Latin letters a–z exactly as written (cursive m has three humps, n two);
- F  = f with a horizontal cross-bar (ƒ);
- Y  = a hook like ɥ or a "y" with a loop;
- W  = a sign like ɯ or w;
- 6  = a closed loop like "б" or "6";
- B  = b with a bar above it;
- E  = e with an accent (é);
- ?  = a sign you cannot read at all;
- [ab] = one sign that is either a or b (use for genuinely ambiguous signs only).
Keep the spaces between written word groups. Ignore archive stamps, page numbers,
pencil notes by later readers and any plain Cyrillic words (write those in {braces})."""

PROMPT = """The image shows ONE line of cipher text, cut into {parts} overlapping pieces
stacked top to bottom (left part first). Signs near the cut appear twice; write them once.
{hint}Return only the transcription of the whole line, nothing else."""


def _client():
    return anthropic.Anthropic()


def transcribe_strip(path, parts=3, glyph_hint=None, client=None):
    if not MODEL:
        raise SystemExit("Set GDCIPHER_MODEL to the Claude model id to use.")
    client = client or _client()
    data = base64.standard_b64encode(open(path, "rb").read()).decode()
    hint = ""
    if glyph_hint:
        hint = ("Signs that occur in this cipher (from letters already read): "
                + " ".join(sorted(glyph_hint)) + ".\n")
    resp = client.beta.messages.create(
        model=MODEL,
        max_tokens=2000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "high"},
        system=SYSTEM,
        messages=[{"role": "user", "content": [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": data}},
            {"type": "text", "text": PROMPT.format(parts=parts, hint=hint)},
        ]}],
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError(f"model declined to transcribe {path}")
    return "".join(b.text for b in resp.content if b.type == "text").strip()


def transcribe_page(strip_paths, glyph_hint=None, parts=3):
    client = _client()
    lines = []
    for p in strip_paths:
        try:
            lines.append(transcribe_strip(p, parts, glyph_hint, client))
        except anthropic.RateLimitError as e:
            raise SystemExit(f"rate limited: {e}")
        except anthropic.APIStatusError as e:
            lines.append(f"# {os.path.basename(p)}: API error {e.status_code}")
        except anthropic.APIConnectionError as e:
            lines.append(f"# {os.path.basename(p)}: connection error {e}")
    return lines
