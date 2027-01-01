#!/usr/bin/env python3
"""Measure writing style features and compare a draft to a voice profile.

Usage:
  python3 scripts/voice_stats.py profile samples/*.md --out voice.json [--register NAME] [--transcript talk.md]
  python3 scripts/voice_stats.py compare draft.md --profile voice.json [--before original.md] [--json]
  python3 scripts/voice_stats.py overlap draft.md samples/*.md [--source brief.md] [--json]
  python3 scripts/voice_stats.py learn --register NAME [--history NAME.voice.sqlite3] [draft.md sent.md ...] [--json]
  python3 scripts/voice_stats.py diff ai-draft.md sent.md [ai2.md sent2.md ...] [--json]
  python3 scripts/voice_stats.py export-style voice.json [--md voice.md] [--out style.json]

profile stores per-sample measurements, the pooled value, and a range for
each feature. It also holds each sample out in turn and compares it to a
profile built from the others: a sample that drifts far more than the rest
may be a different register and is reported as a warning. A sample that
mostly repeats another is left out and reported. A --transcript counts
toward word choice only: its punctuation and breaks are the transcriber's.

compare lists every feature outside its range. A writer's own new piece
usually has some, so it exits 1 only when the draft drifts on more features
than the writer's samples usually do when held out, with a minimum allowance
of one. It exits 0 otherwise, and 2 on bad usage or unreadable input. A
profile with fewer than three written samples has no such baseline, so any
drift exits 1. With --before, only new or worsened drift exits 1. Both texts share the shorter text's tolerance.
Crossing the whole range in either direction adds an overcorrection warning,
even when the final value is closer to the range.

overlap lists runs of words a draft shares with a sample but not with --source.
It exits 1 when it finds one, 0 when it finds none, and 2 on bad input.

diff takes pairs of (AI draft, version the writer actually sent) and reports
which features and words the writer's edits moved, and in how many pairs.
It always exits 0 (2 on bad input); it reports evidence, it does not judge.

export-style turns a profile into an avoid-ai-writing --style config, so its
check-style.js can gate a draft on the writer's own mechanics. Hard "never"
rules come only from confirmed absences in voice.md (evidence "writer said" or
"writer edited"); provisional ones are not exported. Exits 0, or 2 on bad input.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sqlite3
import statistics
import sys
from collections import Counter
from html import unescape

FEATURES = {
    "sentence_mean": "Sentence length, mean (words)",
    "sentence_spread": "Sentence length, spread (std dev)",
    "paragraph_mean": "Paragraph length, mean (sentences)",
    "em_dash_per_1k": "Em dashes per 1,000 words",
    "semicolon_per_1k": "Semicolons per 1,000 words",
    "colon_per_1k": "Colons per 1,000 words",
    "paren_per_1k": "Parentheticals per 1,000 words",
    "question_per_1k": "Questions per 1,000 words",
    "exclaim_per_1k": "Exclamations per 1,000 words",
    "contraction_per_1k": "Contractions per 1,000 words",
    "first_person_per_1k": "First person (I/me/my) per 1,000 words",
    "second_person_per_1k": "Second person (you/your) per 1,000 words",
}
# These follow from words alone. Everything else depends on punctuation, sentence
# or paragraph breaks, which a transcript takes from the transcriber.
WORD_FEATURES = {"contraction_per_1k", "first_person_per_1k", "second_person_per_1k"}
SURFACE_FEATURES = [k for k in FEATURES if k not in WORD_FEATURES]
# Rate features get an absolute slack (per 1,000 words) so a feature at zero
# in the samples still tolerates a stray use, and length features a relative one.
ABS_SLACK = 1.5
REL_SLACK = 0.25
MIN_WORDS = 150
# A held-out sample may be another register when it drifts on over this many more
# features than the typical other sample, so on three at least. With few samples
# every piece drifts, so a plain count warns about one writer in one register.
# Samples shorter than REGISTER_MIN_WORDS are too noisy to warn about.
REGISTER_MARGIN = 2
REGISTER_MIN_WORDS = 2 * MIN_WORDS
# A change smaller than this, in one edit pair, is noise (deleting one word).
DIFF_MIN_RATE = ABS_SLACK
DIFF_MIN_REL = 0.10

# Two samples are the same piece when at least half of the shorter one's
# five-word sequences appear in the other. Separate pieces share almost none,
# and one edited word breaks five sequences, so a light re-edit still matches.
DUPLICATE_RUN = 5
DUPLICATE_SHARE = 0.5
# A shared run this long is a copied sentence, not a habit of phrasing.
OVERLAP_RUN = 8
TRANSCRIPT_NOTE = ("note: this profile comes from transcripts, so rhythm and punctuation "
                   "were not checked.")

# avoid-ai-writing's check-style.js allows one em dash per 1,000 words under
# emDash "sparing", so a measured rate in (0, 1] exports as "sparing".
SPARING_MAX_PER_1K = 1.0
# Confirmed-absence evidence and the marks export-style can turn into "never".
CONFIRMED = re.compile(r"writer (?:said|edited)", re.I)
NEVER_MARKS = {
    "emDash": re.compile(r"\bem[ -]?dash(?:es)?\b", re.I),
    "semicolons": re.compile(r"\bsemi-?colons?\b", re.I),
    "colons": re.compile(r"(?<!semi)(?<!semi-)\bcolons?\b", re.I),
}

# Marks and quoted wording `rules` can look for in a draft.
QUOTED = re.compile(r"“[^”]*”|\"[^\"]*\"")
# Quoted speech in a draft. A mark after a letter or digit is an apostrophe or
# an inch sign, and 'tis, 'em and '90s don't open a quote. The length limit keeps
# a page of stray marks fast.
SPEECH = re.compile(r"“[^“”]*”|(?<!\w)\"[^\"]*\"|(?<!\w)[‘'](?!\d|(?:tis|twas|til|em|cause|n)\b)"
                    r"(?=\S).{1,3000}?['’](?!\w)", re.I)
CODE_OR_COMMENT = re.compile(r"(?ms)^[ \t]*(```|~~~).*?^[ \t]*\1[^\n]*$|(?<!`)(`+)(?!`)[^\n]{1,1000}?(?<!`)\2(?!`)|<!--.{0,5000}?-->")
# Markdown that isn't the writer's prose: table rulers, link labels and targets, URLs,
# and block quotes with the lines Markdown folds into them.
NOT_PROSE = [re.compile(r"(?m)^(?=.*\|)[ \t:|-]+$"),
             re.compile(r"(?m)^[ ]{0,3}\[(?!\^)[^\]\n]+\]:.*$"), re.compile(r"(?m)^[ ]{0,3}\[\^[^\]\n]+\]:"),
             re.compile(r"<[a-z][a-z0-9+.-]*:[^\s<>]*>", re.I),
             # Link targets, then bare URLs up to the punctuation of the sentence around them.
             re.compile(r"(?<=\])\([^)\n]{0,2000}\)"),
             re.compile(r"https?://[^\s—]+?(?=[^\w\s/]{0,9}(?:[\s—]|$))"),
             re.compile(r"(?m)^[ ]{0,3}>.*(?:\n(?![ \t]*(?:$|[#`~]|[-*+] |\d+[.)] )).+)*")]
BANNED_MARKS = [
    (NEVER_MARKS["emDash"], re.compile(r"—|(?<=\w)--(?=\w)|(?<=\s)--(?=\s)")),
    (NEVER_MARKS["semicolons"], re.compile(r";")),
    (NEVER_MARKS["colons"], re.compile(r"(?<!\d):|:(?!\d)")),
    (re.compile(r"\bexclamation (?:marks?|points?)\b", re.I), re.compile(r"!")),
    (re.compile(r"\bellips[ei]s\b", re.I), re.compile(r"…|\.{3,}")),
]
_ITEM = (r"(?:(?:the|any|an?)\s+)?(?:(?:words?|phrases?)\s+)?(?:“[^”]+”|\"[^\"]+\"|em[ -]?dash(?:es)?|"
         r"semi-?colons?|colons?|exclamation (?:marks?|points?)|ellips[ei]s)")
BAN = re.compile(rf"(?:(?P<no>never|no|avoid|don['’]t|do not)\s+(?:(?:use|using|write|say)\s+)?)?"
                 rf"{_ITEM}(?:(?:\s*,\s*(?:(?:or|and)\s+)?|\s+(?:or|and)\s+)(?:no\s+)?{_ITEM})*\.?", re.I)

# Function words say little about voice in a word-level edit diff.
STOPWORDS = set("""a an and are as at be but by for from has have he her his i if in into is it
its me my of on or our she so than that the their them then there these they this to
us was we were what when which who will with you your""".split())

WORD = re.compile(r"[A-Za-z0-9]+(?:['’][A-Za-z]+)*")
CONTRACTION = re.compile(r"\b[A-Za-z]+['’](?:s|t|re|ve|ll|d|m)\b", re.I)
FIRST = re.compile(r"\bI\b|\b(?i:me|my|mine|myself)\b")
# "US" is a country, so "us" is matched by case.
WE = re.compile(r"\b(?:(?i:we|our|ours|ourselves)|[Uu]s)\b")
SECOND = re.compile(r"\b(?:you|your|yours|yourself)\b", re.I)
SENT_END = re.compile(r"(?<=[.!?])[\"”’')\]]*\s+")
FENCE = re.compile(r"^\s*(```|~~~)")
STRIP = [re.compile(r"`[^`]*`"), re.compile(r"\]\([^)]*\)"), re.compile(r"https?://\S+"),
         re.compile(r"^\s{0,3}#{1,6}\s.*$"), re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")]


def paragraphs(text: str) -> list[str]:
    # A UTF-8 byte order mark (Notepad, some exports) would hide front matter.
    text = text[1:] if text.startswith("\ufeff") else text
    lines, out, buf, in_code = text.splitlines(), [], [], False
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                lines = lines[i + 1:]
                break
    for raw in lines:
        if FENCE.match(raw):
            in_code = not in_code
            continue
        if in_code:
            continue
        line = raw
        for pat in STRIP:
            line = pat.sub("", line)
        line = line.strip().lstrip(">").strip()
        if line:
            buf.append(line)
        elif buf:
            out.append(" ".join(buf))
            buf = []
    if buf:
        out.append(" ".join(buf))
    return out


def measure(text: str) -> dict:
    paras = paragraphs(text)
    sents = [s for p in paras for s in SENT_END.split(p) if WORD.search(s)]
    body = " ".join(paras)
    words = WORD.findall(body)
    n = len(words)
    lengths = [len(WORD.findall(s)) for s in sents]
    per_k = (lambda c: round(1000 * c / n, 2)) if n else (lambda c: 0.0)
    openers = Counter(WORD.findall(s)[0].lower() for s in sents if WORD.findall(s))
    return {
        "words": n,
        "sentences": len(sents),
        "sentence_mean": round(statistics.mean(lengths), 2) if lengths else 0.0,
        "sentence_spread": round(statistics.pstdev(lengths), 2) if len(lengths) > 1 else 0.0,
        "paragraph_mean": round(len(sents) / len(paras), 2) if paras else 0.0,
        "em_dash_per_1k": per_k(body.count("—") + body.count(" -- ")),
        "semicolon_per_1k": per_k(body.count(";")),
        "colon_per_1k": per_k(len(re.findall(r":(?!//)", body))),
        "paren_per_1k": per_k(len(re.findall(r"\([^)]{3,}\)", body))),
        "question_per_1k": per_k(sum(1 for s in sents if s.rstrip("\"”’') ").endswith("?"))),
        "exclaim_per_1k": per_k(sum(1 for s in sents if s.rstrip("\"”’') ").endswith("!"))),
        "contraction_per_1k": per_k(len(CONTRACTION.findall(body))),
        "first_person_per_1k": per_k(len(FIRST.findall(body))),
        "second_person_per_1k": per_k(len(SECOND.findall(body))),
        "top_openers": [w for w, _ in openers.most_common(8)],
    }


def infer_quotes(text: str) -> dict:
    """Straight or curly, for double and single marks separately (apostrophes
    count as single). Mirrors avoid-ai-writing's normalize-quotes.js inferQuotes:
    a mark after a digit is a prime and is skipped, and a tie goes to the style
    seen first. None when the text has no such mark."""
    counts = {"double": {"straight": 0, "curly": 0}, "single": {"straight": 0, "curly": 0}}
    first: dict = {}
    body = "\n".join(paragraphs(text))
    for i, ch in enumerate(body):
        if ch not in "\"'“”‘’":
            continue
        if ch in "\"'" and i and body[i - 1].isdigit():
            continue
        kind = "double" if ch in "\"“”" else "single"
        style = "straight" if ch in "\"'" else "curly"
        counts[kind][style] += 1
        first.setdefault(kind, style)
    out = {}
    for kind, c in counts.items():
        if c["straight"] == c["curly"]:
            out[kind] = first.get(kind)
        else:
            out[kind] = "straight" if c["straight"] > c["curly"] else "curly"
    return out


def word_runs(words: list[str], size: int) -> set[tuple[str, ...]]:
    return {tuple(words[i:i + size]) for i in range(len(words) - size + 1)}


def plain_words(text: str) -> list[str]:
    return [w.lower().replace("’", "'") for w in WORD.findall(text)]


def find_duplicates(samples: dict[str, str], transcripts: set[str]) -> dict[str, str]:
    """Map each repeated sample to the kept sample that already covers it."""
    words = {name: plain_words(" ".join(paragraphs(text))) for name, text in samples.items()}
    # Written samples go first, so an essay read aloud never displaces the essay.
    order = sorted(samples, key=lambda n: (n in transcripts, -len(words[n])))
    kept: list[str] = []
    out = {}
    for name in order:
        size = min(DUPLICATE_RUN, len(words[name]) or 1)
        runs = word_runs(words[name], size)
        match = next((k for k in kept if runs and
                      len(runs & word_runs(words[k], size)) >= DUPLICATE_SHARE * len(runs)), None)
        if match is None:
            kept.append(name)
        else:
            out[name] = match
    return out


def prose(text: str) -> str:
    """The text as one line with headings and inline code kept, unlike measure():
    a copied title is a copy, and one code term must not hide the sentence around it."""
    text = re.sub(r"(?m)^\s{0,3}#{1,6}\s+", "", text)
    return " ".join(paragraphs(re.sub(r"(?<!`)`([^`\n]+)`(?!`)", r"\1", text)))


def overlap(draft: str, samples: dict[str, str], source: str = "") -> list[dict]:
    """Runs of OVERLAP_RUN+ words the draft shares with a sample but not the source."""
    body = prose(draft)
    spans = [m.span() for m in WORD.finditer(body)]
    words = plain_words(body)
    allowed = word_runs(plain_words(prose(source)), OVERLAP_RUN)
    # Follow each sample separately, so a run names only samples that hold all of it.
    runs: dict[tuple[int, int], list[str]] = {}
    for name in sorted(samples):
        known = word_runs(plain_words(prose(samples[name])), OVERLAP_RUN) - allowed
        start = None
        for i in range(len(words) + 1):
            if tuple(words[i:i + OVERLAP_RUN]) in known:
                start = i if start is None else start
            elif start is not None:
                runs.setdefault((start, i - 1 + OVERLAP_RUN), []).append(name)
                start = None
    found = []
    for (start, end), names in sorted(runs.items()):
        inside = any(a <= start and end <= b and (a, b) != (start, end) for a, b in runs)
        if not inside:
            found.append({"text": body[spans[start][0]:spans[end - 1][1]],
                          "words": end - start, "samples": names})
    return found


def feature_ranges(per: dict[str, dict], pooled: dict,
                   transcripts: set[str] = frozenset()) -> dict[str, list[float]]:
    ranges = {}
    for key in FEATURES:
        if pooled[key] is None:
            continue
        vals = [m[key] for name, m in per.items()
                if m["words"] and (key in WORD_FEATURES or name not in transcripts)]
        lo, hi = (min(vals), max(vals)) if vals else (pooled[key], pooled[key])
        if key.endswith("_per_1k"):
            lo, hi = max(0.0, lo - ABS_SLACK), hi + ABS_SLACK
        else:
            lo, hi = lo * (1 - REL_SLACK), hi * (1 + REL_SLACK)
        ranges[key] = [round(lo, 2), round(hi, 2)]
    return ranges


def pool(samples: dict[str, str], per: dict[str, dict], transcripts: set[str]) -> dict:
    """Pooled values, ranges, and the features these samples can't support."""
    pooled = measure("\n\n".join(samples.values()))
    if transcripts & set(samples):
        written = measure("\n\n".join(t for n, t in samples.items() if n not in transcripts))
        for key in (*SURFACE_FEATURES, "sentences", "top_openers"):
            pooled[key] = written[key] if written["words"] else None
    return {"pooled": pooled, "ranges": feature_ranges(per, pooled, transcripts),
            "unmeasured": [k for k in FEATURES if pooled[k] is None]}


def holdout(samples: dict[str, str], per: dict[str, dict],
            transcripts: set[str] = frozenset()) -> dict[str, list[str]]:
    """Compare each sample to a profile built from the others."""
    if len(samples) < 3:
        return {}
    out = {}
    for name, text in samples.items():
        rest = {k: v for k, v in samples.items() if k != name}
        rest_per = {k: per[k] for k in rest}
        prof = pool(rest, rest_per, transcripts)
        out[name] = [d["feature"] for d in compare(text, prof)["drifts"]
                     if name not in transcripts or d["feature"] in WORD_FEATURES]
    return out


def build_profile(samples: dict[str, str], register: str | None = None,
                  transcripts: set[str] = frozenset()) -> dict:
    duplicates = find_duplicates(samples, transcripts)
    samples = {k: v for k, v in samples.items() if k not in duplicates}
    per = {name: measure(text) for name, text in samples.items()}
    stats = pool(samples, per, transcripts)
    held = holdout(samples, per, transcripts)
    warnings = []
    for name, feats in held.items():
        # Transcripts are held out on word features only, so compare like with like.
        peers = [len(f) for other, f in held.items()
                 if other != name and (other in transcripts) == (name in transcripts)]
        if len(peers) < 2:
            continue
        typical = statistics.median(peers)
        if len(feats) > typical + REGISTER_MARGIN and per[name]["words"] >= REGISTER_MIN_WORDS:
            warnings.append(f"{name} drifts from the other samples on {len(feats)} features "
                            f"({', '.join(feats)}), against a typical {typical:g} for the rest; "
                            f"it may be a different register. Profile it separately, or drop it "
                            f"from this profile.")
    # Rhythm and punctuation rest on written samples, so confidence does too.
    written = [v["words"] for k, v in per.items() if k not in transcripts]
    return {
        "version": 2,
        "register": register,
        "confidence": "low" if sum(written) < 1500 or len(written) < 3 else "normal",
        "samples": {k: {"words": v["words"], "holdout_drifts": held.get(k, []),
                        **({"transcript": True} if k in transcripts else {})}
                    for k, v in per.items()},
        "duplicates": duplicates,
        "warnings": warnings,
        **stats,
        "quotes": infer_quotes("\n\n".join(v for k, v in samples.items() if k not in transcripts)),
    }


def md_sections(md: str) -> dict[str, list[str]]:
    """Map each '## ' heading in voice.md to its non-blank, non-comment lines."""
    md = re.sub(r"<!--.*?-->", "", md, flags=re.S)
    out, cur = {}, None
    for line in md.splitlines():
        if line.startswith("## "):
            cur = line[3:].strip()
            out[cur] = []
        elif cur is not None and line.strip():
            out[cur].append(line.strip())
    return out


def export_style(profile: dict, voice_md: str | None = None) -> dict:
    """Build an avoid-ai-writing --style config (name, genre, register, mechanics)."""
    mechanics: dict = {}
    notes: list[str] = []
    name = "write-like-me voice profile"
    register: list[str] = []
    if voice_md is not None:
        title = re.search(r"^# Voice profile:\s*(.+)$", voice_md, re.M)
        if title and not title.group(1).strip().startswith("<"):
            name = f"Voice profile: {title.group(1).strip()}"
        for heading, lines in md_sections(voice_md).items():
            if heading.lower().startswith("summary"):
                for line in lines:
                    m = re.match(r"\d+[.)]\s+(.*)", line)
                    if m and not m.group(1).startswith("<"):
                        register.append(m.group(1).strip())
            elif heading.lower().startswith("never"):
                for line in lines:
                    if not line.startswith(("-", "*")):
                        continue
                    rule, _, evidence = line.lstrip("-* ").partition("Evidence:")
                    for key, pat in NEVER_MARKS.items():
                        if not pat.search(rule):
                            continue
                        if CONFIRMED.search(evidence):
                            mechanics[key] = "never"
                        else:
                            notes.append(f"{key}: listed under Never without \"writer said\" or "
                                         f"\"writer edited\" evidence; not exported")
    if "emDash" not in mechanics:
        rate = profile["pooled"]["em_dash_per_1k"]
        if rate is not None and 0 < rate <= SPARING_MAX_PER_1K:
            mechanics["emDash"] = "sparing"
    quotes = profile.get("quotes")
    if quotes is None:
        notes.append("quotes: profile has no quote measurement (re-run profile); not exported")
    elif len({v for v in quotes.values() if v}) == 1:
        # check-style.js has one "quotes" key for double marks and apostrophes alike.
        mechanics["quotes"] = next(v for v in quotes.values() if v)
    elif any(quotes.values()):
        notes.append(f"quotes: samples mix styles (double {quotes.get('double')}, "
                     f"single {quotes.get('single')}); not exported")
    style: dict = {"name": name}
    if profile.get("register"):
        style["genre"] = profile["register"]
    if register:
        style["register"] = register
    style["mechanics"] = mechanics
    return {"style": style, "notes": notes}


def written_rules(md: str) -> tuple[list[tuple[str, list]], list[str]]:
    """Split confirmed rules into ones a script can check and ones it can't.

    Checkable means the whole rule is a ban on marks or quoted wording. Anything
    more ("except in titles", "to open with") needs a reader, so it is returned
    as text and never guessed at."""
    checks, manual = [], []
    for heading, lines in md_sections(md).items():
        # None of these hold confirmed rules, and the change log keeps replaced ones.
        if heading.lower().startswith(("change log", "probably never", "noticed once")):
            continue
        never = heading.lower().startswith("never")
        bullets: list[str] = []
        loose = False  # whether the current rule began as a plain line, not a bullet
        for line in lines:
            item = re.match(r"(?:[-*+]|\d+[.)])\s+(.*)", line)
            text = item.group(1) if item else line
            # Evidence may sit on a line or in a bullet of its own, under the rule. Any other
            # plain line continues the rule above, until that rule has its evidence.
            only = re.match(r"[*_\s]*evidence[*_\s]*:", text, re.I)
            done = bullets and CONFIRMED.search(bullets[-1])
            plain = not item and not (done and (loose or CONFIRMED.search(text)))
            loose = not item if not bullets or not (only or plain) else loose
            if bullets and (only or plain):
                bullets[-1] += " " + text
            else:
                bullets.append(text)
        for bullet in bullets:
            bullet = bullet.replace("*", "")
            # Blank out quoted wording first: a ban may quote the word "evidence:".
            label = re.search(r"\bevidence\s*:", QUOTED.sub(lambda m: " " * len(m.group()), bullet), re.I)
            rule = bullet[:label.start()].rstrip(" (—–-").strip() if label else bullet.strip()
            evidence = bullet[label.end():] if label else ""
            if len(re.findall(r"\bevidence\s*:", QUOTED.sub("", bullet), re.I)) > 1:
                manual.append(bullet.strip())  # may hold two rules, so show all of it
            if not label and CONFIRMED.search(rule):
                manual.append(rule)  # confirmed, but not laid out as a rule we can parse
                continue
            if not rule or rule.startswith("<") or not CONFIRMED.search(evidence):
                continue
            if re.search(r"\bprovisional\b", evidence, re.I):
                # "Provisional" and "no longer provisional" look alike here, so a reader decides.
                manual.append(bullet.strip())
                continue
            ban = BAN.fullmatch(rule)
            terms = [t.strip("“”\" ") for t in QUOTED.findall(rule)]
            # In "leverage." the full stop may belong to the sentence or to the ban.
            unclear = any(not t or re.search(r"(?<!\.)[.,]$", t) for t in terms)
            if not ban or unclear or not (never or ban.group("no")):
                manual.append(rule)
                continue
            patterns = [pat for name, pat in BANNED_MARKS if name.search(QUOTED.sub("", rule))]
            for term in terms:
                words = re.escape(term.replace("’", "'"))
                words = words.replace("'", "['’]").replace("\\ ", r"\s+")
                # A mark such as "..." may touch a word; "C++" may not match inside "C++11".
                edges = (r"(?<!\w)", r"(?!\w)") if re.search(r"\w", term) else ("", "")
                patterns.append(re.compile(words.join(edges), re.I))
            checks.append((rule, patterns))
    return checks, manual


def broken_rules(draft: str, md: str) -> dict:
    """Where a draft breaks a confirmed ban. Code is skipped. A hit inside quotes is
    listed apart, because it may be someone else's words or a term the writer chose."""
    checks, manual = written_rules(md)
    # Code and comments in one pass, so "<!--" shown as code doesn't open a comment.
    draft = CODE_OR_COMMENT.sub(" ", draft)
    # Citations go, linked or not: "[1]", "[2, 3](url)", "[^a]". A definition ("[1]: ...") waits.
    draft = re.sub(r"\[(?:\^[^\]\n]{1,200}|\d{1,3}(?:\s*[,;–-]\s*\d{1,3})*)\](?!:)"
                   r"(?:\([^)\n]{0,2000}\)|\[[^\[\]\n]{0,500}\])?", " ", draft)
    # Links become their text first, so "[2024](url)" can't be taken for a citation below.
    # A "!" marks an image only at the start of a word: in "We won![1](url)" it is prose.
    draft = re.sub(r"(\w)?(?:(?<![^\s(\[{])!)?\[([^\[\]\n]{0,500})\](?:\([^)\n]{0,2000}\)|\[[^\[\]\n]{0,500}\])",
                   lambda m: (m.group(1) + " " if m.group(1) else "") + m.group(2), draft)
    for pat in NOT_PROSE:
        draft = pat.sub("", draft)
    draft = re.sub(r"(?m)^\s{0,3}#{1,6}\s+(.*)$", r"\n\1\n", draft)
    # A citation goes, and any other bracket touching a word ends it: "very[1, 2]" is still "very".
    draft = re.sub(r"\[(?:\^[^\]\n]{1,200}|\d[\d\s,;–-]*)\]|(?<=\w)(?=\[)", " ", draft)
    # Emphasis, brackets and tags go, so a phrase that is partly bold or linked still matches.
    draft = re.sub(r"\*+|~~|(?<!\w)_+(?=\w)|(?<=[\w.,;:!?])_+(?!\w)|\[(?=[^\]\n]{0,500}\])|(?<=\w)\]|</?[a-zA-Z][^<>\n]{0,500}>", "", draft)
    draft = unescape(draft)  # "&mdash;" is a dash, and "&amp;" has no semicolon
    broken: list[dict] = []
    quoted: list[dict] = []
    for para in paragraphs(draft):
        speech = [m.span() for m in SPEECH.finditer(para)]
        for rule, patterns in checks:
            for hit in sorted((m for p in patterns for m in p.finditer(para)), key=lambda m: m.start()):
                around = para[max(0, hit.start() - 30):hit.end() + 30].strip()
                inside = any(a <= hit.start() < b for a, b in speech)
                (quoted if inside else broken).append(
                    {"rule": rule, "found": hit.group(), "around": around})
    return {"broken": broken, "quoted": quoted, "checked": [rule for rule, _ in checks], "manual": manual}


def compare(draft: str, profile: dict) -> dict:
    m = measure(draft)
    result = assess(m, profile, m["words"])
    usual = usual_drifts(profile)
    return {**result, "usual_drifts": usual, "exceeds_usual": len(result["drifts"]) > (usual or 0)}


def usual_drifts(profile: dict) -> int | None:
    """How many features the writer's own samples typically drift on when held out.

    One is always allowed. None means too few written samples to tell, or a
    profile from a version that didn't hold samples out."""
    counts = [len(s["holdout_drifts"]) for s in profile.get("samples", {}).values()
              if "holdout_drifts" in s and not s.get("transcript")]
    return max(1, math.ceil(statistics.median(counts))) if len(counts) >= 3 else None


def measured_features(profile: dict) -> list[str]:
    """Skip only what the profile declares unmeasured, so a damaged one still fails."""
    return [k for k in FEATURES if k not in profile.get("unmeasured", ())]


def comparison_ranges(profile: dict, tolerance_words: int) -> dict:
    # One occurrence in a short draft is noise, never a drift on its own: a
    # stray use is not too many, and a missing one is not too few.
    one_use = 1000 / tolerance_words if tolerance_words else 0.0
    ranges = {}
    for key in measured_features(profile):
        lo, hi = profile["ranges"][key]
        if key.endswith("_per_1k"):
            hi = round(max(hi, profile["pooled"][key] + one_use), 2)
            lo = round(max(0.0, min(lo, profile["pooled"][key] - one_use)), 2)
        ranges[key] = [lo, hi]
    return ranges


def assess(m: dict, profile: dict, tolerance_words: int) -> dict:
    ranges = comparison_ranges(profile, tolerance_words)
    drifts = []
    for key in ranges:
        label = FEATURES[key]
        lo, hi = ranges[key]
        val = m[key]
        if val < lo or val > hi:
            drifts.append({"feature": key, "label": label, "draft": val,
                           "profile": profile["pooled"][key], "range": [lo, hi]})
    return {"words": m["words"], "short": m["words"] < MIN_WORDS, "drifts": drifts, "draft": m,
            "unmeasured": profile.get("unmeasured", [])}


def review_edit(before: str, after: str, profile: dict) -> dict:
    """Compare distances from the same acceptable interval on each axis."""
    return review_measurements(measure(before), measure(after), profile)


def review_measurements(old: dict, new: dict, profile: dict) -> dict:
    n = min(old["words"], new["words"])
    if not n:
        raise ValueError("both drafts need prose")
    baseline, revision = (assess(m, profile, n) for m in (old, new))
    bounds = {d["feature"]: d["range"] for d in baseline["drifts"] + revision["drifts"]}
    changes = []
    for key, limits in bounds.items():
        lo, hi = limits

        def distance(value):
            return round(max(lo - value, 0, value - hi), 2)

        a, b = distance(old[key]), distance(new[key])
        if not a:
            status = "introduced"
        elif not b:
            status = "resolved"
        elif b > a:
            status = "worsened"
        elif b < a:
            status = "improved"
        else:
            status = "unchanged"
        crossed = (old[key] < lo and new[key] > hi) or (old[key] > hi and new[key] < lo)
        changes.append({"feature": key, "label": FEATURES[key], "status": status,
                        "overcorrection": crossed,
                        "before": old[key], "after": new[key], "range": limits})
    return {"before_words": old["words"], "after_words": new["words"],
            "short": n < MIN_WORDS, "confidence": profile.get("confidence", "unknown"),
            "changes": changes, "unmeasured": profile.get("unmeasured", []),
            "regressed": any(c["status"] in ("introduced", "worsened") for c in changes)}


def edit_diff(pairs: list[tuple[str, str]]) -> dict:
    """Report what a writer's own edits changed across (AI draft, sent) pairs."""
    moves = {}
    for key, label in FEATURES.items():
        moved = []
        for before, after in pairs:
            b, a = measure(before)[key], measure(after)[key]
            floor = DIFF_MIN_RATE if key.endswith("_per_1k") else DIFF_MIN_REL * max(b, a)
            moved.append(a - b if abs(a - b) > floor else 0.0)
        deltas = [measure(after)[key] - measure(before)[key] for before, after in pairs]
        down = sum(1 for d in moved if d < 0)
        up = sum(1 for d in moved if d > 0)
        if down or up:
            moves[key] = {"label": label, "mean_change": round(statistics.mean(deltas), 2),
                          "pairs_down": down, "pairs_up": up}
    cut, added = Counter(), Counter()
    for before, after in pairs:
        b = Counter(w.lower() for w in WORD.findall(" ".join(paragraphs(before))))
        a = Counter(w.lower() for w in WORD.findall(" ".join(paragraphs(after))))
        keep = (lambda w: not w.isdigit() and w not in STOPWORDS)
        cut.update(w for w in b if w not in a and keep(w))
        added.update(w for w in a if w not in b and keep(w))
    return {"pairs": len(pairs), "features": moves,
            "words_cut": cut.most_common(15), "words_added": added.most_common(15)}


def edit_observation(before: str, after: str) -> tuple[str, str, dict]:
    """Keep numeric evidence only. Whitespace-only copies count once."""
    old, new = measure(before), measure(after)
    words = min(old["words"], new["words"])
    if not words:
        raise ValueError("both drafts need prose")
    changes = {}
    for key in FEATURES:
        delta = round(new[key] - old[key], 2)
        if key.endswith("_per_1k"):
            floor = max(DIFF_MIN_RATE, round(1000 / words, 2))
        else:
            floor = DIFF_MIN_REL * max(old[key], new[key])
        if abs(delta) > floor:
            changes[key] = delta

    def fingerprint(text):
        normalized = " ".join(" ".join(paragraphs(text)).split())
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    return fingerprint(before), fingerprint(after), changes


def learn(pairs: list[tuple[str, str]], register: str, history: str | None = None) -> dict:
    """Suggest preferences from independent, unanimous edits in one register."""
    register = register.strip()
    if not register or (not pairs and not history):
        raise ValueError("learn needs a register and either edit pairs or a history")
    observations = [edit_observation(*pair) for pair in pairs]
    if history is not None and not history.endswith(".voice.sqlite3"):
        raise ValueError("use a dedicated history ending in .voice.sqlite3")
    if history and not pairs and not os.path.isfile(history):
        raise ValueError("history does not exist; supply edit pairs to create it")
    db = sqlite3.connect(history or ":memory:")
    try:
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS edits_v1 (
                genre TEXT NOT NULL, draft TEXT NOT NULL, published TEXT NOT NULL,
                changes TEXT NOT NULL, PRIMARY KEY (genre, draft), UNIQUE (genre, published))""")
            for draft, published, changes in observations:
                db.execute("INSERT OR IGNORE INTO edits_v1 VALUES (?, ?, ?, ?)",
                           (register, draft, published, json.dumps(changes)))
            rows = [json.loads(row[0]) for row in db.execute(
                "SELECT changes FROM edits_v1 WHERE genre = ?", (register,))]
            added = db.total_changes
    finally:
        db.close()
    proposals = []
    if len(rows) >= 3:
        for key, label in FEATURES.items():
            shifts = [row.get(key, 0) for row in rows]
            if min(shifts) > 0 or max(shifts) < 0:
                direction = "increase" if shifts[0] > 0 else "decrease"
                median = round(statistics.median(shifts), 2)
                proposals.append({"feature": key, "direction": direction,
                                  "median_change": median,
                                  "evidence": f"writer edited — {label} {direction}d "
                                              f"in {len(rows)} of {len(rows)} pairs "
                                              f"(median change {median:+})."})
    return {"register": register, "pairs": len(rows), "added": added,
            "duplicates": len(observations) - added, "proposals": proposals}


def we_note(draft: str, items: list[dict]) -> str | None:
    """Explain a low first-person rate on a piece told as "we", which no edit should "fix"."""
    low = any(d["feature"] == "first_person_per_1k" and d.get("draft", d.get("after")) < d["range"][0]
              for d in items)
    uses = len(WE.findall(prose(draft)))
    if not low or uses < 2:
        return None
    return (f'note: this draft says "we" or "our" {uses} times, and first person counts only I/me/my. '
            'Expect that drift on a "we" piece.')


def utf8_output() -> None:
    """Print UTF-8 whatever the locale. A redirected stream on Windows defaults to
    the ANSI code page, which can't encode the arrow in an edit report."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors=stream.errors)


def read(path: str) -> str:
    try:
        if path == "-":
            # Decode the bytes: text stdin would follow the locale and misread curly
            # quotes and dashes, which changes the measurements without an error.
            text = sys.stdin.buffer.read().decode("utf-8")
        else:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
    except UnicodeDecodeError:
        text = None
    # UTF-16 without a byte order mark decodes as UTF-8 with a NUL beside each letter.
    if text is None or "\0" in text:
        name = "piped text" if path == "-" else path
        raise ValueError(f"{name} is not UTF-8; save or convert it as UTF-8 first")
    return text


def main(argv: list[str] | None = None) -> int:
    utf8_output()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("profile", help="measure samples and write a profile")
    p.add_argument("samples", nargs="*")
    p.add_argument("--transcript", action="append", default=[], metavar="FILE",
                   help="dictated or transcribed sample; measures word choice only (repeatable)")
    p.add_argument("--out", help="write JSON here instead of stdout")
    p.add_argument("--register", help="label for this profile, e.g. newsletter or linkedin")
    c = sub.add_parser("compare", help="compare a draft to a profile")
    c.add_argument("draft")
    c.add_argument("--profile", required=True)
    c.add_argument("--before", help="original draft; exit 1 only for new or worsened drift")
    c.add_argument("--json", action="store_true")
    o = sub.add_parser("overlap", help="find sample wording copied into a draft")
    o.add_argument("draft")
    o.add_argument("samples", nargs="+")
    o.add_argument("--source", help="brief or original draft; wording found there is allowed")
    o.add_argument("--json", action="store_true")
    r = sub.add_parser("rules", help="find where a draft breaks a confirmed ban in voice.md")
    r.add_argument("draft")
    r.add_argument("voice", help="voice.md, where the confirmed rules are")
    r.add_argument("--json", action="store_true")
    learn_parser = sub.add_parser("learn", help="propose voice preferences from the writer's edits")
    learn_parser.add_argument("files", nargs="*", help="pairs of draft and writer-edited final")
    learn_parser.add_argument("--register", required=True)
    learn_parser.add_argument("--history", help="optional local history ending in .voice.sqlite3")
    learn_parser.add_argument("--json", action="store_true")
    d = sub.add_parser("diff", help="what the writer's edits changed: AI draft, sent version, ...")
    d.add_argument("files", nargs="+", help="pairs: draft1 sent1 [draft2 sent2 ...]")
    d.add_argument("--json", action="store_true")
    e = sub.add_parser("export-style", help="write an avoid-ai-writing --style config")
    e.add_argument("profile", help="voice.json from `profile`")
    e.add_argument("--md", help="voice.md with the summary and confirmed absences "
                                "(default: the .md beside the profile, if it exists)")
    e.add_argument("--out", help="write JSON here instead of stdout")
    args = ap.parse_args(argv)
    if args.cmd in ("diff", "learn") and len(args.files) % 2:
        print(f"error: {args.cmd} needs pairs of files (AI draft, then the version you sent)",
              file=sys.stderr)
        return 2
    try:
        if args.cmd == "learn":
            files = [read(f) for f in args.files]
            report = learn(list(zip(files[::2], files[1::2])), args.register, args.history)
            if args.json:
                print(json.dumps(report, indent=2, ensure_ascii=False))
            else:
                print(f"{report['register']}: {report['pairs']} pairs, {report['added']} added, "
                      f"{report['duplicates']} duplicates skipped. Profile unchanged.")
                for item in report["proposals"]:
                    print(f"Review preference: {item['evidence']}")
                if not report["proposals"]:
                    print("No proposal. A change must recur in every pair across at least three pairs.")
            return 0
        if args.cmd == "profile":
            # samples/*.md often sweeps up a file also passed with --transcript.
            spoken = {os.path.realpath(t) for t in args.transcript}
            paths = [s for s in args.samples if os.path.realpath(s) not in spoken] + args.transcript
            if not paths:
                raise ValueError("profile needs at least one sample")
            prof = build_profile({s: read(s) for s in paths}, args.register, set(args.transcript))
            for name, match in prof["duplicates"].items():
                print(f"warning: {name} repeats {match}; left out of the profile.", file=sys.stderr)
            if prof["unmeasured"]:
                print("note: transcripts only. Sentence, paragraph and punctuation habits are "
                      "not measured; add written samples for those.", file=sys.stderr)
            for w in prof["warnings"]:
                print(f"warning: {w}", file=sys.stderr)
            out = json.dumps(prof, indent=2, ensure_ascii=False)
            if args.out:
                with open(args.out, "w", encoding="utf-8") as fh:
                    fh.write(out + "\n")
                print(f"wrote {args.out}: {prof['pooled']['words']} words from "
                      f"{len(prof['samples'])} samples, confidence {prof['confidence']}")
            else:
                print(out)
            return 0
        if args.cmd == "export-style":
            profile = json.loads(read(args.profile))
            md_path = args.md
            if md_path is None:
                guess = re.sub(r"\.json$", "", args.profile) + ".md"
                md_path = guess if os.path.exists(guess) else None
            if md_path is None:
                print("note: no voice.md found; exporting measurements only "
                      "(no never rules, no register). Pass --md.", file=sys.stderr)
            res = export_style(profile, read(md_path) if md_path else None)
            for n in res["notes"]:
                print(f"note: {n}", file=sys.stderr)
            out = json.dumps(res["style"], indent=2, ensure_ascii=False)
            if args.out:
                with open(args.out, "w", encoding="utf-8") as fh:
                    fh.write(out + "\n")
                print(f"wrote {args.out}: mechanics {json.dumps(res['style']['mechanics'])}")
            else:
                print(out)
            return 0
        if args.cmd == "overlap":
            draft = read(args.draft)
            if not plain_words(prose(draft)):
                raise ValueError(f"no words in {args.draft}")
            found = overlap(draft, {s: read(s) for s in args.samples},
                            read(args.source) if args.source else "")
            if args.json:
                print(json.dumps({"overlaps": found}, indent=2, ensure_ascii=False))
            else:
                for item in found:
                    print(f"copied from {', '.join(item['samples'])}: \"{item['text']}\"")
                if not found:
                    print(f"No run of {OVERLAP_RUN} or more words is shared with a sample.")
            return int(bool(found))
        if args.cmd == "rules":
            draft = read(args.draft)
            if not re.search(r"\w", draft):  # any script, and headings count
                raise ValueError(f"no words in {args.draft}")
            res = broken_rules(draft, read(args.voice))
            if args.json:
                print(json.dumps(res, indent=2, ensure_ascii=False))
                return int(bool(res["broken"]))
            for item in res["broken"]:
                print(f"broken: {item['rule']} Found \"{item['found']}\" in: {item['around']}")
            if not res["broken"]:
                print(f"No breaks found. Rules checked: {len(res['checked'])}.")
            for item in res["quoted"]:
                print(f"inside quotes, leave it if someone else said it: {item['rule']} "
                      f"Found \"{item['found']}\" in: {item['around']}")
            for rule in res["manual"]:
                print(f"check by reading: {rule}")
            return int(bool(res["broken"]))
        if args.cmd == "diff":
            files = [read(f) for f in args.files]
            empty = [f for f, t in zip(args.files, files) if not measure(t)["words"]]
            if empty:
                raise ValueError(f"no words in {', '.join(empty)}")
            res = edit_diff(list(zip(files[::2], files[1::2])))
            if args.json:
                print(json.dumps(res, indent=2, ensure_ascii=False))
                return 0
            print(f"{res['pairs']} pair(s). Positive change = the writer added more of it.")
            for v in res["features"].values():
                print(f"{v['label']}: mean change {v['mean_change']:+} "
                      f"(down in {v['pairs_down']}, up in {v['pairs_up']} of {res['pairs']})")
            if res["words_cut"]:
                print("words cut: " + ", ".join(f"{w} ({n})" for w, n in res["words_cut"]))
            if res["words_added"]:
                print("words added: " + ", ".join(f"{w} ({n})" for w, n in res["words_added"]))
            return 0
        profile = json.loads(read(args.profile))
        draft = read(args.draft)
        if args.before is not None:
            review = review_edit(read(args.before), draft, profile)
            if args.json:
                print(json.dumps(review, indent=2, ensure_ascii=False))
            else:
                if review["short"]:
                    print(f"note: measurements are noisy under {MIN_WORDS} words.")
                if review["confidence"] == "low":
                    print("note: low-confidence profile.")
                if profile.get("unmeasured"):
                    print(TRANSCRIPT_NOTE)
                for item in review["changes"]:
                    lo, hi = item["range"]
                    status = item["status"] + (", still outside" if item["status"] == "improved" else "")
                    print(f"{status}: {item['label']}: "
                          f"{item['before']} → {item['after']} (range {lo}–{hi})")
                    if item["overcorrection"]:
                        print("  possible overcorrection: crossed the entire profile range.")
                note = we_note(draft, [c for c in review["changes"] if c["status"] != "resolved"])
                if note:
                    print(note)
                if not review["changes"]:
                    print("Both drafts are within the measured ranges.")
            return int(review["regressed"])
        if not measure(draft)["words"]:
            raise ValueError(f"no words in {args.draft}")
        result = compare(draft, profile)
    except (OSError, ValueError, KeyError, sqlite3.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        if result["short"]:
            print(f"note: draft is {result['words']} words; measurements are noisy under {MIN_WORDS}.")
        if profile.get("confidence") == "low":
            print("note: low-confidence profile.")
        if profile.get("unmeasured"):
            print(TRANSCRIPT_NOTE)
        if not result["drifts"]:
            print("Every measured feature is inside the profile's range.")
        for d in result["drifts"]:
            print(f"drift: {d['label']}: draft {d['draft']}, profile {d['profile']} "
                  f"(range {d['range'][0]}–{d['range'][1]})")
        note = we_note(draft, result["drifts"])
        if note:
            print(note)
        if result["drifts"] and result["usual_drifts"]:
            print(f"{len(result['drifts'])} drifting; this profile allows up to "
                  f"{result['usual_drifts']} (the writer's typical held-out sample, or one if that is lower), so this is "
                  f"{'more than expected' if result['exceeds_usual'] else 'within the expected variation'}.")
    return int(result["exceeds_usual"])


if __name__ == "__main__":
    sys.exit(main())
