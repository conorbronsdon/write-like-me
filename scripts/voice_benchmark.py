"""Prepare offline blind reading packets and score returned ballots."""
from __future__ import annotations

import argparse
import json
import secrets
import sys
from collections import Counter
from html import escape
from pathlib import Path

from voice_stats import build_profile, compare, measure, review_edit, utf8_output

ARMS = {"recognize_generic": ("original", "generic"),
        "recognize_personalized": ("original", "personalized"),
        "preference": ("personalized", "generic"),
        # Same samples, no skill: does the profile beat simply pasting them in?
        "preference_vs_prompt": ("personalized", "prompted")}


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def check_pass_mark(mark, prompted, most_votes):
    """The bar for beating the prompt is fixed in the manifest, before any votes."""
    if not prompted:
        if mark is not None:
            raise ValueError("pass_mark needs a prompted variant to judge")
        return
    if not isinstance(mark, dict) or set(mark) != {"share", "min_decisive"}:
        raise ValueError("prompted variants need a pass_mark with share and min_decisive")
    share, votes = mark["share"], mark["min_decisive"]
    if type(share) not in (int, float) or not 0.5 < share <= 1:
        raise ValueError("pass_mark share must be above 0.5 and at most 1")
    if type(votes) is not int or votes < 1:
        raise ValueError("pass_mark min_decisive must be a positive whole number")
    if votes > most_votes:
        raise ValueError(f"pass_mark min_decisive is {votes}, but this study can collect "
                         f"at most {most_votes} votes per model; add readers or cases")


def prepare(manifest):
    spec = load(manifest)

    def read(name):
        s = (Path(manifest).parent / name).read_text(encoding="utf-8").strip()
        if not measure(s)["words"]:
            raise ValueError(f"no prose in {name}")
        return s

    def normalized(text):
        return " ".join(text.casefold().split())

    refs = [read(path) for path in spec["references"]]
    used = {normalized(s) for s in refs}
    if len(used) != len(refs) or len(refs) < 2:
        raise ValueError("supply at least two distinct references")
    profile = build_profile({str(i): s for i, s in enumerate(refs)}, spec["register"])
    cases = {}
    metrics = []
    models = None
    for case in spec["cases"]:
        name = case["id"]
        original = read(case["original"])
        if not name or name in cases or normalized(original) in used:
            raise ValueError("use unique case IDs and held-out originals")
        used.add(normalized(original))
        if models is None:
            models = set(case["models"])
        if not models or set(case["models"]) != models:
            raise ValueError("every case needs the same nonempty model set")
        cases[name] = {}
        for model, paths in case["models"].items():
            texts = {"original": original, "generic": read(paths["generic"]),
                     "personalized": read(paths["personalized"])}
            if "prompted" in paths:
                texts["prompted"] = read(paths["prompted"])
            # Only a pair that readers compare has to differ.
            if any(a in texts and b in texts and normalized(texts[a]) == normalized(texts[b])
                   for a, b in ARMS.values()):
                raise ValueError(f"identical variants in {name}, {model}")
            cases[name][model] = texts
            metrics.append({"case": name, "model": model,
                            "words": {k: measure(v)["words"] for k, v in texts.items()},
                            "drifts": {k: [d["feature"] for d in compare(v, profile)["drifts"]]
                                       for k, v in texts.items()},
                            "generic_to_personalized": review_edit(
                                texts["generic"], texts["personalized"], profile)})
    if not cases:
        raise ValueError("no cases")
    everything = [texts for variants in cases.values() for texts in variants.values()]
    if len({"prompted" in texts for texts in everything}) != 1:
        raise ValueError("give every case and model a prompted variant, or none")
    for texts in everything:
        if any(normalized(texts[k]) in used for k in texts if k != "original"):
            raise ValueError("a candidate duplicates a reference or original")
    return refs, cases, metrics, spec.get("pass_mark")


def render(token, refs, trials, preference):
    question = ("Which passage sounds more like the reference writer?" if preference
                else "Which passage is the writer’s original?")
    body = "".join(f"<details open><summary>Reference {i}</summary><p>{escape(t)}</p></details>"
                   for i, t in enumerate(refs, 1))
    for i, (left, right) in enumerate(trials, 1):
        body += f'<fieldset><legend>Pair {i}</legend><div class="pair">'
        for side, text in zip("AB", (left, right)):
            body += f'<article><b>{side}</b><p>{escape(text)}</p></article>'
        body += f'</div><h2>{question}</h2>'
        for key, label in [("A", "A"), ("B", "B"), ("unsure", "Can’t tell")]:
            body += f'<label><input required type="radio" name="q{i}" value="{key}"> {label}</label>'
        body += '<textarea aria-label="Reason" placeholder="What influenced your choice? (optional)"></textarea></fieldset>'
    template = Path(__file__).with_name("ballot.html").read_text(encoding="utf-8")
    return template.replace("TOKEN", token).replace("CONTENT", body)


def build(manifest, out, readers):
    if readers < 1:
        raise ValueError("readers must be positive")
    refs, cases, metrics, mark = prepare(manifest)
    prompted = all("prompted" in texts for v in cases.values() for texts in v.values())
    check_pass_mark(mark, prompted, readers * len(cases))
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    rng = secrets.SystemRandom()
    packets = {}
    for model in next(iter(cases.values())):
        for arm, options in ARMS.items():
            if "prompted" in options and not prompted:
                continue
            for _ in range(readers):
                token = secrets.token_hex(12)
                ids = list(cases)
                rng.shuffle(ids)
                trials, key = [], []
                for name in ids:
                    sides = list(options)
                    rng.shuffle(sides)
                    trials.append([cases[name][model][s] for s in sides])
                    key.append({"case": name, "A": sides[0], "B": sides[1]})
                packets[token] = {"arm": arm, "model": model, "trials": key}
                if "prompted" in options:
                    packets[token]["pass_mark"] = mark
                (out / f"{token}.html").write_text(render(token, refs, trials, arm.startswith("preference")),
                                                    encoding="utf-8")
    save(out / "private-key.json", packets)
    save(out / "measurements.json", metrics)
    print(f"Prepared {len(packets)} packets. Give each reader only one HTML file.")


def score(key, files):
    packets = load(key)
    counts, seen, comments, by_case, marks = {}, set(), [], {}, {}
    for packet in packets.values():
        group = (packet["model"], packet["arm"])
        counts.setdefault(group, Counter())["invited"] += 1
        marks[group] = packet.get("pass_mark")
    for path in files:
        response = load(path)
        token = response["packet"]
        if token in seen or token not in packets:
            raise ValueError("duplicate or unknown packet")
        seen.add(token)
        packet = packets[token]
        model, arm = packet["model"], packet["arm"]
        group = counts[model, arm]
        group["returned"] += 1
        answers = response["answers"]
        if not isinstance(answers, list) or len(answers) != len(packet["trials"]):
            raise ValueError("incomplete ballot")
        for trial, answer in zip(packet["trials"], answers):
            choice = answer["choice"]
            reason = answer.get("reason", "")
            if choice not in ("A", "B", "unsure") or not isinstance(reason, str):
                raise ValueError("invalid answer")
            outcome = trial.get(choice, "unsure")
            group[outcome] += 1
            by_case.setdefault((model, arm, trial["case"]), Counter())[outcome] += 1
            if reason:
                comments.append({"model": model, "arm": arm, "case": trial["case"],
                                 "choice": outcome, "reason": reason})
    results = []
    for (model, arm), group in counts.items():
        first, second = ARMS[arm]
        decisive = group[first] + group[second]
        measure_name = "personalized_preference" if arm.startswith("preference") else "recognition_accuracy"
        results.append({"model": model, "arm": arm, "packets": group["invited"],
                        "returned": group["returned"], first: group[first], second: group[second],
                        "unsure": group["unsure"], "decisive": decisive,
                        measure_name: round(group[first] / decisive, 4) if decisive else None})
        mark = marks[model, arm]
        if mark:
            # None means too few votes to call it either way, not a failure.
            passed = (group[first] / decisive >= mark["share"]
                      if decisive >= mark["min_decisive"] else None)
            results[-1].update(pass_mark=mark, passed=passed)
    breakdown = [{"model": model, "arm": arm, "case": case,
                  **{choice: votes[choice] for choice in (*ARMS[arm], "unsure")}}
                 for (model, arm, case), votes in by_case.items()]
    return {"results": results, "by_case": breakdown, "comments": comments}


def main():
    utf8_output()
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="cmd", required=True)
    b = commands.add_parser("build")
    b.add_argument("manifest", type=Path)
    b.add_argument("out", type=Path)
    b.add_argument("--readers", type=int, default=1, help="per model and comparison")
    s = commands.add_parser("score")
    s.add_argument("key", type=Path)
    s.add_argument("responses", nargs="+", type=Path)
    args = parser.parse_args()
    try:
        if args.cmd == "build":
            build(args.manifest, args.out, args.readers)
        else:
            print(json.dumps(score(args.key, args.responses), indent=2, ensure_ascii=False))
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
