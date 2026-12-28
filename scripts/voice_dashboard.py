"""Build a local, self-contained voice report from a profile and one or two drafts."""
from __future__ import annotations

import argparse
import json
import math
from html import escape
from pathlib import Path
from string import Template

from voice_stats import (MIN_WORDS, comparison_ranges, measure, measured_features, review_measurements,
                         utf8_output)


# Display labels and units for the same features as compare. No additional scores.
LABELS = {
    "sentence_mean": ("Sentence length", "words per sentence"),
    "sentence_spread": ("Sentence variation", "standard deviation in words"),
    "paragraph_mean": ("Paragraph length", "sentences per paragraph"),
    "contraction_per_1k": ("Contractions", "per 1,000 words"),
    "first_person_per_1k": ("First person", "I, me, my, myself, mine per 1,000"),
    "second_person_per_1k": ("Second person", "you, your, yours, yourself per 1,000"),
    "question_per_1k": ("Questions", "per 1,000 words"),
    "exclaim_per_1k": ("Exclamations", "per 1,000 words"),
    "em_dash_per_1k": ("Em dashes", "per 1,000 words"),
    "semicolon_per_1k": ("Semicolons", "per 1,000 words"),
    "colon_per_1k": ("Colons", "per 1,000 words"),
    "paren_per_1k": ("Parentheticals", "per 1,000 words"),
}


def number(value):
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def rail(low, high, average, before, draft):
    """All rails start at zero. Pad both ends to fit the markers."""
    limit = max(high, average, before or 0, draft) or 1

    def pos(value):
        return 3 + 94 * value / limit

    markers = [f'<i class="band" style="left:{pos(low):.3f}%;width:{pos(high)-pos(low):.3f}%"></i>',
               f'<i class="average" style="left:{pos(average):.3f}%"></i>']
    if before is not None:
        markers.append(f'<i class="old" style="left:{pos(before):.3f}%"></i>')
    markers.append(f'<i class="current" style="left:{pos(draft):.3f}%"></i>')
    return '<div class="rail" aria-hidden="true">' + "".join(markers) + '</div>'


def render(profile: dict, draft: str, before: str | None = None) -> str:
    new = measure(draft)
    old = measure(before) if before is not None else None
    n = min(new["words"], old["words"]) if old else new["words"]
    if not n:
        raise ValueError("every draft must contain prose")
    if not isinstance(profile, dict) or not isinstance(profile.get("samples"), dict):
        raise ValueError("expected a voice.json profile")
    pooled = profile["pooled"]
    if not isinstance(pooled["words"], int) or pooled["words"] < 1:
        raise ValueError("empty profile")
    for key in measured_features(profile):
        lo, hi = profile["ranges"][key]
        if not all(type(x) in (int, float) and math.isfinite(x) and x >= 0
                   for x in (lo, hi, pooled[key])) or lo > hi:
            raise ValueError(f"invalid profile values for {key}")
    limits = comparison_ranges(profile, n)
    changes = {}
    if old:
        report = review_measurements(old, new, profile)
        changes = {item["feature"]: item for item in report["changes"]}

    notes = []
    if profile.get("confidence") != "normal":
        notes.append("Limited profile evidence. Aim for at least three samples and 1,500 words in one register.")
    if profile.get("warnings"):
        notes.append("Some samples may belong to another register. Review the calibration warnings.")
    if n < MIN_WORDS:
        notes.append(f"Measurements below {MIN_WORDS} words can vary sharply.")
    if profile.get("unmeasured"):
        notes.append("Built from transcripts, so rhythm and punctuation are not measured.")
    rows, warnings = [], []
    for key, (label, unit) in LABELS.items():
        if key not in limits:
            continue
        lo, hi = limits[key]
        current = new[key]
        prior = old[key] if old else None
        outside = current < lo or current > hi
        change = changes.get(key, {})
        status = change.get("status", "outside" if outside else "within")
        text = {"within": "In range", "outside": "Outside range", "introduced": "New drift",
                "resolved": "Back in range", "unchanged": "Still outside", "improved": "Closer",
                "worsened": "Farther away"}[status]
        if change.get("overcorrection"):
            text = "Overshot"
            warnings.append(f"{label} went from {number(prior)} to {number(current)} {unit}, "
                            f"crossing both ends of the {number(lo)}–{number(hi)} range.")
        previous = f'<span class="before">{number(prior)}</span>' if old else ""
        group = "outside" if outside else "within"
        row = f"""<li class="metric {group}" data-status="{status}">
            <div class="label">{label}<small>{unit}</small></div>
            {rail(lo, hi, pooled[key], prior, current)}
            <span class="typical">{number(pooled[key])}<small>{number(lo)}–{number(hi)}</small></span>
            {previous}<strong class="draft">{number(current)}</strong>
            <span class="status">{text}</span></li>"""
        rows.append((outside, row))
    outside = sum(flag for flag, _ in rows)
    register = profile.get("register") or "Unspecified register"
    if not isinstance(register, str):
        raise ValueError("expected a register name")
    words = f'{new["words"]:,} words'
    if old:
        words = f'{old["words"]:,} → ' + words
    notice = ""
    if warnings:
        notice = ('<aside><h2>Possible overcorrection</h2>' +
                  "".join(f"<p>{sentence}</p>" for sentence in warnings) +
                  "<p>Compare the passages in context before making another edit.</p></aside>")
    template = Template(Path(__file__).with_name("dashboard.html").read_text(encoding="utf-8"))
    return template.substitute(
        mode="revision" if old else "single", register=escape(register),
        samples=len(profile["samples"]), words=words, evidence=f'{pooled["words"]:,}',
        note=" ".join(notes), notice=notice, count=len(rows), within=len(rows) - outside,
        outside=outside, rows="".join(row for _, row in rows),
        draft_label="After" if old else "Draft",
        legend='<span><i class="old"></i>Before</span>' if old else "",
        prior_heading='<span class="before">Before</span>' if old else "",
    )


def main():
    utf8_output()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("draft", type=Path)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--before", type=Path, help="optional original for an edit review")
    parser.add_argument("--out", type=Path, required=True, help="new .html report")
    args = parser.parse_args()
    try:
        if args.out.suffix.lower() != ".html":
            raise ValueError("--out needs an .html filename")
        html = render(json.loads(args.profile.read_text(encoding="utf-8")),
                      args.draft.read_text(encoding="utf-8"),
                      args.before.read_text(encoding="utf-8") if args.before else None)
        with args.out.open("x", encoding="utf-8") as report:
            report.write(html)
    except (OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
        parser.error(str(exc))
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
