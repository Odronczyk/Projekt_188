"""Independent authored reference responses, BLEU-4 and real multilingual BERTScore."""

import json
import os
import tempfile
from datetime import date
from pathlib import Path
from sacrebleu.metrics import BLEU
from app.dialogue import DialogueManager
from app.store import Store

ROOT = Path(__file__).resolve().parents[1]
REFERENCES = [
    (
        "Zarezerwuj B202",
        "Na jaki dzień? Podaj datę RRRR-MM-DD albo napisz jutro. O której godzinie? Podaj dokładną godzinę, np. 10:00. Na jak długo? Podaj czas od 15 do 240 minut, np. na 60 minut.",
    ),
    ("Zarezerwuj jutro o 10:00 na 60 minut", "Którą salę wybierasz: A101, B202 czy C303?"),
    ("Zarezerwuj B202 jutro na 60 minut", "O której godzinie? Podaj dokładną godzinę, np. 10:00."),
    ("Zarezerwuj B202 jutro o 10:00", "Na jak długo? Podaj czas od 15 do 240 minut, np. na 60 minut."),
    ("Zarezerwuj B202 o 10:00 na 60 minut", "Na jaki dzień? Podaj datę RRRR-MM-DD albo napisz jutro."),
    ("Szczegóły B202", "Sala B202: 24 osoby; wyposażenie: projektor, tablica."),
    ("Szczegóły A101", "Sala A101: 12 osób; wyposażenie: tablica."),
    ("Moje rezerwacje", "Nie masz jeszcze rezerwacji w tej sesji."),
    ("Nie", "Przerwano bieżące działanie. Istniejące rezerwacje pozostają bez zmian."),
    ("Dzięki", "Dziękuję za rozmowę."),
    ("Czy B202 jest wolna jutro o 10:00 na 60 minut", "Sala jest dostępna w podanym terminie."),
    (
        "Zarezerwuj B202 jutro o 10:00 na 60 minut",
        "Utworzyć rezerwację: B202, 2027-04-13, 10:00, 60 min? Potwierdź tak lub zrezygnuj przez nie.",
    ),
]


def main():
    refs, predictions, rows = [], [], []
    for style in ["formal", "informal", "technical"]:
        for text, ref in REFERENCES:
            with tempfile.TemporaryDirectory() as tmp:
                store = Store(Path(tmp) / "db")
                s = store.create_session(style=style)
                answer = DialogueManager(store, lambda: date(2027, 4, 12)).reply(s["id"], s["token"], text)["reply"]
                store.close()
            refs.append(ref)
            predictions.append(answer)
            rows.append({"input": text, "style": style, "reference": ref, "candidate": answer})
    bleu = BLEU(tokenize="13a", effective_order=False)
    score = bleu.corpus_score(predictions, [refs])
    result = {
        "n": len(rows),
        "bleu4": score.score / 100,
        "bleu_signature": str(bleu.get_signature()),
        "reference_provenance": "Autorskie wzorcowe odpowiedzi zgodne z kontraktem. Kontrola szablonów, nie niezależna ocena naturalności.",
        "rows": rows,
    }
    (ROOT / "data/nlg_references.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    os.environ.setdefault("HF_HOME", str(ROOT / ".models"))
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    try:
        from bert_score import score as bertscore
        import torch

        torch.set_num_threads(4)
        p, r, f = bertscore(
            predictions,
            refs,
            model_type="distilbert-base-multilingual-cased",
            num_layers=5,
            lang="pl",
            device="cpu",
            batch_size=8,
            rescale_with_baseline=False,
            verbose=True,
        )
        result["bertscore_f1"] = float(f.mean())
        result["bertscore_precision"] = float(p.mean())
        result["bertscore_recall"] = float(r.mean())
        result["model"] = "distilbert-base-multilingual-cased; layer 5; idf=False; rescale=False"
        result["bertscore_status"] = "measured"
    except Exception as exc:
        result["bertscore_f1"] = None
        result["bertscore_status"] = "not_measured"
        result["error"] = str(exc)
    (ROOT / "reports/nlg.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "rows"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
