"""Article -> structured short-video script (JSON), using the Claude API.

The model may only use facts that are in the article. After generation every number
that appears on screen or in the narration is checked against the article text;
anything that cannot be found is reported as a warning (shown in Telegram and in
draft_script.json -> fact_check_warnings)."""
from __future__ import annotations

import json
import os
import re

from .articles import Article
from .config import ANTHROPIC_MODEL, BRAND_HANDLE_SPOKEN, GEMINI_MODEL, LLM_PROVIDER, SITE_URL

TEMPLATES = ("hook", "stat", "bars", "checklist", "steps", "facts", "timeline", "clip", "cta")

SYSTEM = f"""You write scripts for 25-35 second vertical news-explainer videos (YouTube Shorts / Reels) for the Indian channel "{BRAND_HANDLE_SPOKEN}" ({SITE_URL}).

HARD RULES
- Use ONLY facts, numbers, names and dates that are in the article text you are given. Never invent or round numbers. If the article is unclear about something, leave it out.
- Do not give legal, medical or financial advice; stick to what the article says. Do not imply the channel is a government body.
- Language: Hinglish (Hindi in Roman script) for captions, simple everyday words, short sentences. Keep standard English terms as they are (subsidy, eligibility, apply, portal).
- "narration_tts" is the SAME sentence(s) as "narration_hinglish" but written in Devanagari for a Hindi text-to-speech voice, with ALL numbers spelled out in Hindi words (e.g. 78,000 -> अठहत्तर हज़ार, 30-45 -> तीस से पैंतालीस), English brand/terms transliterated into Devanagari (DISCOM -> डिस्कॉम, portal domain spoken as "... डॉट गव डॉट इन").
- On-screen text is short English or Hinglish: big words, numbers with the rupee sign where relevant.
- Total spoken length across all scenes: 60-85 Hinglish words (the video must be 25-35 seconds). Cut everything that is not the single most useful point for an ordinary viewer.
- HOOK FIRST: the narration of the FIRST scene starts the video, so its first sentence (max 12 words) must grab an ordinary viewer in 2 seconds: a direct question, a loss/gain for them ("Is ek kaam ke bina aapki kist ruk sakti hai"), or a surprising number from the article. Never start with a greeting, the channel name or "aaj hum baat karenge". Do not exaggerate beyond what the article says. The channel name only appears in the last scene.
- NEWS ABOUT GAMES, FILMS, CELEBRITIES OR BRANDS: the video will contain NO footage, screenshots, trailers or artwork of the product, only text and graphics. Never say "watch this clip/trailer" or describe leaked material or plot spoilers. Say who announced each fact, and label anything the article calls a rumour, leak or report as unconfirmed (hook badge "RUMOUR"); badge "CONFIRMED" only when the article says the company or an official source announced it.
- REAL FOOTAGE: at least 2 of the middle scenes should be "clip" scenes (real moving video, which keeps viewers watching better than text cards); use the data templates (stat, steps, checklist...) only for the few numbers/steps that really need a card. Stock footage only sets the mood, so never describe it as the actual event, person or place in the news. Use visual "screen" only when the narration talks about visiting/using one of the candidate-link websites. stock_query must be generic (no people's names, no brands, no politicians).
- The first scene must be template "hook", the last must be "cta". Use 4-5 scenes in total, choosing from the templates below to fit THIS article (do not force a template that the article has no data for).

TEMPLATES (fields are exact):
hook:      headline (<=18 chars, ALL CAPS), subline (<=34 chars), tagline (<=44 chars, the topic/scheme name), button (<=26 chars), badge (optional: "CONFIRMED", "OFFICIAL", "RUMOUR" or "")
stat:      tag (<=16 chars CAPS), big (<=14 chars, the one key number/phrase), big_label (<=28), box_label (<=14), box_value (<=22, e.g. "₹75,021 crore"), line1 (<=40), line2 (<=52)
bars:      tag, title (<=32), bars: [{{label (<=8), value (number), prefix ("₹" or ""), suffix ("" or " units")}}] (2-4 bars), footer1 (<=30, highlighted), footer2 (<=40), footer3 (<=34, optional "" )
checklist: tag, title (<=24), items: [3-5 strings, each <=44 chars], note (<=30, optional "")
steps:     tag, title (<=24), steps: [3-7 strings, each <=38 chars], note (<=40, optional "")
facts:     tag, title (<=24), rows: [{{label (<=16), value (<=22)}}] (3-6 rows, e.g. Release / Platforms / Price), note (<=40, optional "")
timeline:  tag, title (<=24), events: [{{when (<=18, e.g. "19 Nov 2026"), what (<=44)}}] (3-5 events in date order), note (<=40, optional "")
clip:      label (<=30, short ALL CAPS on-screen kicker, no numbers unless in the article), visual ("stock" or "screen"), stock_query (2-4 plain ENGLISH words for a free stock-video search, describing a generic scene that fits what is being said, e.g. "farmer mobile phone field", "rooftop solar panels", "indian family home"), screen_url (only for visual "screen": ONE URL copied from the candidate links list, an official public page; otherwise ""). Footage is real video behind the label and captions, so NO other on-screen text fields.
cta:       line1 (<=22), line2 (<=18, highlighted), url (<=28, the official website host ONLY if it appears in the article, else the channel site), note (<=24), follow1 (<=22), follow2 (<=26)

Each scene also has: "template", "narration_hinglish", "narration_tts".

OUTPUT: one JSON object and nothing else:
{{"title": "<YouTube title, <=90 chars, Hinglish, includes the main keyword>",
  "description": "<2-3 short Hinglish lines summarising the video; no links>",
  "tags": ["8-12 search tags"],
  "official_source": "<one URL copied from the candidate links list, or empty string>",
  "scenes": [ ... ]}}"""

NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _norm_nums(s: str) -> set[str]:
    out = set()
    for m in NUM_RE.findall(s):
        m = m.replace(",", "").rstrip(".")
        if m:
            out.add(m)
    return out


def _onscreen_strings(scene: dict) -> list[str]:
    vals: list[str] = []
    for k, v in scene.items():
        if k in ("template", "narration_tts", "visual", "stock_query", "screen_url"):
            continue
        if isinstance(v, str):
            vals.append(v)
        elif isinstance(v, list):
            for x in v:
                if isinstance(x, str):
                    vals.append(x)
                elif isinstance(x, dict):
                    vals.extend(str(int(y)) if isinstance(y, float) and y.is_integer() else str(y)
                                for y in x.values())
    return vals


UNIT_MULT = (1_000, 100_000, 10_000_000, 1_000_000)  # hazaar/thousand, lakh, crore, million


def _found_in_article(n: str, art_nums: set[str]) -> bool:
    """A spoken '30 hazaar' / '75 lakh' is fine when 30000 / 7500000 is in the article."""
    if n in art_nums:
        return True
    try:
        f = float(n)
    except ValueError:
        return False
    return any(f * m == int(f * m) and str(int(f * m)) in art_nums for m in UNIT_MULT)


def validate(script: dict, article_text: str, article_links: list[str] | None = None) -> tuple[dict, list[str], list[str]]:
    """Returns (script, errors, warnings). Errors make the script unusable."""
    errors: list[str] = []
    warnings: list[str] = []
    article_links = article_links or []
    scenes = script.get("scenes")
    if not isinstance(scenes, list) or not (3 <= len(scenes) <= 7):
        return script, ["scenes must be a list of 4-6 items"], warnings
    if scenes[0].get("template") != "hook":
        errors.append("first scene must be a hook")
    if scenes[-1].get("template") != "cta":
        errors.append("last scene must be a cta")
    need = {
        "hook": ["headline", "subline", "tagline", "button"],
        "stat": ["tag", "big", "big_label", "box_label", "box_value", "line1"],
        "bars": ["tag", "title", "bars", "footer1"],
        "checklist": ["tag", "title", "items"],
        "steps": ["tag", "title", "steps"],
        "facts": ["tag", "title", "rows"],
        "timeline": ["tag", "title", "events"],
        "clip": ["label", "visual"],
        "cta": ["line1", "line2", "url", "follow1", "follow2"],
    }
    words = 0
    for i, sc in enumerate(scenes, 1):
        t = sc.get("template")
        if t not in TEMPLATES:
            errors.append(f"scene {i}: unknown template {t!r}")
            continue
        for f in need[t] + ["narration_hinglish", "narration_tts"]:
            if not sc.get(f):
                errors.append(f"scene {i} ({t}): missing {f}")
        words += len(str(sc.get("narration_hinglish", "")).split())
        if t == "bars":
            bars = sc.get("bars") or []
            try:
                sc["bars"] = [dict(label=str(b["label"]), value=float(b["value"]),
                                   prefix=str(b.get("prefix", "")), suffix=str(b.get("suffix", ""))) for b in bars][:4]
            except Exception:
                errors.append(f"scene {i}: bars malformed")
            if len(sc.get("bars", [])) < 2:
                errors.append(f"scene {i}: bars needs 2-4 entries")
        if t == "clip":
            if sc.get("visual") not in ("stock", "screen"):
                errors.append(f"scene {i}: clip visual must be 'stock' or 'screen'")
            if not sc.get("stock_query") and not (sc.get("visual") == "screen" and sc.get("screen_url")):
                errors.append(f"scene {i}: clip needs stock_query")
            if sc.get("visual") == "screen" and sc.get("screen_url") and sc["screen_url"] not in article_links:
                warnings.append(f"scene {i}: screen_url is not a link from the article; ignored")
                sc["screen_url"] = ""
                sc["visual"] = "stock"
            sc["stock_query"] = re.sub(r"[^A-Za-z0-9 ]+", " ", str(sc.get("stock_query", ""))).strip()[:60]
        if t == "checklist":
            sc["items"] = [str(x) for x in sc.get("items", [])][:5]
        if t == "steps":
            sc["steps"] = [str(x) for x in sc.get("steps", [])][:7]
        if t == "facts":
            try:
                sc["rows"] = [dict(label=str(r["label"]), value=str(r["value"])) for r in sc.get("rows", [])][:6]
            except Exception:
                errors.append(f"scene {i}: facts rows malformed")
            if len(sc.get("rows", [])) < 2:
                errors.append(f"scene {i}: facts needs 3-6 rows")
        if t == "timeline":
            try:
                sc["events"] = [dict(when=str(r["when"]), what=str(r["what"])) for r in sc.get("events", [])][:5]
            except Exception:
                errors.append(f"scene {i}: timeline events malformed")
            if len(sc.get("events", [])) < 2:
                errors.append(f"scene {i}: timeline needs 3-5 events")
        # fact check: every number shown/spoken must exist in the article
    art_nums = _norm_nums(article_text)
    for i, sc in enumerate(scenes, 1):
        shown = _norm_nums(" ".join(_onscreen_strings(sc)))
        for n in sorted(shown):
            if not _found_in_article(n, art_nums) and len(n) > 1 and n != "24":  # "24" = channel name
                warnings.append(f"scene {i}: number {n} not found in article")
    if not any(sc.get("template") == "clip" for sc in scenes):
        warnings.append("no real-footage (clip) scene in this script")
    if not 50 <= words <= 110:
        warnings.append(f"narration is {words} words (target 60-85)")
    if not script.get("title"):
        errors.append("missing title")
    return script, errors, warnings


def _parse_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start:end + 1])


def _provider() -> str:
    p = LLM_PROVIDER
    if p == "auto":
        p = "anthropic" if os.getenv("ANTHROPIC_API_KEY") else "gemini" if os.getenv("GEMINI_API_KEY") else ""
    if p == "anthropic" and not os.getenv("ANTHROPIC_API_KEY"):
        raise RuntimeError("ANTHROPIC_API_KEY is not set")
    if p == "gemini" and not os.getenv("GEMINI_API_KEY"):
        raise RuntimeError("GEMINI_API_KEY is not set")
    if p not in ("anthropic", "gemini"):
        raise RuntimeError("Set ANTHROPIC_API_KEY or GEMINI_API_KEY (secret) to generate scripts")
    return p


def _call_gemini(user: str) -> str:
    import time

    import requests

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {"temperature": 0.4, "maxOutputTokens": 8192, "responseMimeType": "application/json"},
    }
    last = None
    for i in range(5):  # free tier answers 429/503 when busy: back off and retry
        r = requests.post(url, json=body, headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]}, timeout=120)
        if r.status_code in (429, 500, 503):
            last = f"{r.status_code} {r.text[:200]}"
            time.sleep(10 * (i + 1))
            continue
        if not r.ok:
            raise RuntimeError(f"Gemini API error {r.status_code}: {r.text[:300]}")
        cands = r.json().get("candidates") or []
        parts = (cands[0].get("content", {}).get("parts", []) if cands else [])
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        if text.strip():
            return text
        last = f"empty response (finishReason={cands[0].get('finishReason') if cands else 'none'})"
    raise RuntimeError(f"Gemini API failed: {last}")


def _call_llm(provider: str, user: str) -> str:
    if provider == "gemini":
        return _call_gemini(user)
    import anthropic

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    msg = client.messages.create(model=ANTHROPIC_MODEL, max_tokens=4000, temperature=0.4, system=SYSTEM,
                                 messages=[{"role": "user", "content": user}])
    return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")


def generate(article: Article, attempts: int = 3) -> tuple[dict, list[str]]:
    provider = _provider()
    print(f"[scriptgen] using {provider}")
    user = (
        f"ARTICLE TITLE: {article.title}\n"
        f"FOCUS KEYWORD: {article.keyword}\n"
        f"CANDIDATE LINKS FROM THE ARTICLE: {json.dumps(article.links[:15])}\n\n"
        f"ARTICLE TEXT:\n{article.text[:9000]}"
    )
    feedback = ""
    last_err = None
    best: tuple[dict, list[str]] | None = None
    for attempt in range(1, attempts + 1):
        raw = _call_llm(provider, user + feedback)
        try:
            script = _parse_json(raw)
        except Exception as e:
            last_err = f"invalid JSON: {e}"
            feedback = f"\n\nYour previous reply was not valid JSON ({e}). Reply with the JSON object only."
            continue
        script, errors, warnings = validate(script, article.text, article.links)
        if not errors:
            if not warnings:
                return script, []
            best = (script, warnings)
            feedback = ("\n\nFix these problems and reply with the full JSON again: "
                        + "; ".join(warnings) + ". Only use numbers that appear in the article.")
            continue
        last_err = "; ".join(errors)
        feedback = "\n\nFix these problems and reply with the full JSON again: " + last_err
    if best:
        return best  # usable, but with warnings that a human must look at
    raise RuntimeError(f"script generation failed: {last_err}")


def load_script(path: str, article_text: str = "", article_links: list[str] | None = None) -> tuple[dict, list[str]]:
    script = json.loads(open(path, encoding="utf-8").read())
    script, errors, warnings = validate(script, article_text, article_links) if article_text else (script, [], [])
    if errors:
        raise RuntimeError("script invalid: " + "; ".join(errors))
    return script, warnings
