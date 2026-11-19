"""Hitung F1 per tipe entitas: baseline transformers vs ONNX (fp32/int8).

Set evaluasi: `data/ner_eval.json` — anotasi internal, BUKAN data tim.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL_PATH = ROOT / "data" / "ner_eval.json"
TORCH_MODEL = ROOT / "Model-20261025T155233Z-1-001" / "Model"
ONNX_DIR = ROOT / "onnx"


def gold_spans(sentence: dict) -> set[tuple[str, str]]:
    text = sentence["text"]
    spans: set[tuple[str, str]] = set()
    for ent in sentence.get("entities", []):
        tipe = ent["type"]
        teks = ent["text"]
        start = text.find(teks)
        if start < 0:
            raise ValueError(f"{sentence['id']}: gold {teks!r} tidak ada di teks")
        spans.add((tipe, teks.lower()))
    return spans


def pred_spans(engine, text: str) -> set[tuple[str, str]]:
    hasil = engine.extract(text)
    return {(e.jenis_entitas, e.nilai_teks.lower()) for e in hasil}


def prf(gold: set, pred: set) -> tuple[float, float, float]:
    tp = len(gold & pred)
    if not gold and not pred:
        return 1.0, 1.0, 1.0
    prec = tp / len(pred) if pred else 0.0
    rec = tp / len(gold) if gold else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return prec, rec, f1


def eval_engine(name: str, engine, data: dict) -> dict:
    by_type: dict[str, list[tuple[float, float, float]]] = defaultdict(list)
    macro: list[float] = []
    for sent in data["sentences"]:
        gold = gold_spans(sent)
        pred = pred_spans(engine, sent["text"])
        for tipe in ("Person", "Date", "Location", "Disaster"):
            g = {x for x in gold if x[0] == tipe}
            p = {x for x in pred if x[0] == tipe}
            by_type[tipe].append(prf(g, p))
        macro.append(prf(gold, pred)[2])
    rows = []
    for tipe, vals in sorted(by_type.items()):
        p = sum(v[0] for v in vals) / len(vals)
        r = sum(v[1] for v in vals) / len(vals)
        f1 = sum(v[2] for v in vals) / len(vals)
        rows.append((tipe, p, r, f1))
    return {"backend": name, "macro_f1": sum(macro) / len(macro), "per_label": rows}


def main() -> None:
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    data = json.loads(EVAL_PATH.read_text(encoding="utf-8"))
    from app.services.ner_bert_crf import BertCrfNer
    from app.services.ner_onnx import OnnxNer

    results = [
        eval_engine("transformers_fp32", BertCrfNer(str(TORCH_MODEL)), data),
        eval_engine("onnx_fp32", OnnxNer(str(ONNX_DIR), prefer_int8=False), data),
        eval_engine("onnx_int8", OnnxNer(str(ONNX_DIR), prefer_int8=True), data),
    ]
    print("Set:", EVAL_PATH.name, "kalimat:", len(data["sentences"]))
    print("| Backend | Macro F1 | Person F1 | Date F1 | Location F1 | Disaster F1 |")
    print("|---------|----------|-----------|---------|-------------|-------------|")
    for row in results:
        per = {t: f1 for t, _, _, f1 in row["per_label"]}
        print(
            f"| {row['backend']} | {row['macro_f1']:.3f} | "
            f"{per.get('Person', 0):.3f} | {per.get('Date', 0):.3f} | "
            f"{per.get('Location', 0):.3f} | {per.get('Disaster', 0):.3f} |"
        )


if __name__ == "__main__":
    main()
