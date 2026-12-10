"""Score questionnaires or explicitly labeled simulation data; keep reports separate."""

import argparse
import csv
import json
from pathlib import Path
from statistics import mean


def score_answers(answers):
    if len(answers) != 10 or any(type(x) is not int or not 1 <= x <= 5 for x in answers):
        raise ValueError("Wymagane jest dokładnie 10 całkowitych odpowiedzi w zakresie 1–5.")
    return 2.5 * sum(x - 1 if i % 2 == 0 else 5 - x for i, x in enumerate(answers))


def score(path):
    rows = list(csv.DictReader(Path(path).open(encoding="utf-8-sig", newline="")))
    results = []
    seen = set()
    for row in rows:
        if not any(row.get(f"q{i}", "").strip() for i in range(1, 11)):
            continue
        pid = row["participant"].strip()
        if not pid or pid in seen:
            raise ValueError("Identyfikatory uczestników muszą być niepuste i unikalne.")
        seen.add(pid)
        answers = [int(row[f"q{i}"]) for i in range(1, 11)]
        value = score_answers(answers)
        results.append({"participant": pid, "sus": value})
    return {
        "participants": len(results),
        "mean_sus": mean(x["sus"] for x in results) if results else None,
        "meets_minimum_participants": len(results) >= 5,
        "results": results,
        "status": "measured" if len(results) >= 5 else "requires_real_participants",
    }


def simulate(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("kind") != "simulation":
        raise ValueError("Dane muszą być jawnie oznaczone jako simulation.")
    results = []
    seen = set()
    for row in data["profiles"]:
        profile = row["profile"].strip()
        if not profile or profile in seen:
            raise ValueError("Identyfikatory profili muszą być niepuste i unikalne.")
        seen.add(profile)
        answers = row["answers"]
        value = score_answers(answers)
        odd = sum(x - 1 for x in answers[::2])
        even = sum(5 - x for x in answers[1::2])
        results.append({"profile": profile, "answers": answers, "odd_sum": odd, "even_sum": even, "sus": value})
    average = mean(x["sus"] for x in results) if results else None
    return {
        "status": "simulation",
        "source": str(path),
        "description": data["description"],
        "real_participants": 0,
        "simulated_profiles": len(results),
        "mean_sus": average,
        "simulated_mean_at_least_68": average >= 68 if average is not None else None,
        "meets_minimum_participants": False,
        "meets_usability_requirement": False,
        "results": results,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("input", nargs="?", help="CSV z ankietami albo JSON z profilami dla --simulate.")
    p.add_argument("--simulate", action="store_true", help="Oblicz symulację bez zmiany raportu badania uczestników.")
    args = p.parse_args()
    if args.simulate:
        result = simulate(args.input or "data/sus_simulation.json")
        out = Path("reports/sus_simulation.json")
    else:
        result = score(args.input or "data/sus_responses.csv")
        out = Path("reports/sus.json")
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
