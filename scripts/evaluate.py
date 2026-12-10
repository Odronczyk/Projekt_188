"""Run frozen benchmark, independent NLU tests and dialogue completion tests."""

import csv
import hashlib
import json
import platform
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path
from sklearn.metrics import confusion_matrix, f1_score
from app.dialogue import DialogueManager
from app.nlu import parse
from app.store import Store

ROOT = Path(__file__).resolve().parents[1]


def evaluate():
    spec = json.loads((ROOT / "data/benchmark.json").read_text(encoding="utf-8"))
    today = date.fromisoformat(spec["reference_date"])
    rows = []
    for case in spec["cases"]:
        row = dict(case)
        for mode in ("baseline", "clarify"):
            with tempfile.TemporaryDirectory() as tmp:
                store = Store(Path(tmp) / "db.sqlite3")
                session = store.create_session(mode, "formal")
                dm = DialogueManager(store, lambda: today)
                for slots in case["setup"]:
                    store.execute(session["id"], "create", slots)
                for message in case["context"]:
                    dm.reply(session["id"], session["token"], message)
                r = dm.reply(session["id"], session["token"], case["input"])
                row[mode] = {
                    "action": r["action"],
                    "reply": r["reply"],
                    "missing": r["missing"],
                    "guessed": r["guessed"],
                    "correct": r["action"] == case["expected_action"],
                    "targeted": set(case["expected_missing"]).issubset(r["missing"]),
                }
                store.close()
        rows.append(row)
    summary = {}
    for mode in ("baseline", "clarify"):
        need = [r for r in rows if r["expected_action"] == "clarify"]
        clear = [r for r in rows if r["expected_action"] != "clarify"]
        asked = [r for r in rows if r[mode]["action"] == "clarify"]
        tp = sum(r[mode]["action"] == "clarify" for r in need)
        summary[mode] = {
            "accuracy": sum(r[mode]["correct"] for r in rows) / len(rows),
            "clarification_recall": tp / len(need),
            "clarification_precision": tp / len(asked) if asked else 0,
            "unnecessary_question_rate": sum(r[mode]["action"] == "clarify" for r in clear) / len(clear),
            "guess_rate": sum(bool(r[mode]["guessed"]) for r in need) / len(need),
            "targeted_clarification_rate": sum(r[mode]["targeted"] and r[mode]["action"] == "clarify" for r in need) / len(need),
            "n_needs_clarification": len(need),
            "n_clear": len(clear),
        }
    categories = {}
    for category in sorted({r["category"] for r in rows}):
        subset = [r for r in rows if r["category"] == category]
        categories[category] = {"count": len(subset)} | {m: sum(r[m]["correct"] for r in subset) / len(subset) for m in summary}
    test = json.loads((ROOT / "data/intent_test.json").read_text(encoding="utf-8"))
    gold = [r["intent"] for r in test]
    pred = [parse(r["text"], today)["intent"] for r in test]
    labels = sorted(set(gold + pred))
    entities = json.loads((ROOT / "data/entity_test.json").read_text(encoding="utf-8"))
    tp = fp = fn = 0
    for row in entities:
        expected = set(row["entities"].items())
        actual = set(parse(row["text"], today)["entities"].items())
        tp += len(expected & actual)
        fp += len(actual - expected)
        fn += len(expected - actual)
    completed = turn_errors = total_turns = 0
    dialogues = json.loads((ROOT / "data/dialogues.json").read_text(encoding="utf-8"))
    dialogue_results = []
    for d in dialogues:
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "db.sqlite3")
            s = store.create_session()
            dm = DialogueManager(store, lambda: today)
            ok = True
            for turn in d["turns"]:
                reply = dm.reply(s["id"], s["token"], turn["text"])
                error = reply["action"] != turn["expected"]
                turn_errors += error
                total_turns += 1
                ok = ok and not error
            ok = ok and len(store.bookings(s["id"])) == d["expected_bookings"]
            completed += ok
            dialogue_results.append({"id": d["id"], "completed": ok})
            store.close()
    report = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "reference_date": today.isoformat(),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "dataset_sha256": hashlib.sha256((ROOT / "data/benchmark.json").read_bytes()).hexdigest(),
        "total": len(rows),
        "provenance": spec["provenance"],
        "summary": summary,
        "categories": categories,
        "nlu": {
            "intent_macro_f1": f1_score(gold, pred, average="macro"),
            "n_intent_tests": len(gold),
            "entity_exact_value_micro_f1": 2 * tp / (2 * tp + fp + fn),
            "entity_tp": tp,
            "entity_fp": fp,
            "entity_fn": fn,
            "labels": labels,
            "confusion_matrix": confusion_matrix(gold, pred, labels=labels).tolist(),
            "errors": [r | {"predicted": p} for r, p in zip(test, pred) if r["intent"] != p],
        },
        "dialogue": {
            "tcr": completed / len(dialogues),
            "ter": turn_errors / total_turns,
            "n_dialogues": len(dialogues),
            "n_turns": total_turns,
            "results": dialogue_results,
        },
        "sus": {"status": "requires_real_participants", "value": None},
        "cases": rows,
    }
    out = ROOT / "reports"
    out.mkdir(exist_ok=True)
    (out / "evaluation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    with (out / "benchmark_results.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["id", "category", "input", "expected_action", "mode", "action", "correct", "reply"])
        writer.writeheader()
        for r in rows:
            for mode in summary:
                writer.writerow(
                    {k: r[k] for k in ["id", "category", "input", "expected_action"]}
                    | {"mode": mode}
                    | {k: r[mode][k] for k in ["action", "correct", "reply"]}
                )
    print(json.dumps({k: report[k] for k in ["total", "summary", "nlu", "dialogue"]}, ensure_ascii=False, indent=2))
    return report


if __name__ == "__main__":
    evaluate()
