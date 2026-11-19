"""Backend NER berbasis ONNX Runtime — tanpa torch dan tanpa transformers.

Checkpoint tim adalah arsitektur kustom BERT -> BiLSTM -> Linear -> CRF.
Model diserialisasi ke ONNX (lihat `scripts/export_ner_onnx.py`), sehingga
runtime produksi hanya butuh:

  * `onnxruntime`  — menjalankan graph
  * `tokenizers`   — tokenisasi WordPiece
  * `numpy`        — decoding Viterbi (lapisan CRF)

Ketiganya kecil dibanding torch (539 MB) + transformers, jadi bundle produksi
tetap jauh di bawah batas Vercel.

Bobot CRF disimpan terpisah sebagai JSON (`crf_transitions.json`) karena tidak
ada operator CRF standar di ONNX. Decoding Viterbi dihitung ulang di sini
dengan NumPy, hasilnya identik dengan `ner_bert_crf.ConditionalRandomField`.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import numpy as np

from app.services.ner import ExtractedEntity

logger = logging.getLogger("sigap.ner_onnx")

# Label model (BIO) -> kategori entitas pada proposal. Sama persis dengan
# `ner_bert_crf.LABEL_TO_ENTITY_TYPE` supaya hasil kedua backend konsisten.
LABEL_TO_ENTITY_TYPE = {
    "DATE": "Date",
    "DIS": "Disaster",
    "LOC": "Location",
    "PER": "Person",
}

MAX_LENGTH = 128


def _viterbi(logits: np.ndarray, mask: np.ndarray, crf: dict) -> list[int]:
    """Decoding Viterbi linear-chain CRF.

    `logits` bentuk (token, label), `mask` bentuk (token,) boolean.
    Mengembalikan daftar id label untuk setiap posisi token.
    """
    start = np.asarray(crf["start_transitions"], dtype=np.float64)
    end = np.asarray(crf["end_transitions"], dtype=np.float64)
    transitions = np.asarray(crf["transitions"], dtype=np.float64)

    sequence_length, num_tags = logits.shape
    active = np.flatnonzero(mask)
    if active.size == 0:
        return [0] * sequence_length

    active_scores = logits[active].astype(np.float64)
    active_length = active_scores.shape[0]

    best_scores = np.full((active_length, num_tags), -1e9, dtype=np.float64)
    best_scores[0] = active_scores[0] + start
    backpointers = np.zeros((active_length, num_tags), dtype=np.int64)

    for step in range(1, active_length):
        candidate = (
            best_scores[step - 1][:, None] + transitions + active_scores[step][None, :]
        )
        best_scores[step] = candidate.max(axis=0)
        backpointers[step] = candidate.argmax(axis=0)

    best_last = int(np.argmax(best_scores[active_length - 1] + end))
    path = [best_last]
    for step in range(active_length - 1, 0, -1):
        path.append(int(backpointers[step, path[-1]]))
    path.reverse()

    result = [0] * sequence_length
    for index, label_id in zip(active, path):
        result[int(index)] = label_id
    return result


class OnnxNer:
    """Mesin NER yang menjalankan model ONNX lewat onnxruntime."""

    def __init__(self, model_path: str, *, prefer_int8: bool = True):
        try:
            import onnxruntime as ort
        except ImportError as exc:
            raise RuntimeError(
                "Install onnxruntime untuk NER backend onnx"
            ) from exc

        self._model_dir = Path(model_path)
        if not self._model_dir.is_dir():
            raise ValueError(f"Folder model NER tidak ditemukan: {model_path}")

        self._labels = self._load_labels()
        self._crf = self._load_crf()

        onnx_file = self._pick_model(prefer_int8)
        providers = ["CPUExecutionProvider"]
        self._session = ort.InferenceSession(
            str(onnx_file), providers=providers, sess_options=_session_options()
        )

        self._tokenizer = self._build_tokenizer()
        logger.info("Backend NER ONNX siap: %s", onnx_file.name)

    # ------------------------------------------------------------------ #
    # Pemuatan
    # ------------------------------------------------------------------ #

    def _pick_model(self, prefer_int8: bool) -> Path:
        int8 = self._model_dir / "ner_bert_crf_int8.onnx"
        fp32 = self._model_dir / "ner_bert_crf.onnx"
        if prefer_int8 and int8.exists():
            return int8
        if fp32.exists():
            return fp32
        if int8.exists():
            return int8
        raise ValueError(
            f"Tidak ada model ONNX di {self._model_dir} "
            "(harus ada ner_bert_crf.onnx atau ner_bert_crf_int8.onnx)"
        )

    def _load_labels(self) -> list[str]:
        label_file = self._model_dir / "label2id.json"
        if not label_file.exists():
            raise ValueError(f"label2id.json tidak ditemukan di {self._model_dir}")
        label2id = json.loads(label_file.read_text(encoding="utf-8"))
        labels: list[str | None] = [None] * (max(label2id.values()) + 1)
        for name, index in label2id.items():
            labels[index] = name
        return [label or "O" for label in labels]

    def _load_crf(self) -> dict:
        crf_file = self._model_dir / "crf_transitions.json"
        if not crf_file.exists():
            raise ValueError(f"crf_transitions.json tidak ditemukan di {self._model_dir}")
        return json.loads(crf_file.read_text(encoding="utf-8"))

    def _build_tokenizer(self):
        """Buat tokenizer WordPiece dari `tokenizer.json` via `tokenizers`.

        Pustaka `tokenizers` membaca file `tokenizer.json` langsung, jadi
        transformers tidak perlu terpasang di produksi.
        """
        try:
            from tokenizers import Tokenizer
        except ImportError as exc:
            raise RuntimeError("Install tokenizers untuk NER backend onnx") from exc

        tokenizer_file = self._model_dir / "tokenizer.json"
        if not tokenizer_file.exists():
            raise ValueError(f"tokenizer.json tidak ditemukan di {self._model_dir}")

        tokenizer = Tokenizer.from_file(str(tokenizer_file))
        tokenizer.enable_truncation(max_length=MAX_LENGTH)
        tokenizer.no_padding()
        return tokenizer

    # ------------------------------------------------------------------ #
    # Inferensi
    # ------------------------------------------------------------------ #

    def extract(self, text: str) -> list[ExtractedEntity]:
        """Ekstrak entitas dari teks.

        Mengembalikan daftar `ExtractedEntity` dengan posisi karakter pada
        teks asli, sama seperti backend transformers.
        """
        if not text or not text.strip():
            return []

        encoding = self._tokenizer.encode(text)
        ids = encoding.ids[:MAX_LENGTH]
        offsets = encoding.offsets[:MAX_LENGTH]
        type_ids = encoding.type_ids[:MAX_LENGTH]

        input_ids = np.array([ids], dtype=np.int64)
        attention_mask = np.array([[1] * len(ids)], dtype=np.int64)
        token_type_ids = np.array([type_ids], dtype=np.int64)

        outputs = self._session.run(
            None,
            {
                "input_ids": input_ids,
                "attention_mask": attention_mask,
                "token_type_ids": token_type_ids,
            },
        )
        logits = np.asarray(outputs[0])[0]

        mask = np.array([end > start for start, end in offsets], dtype=bool)
        tag_ids = _viterbi(logits, mask, self._crf)

        return self._build_entities(text, tag_ids, offsets)

    def _build_entities(
        self, text: str, tag_ids: list[int], offsets: list[tuple[int, int]]
    ) -> list[ExtractedEntity]:
        """Gabungkan token BIO jadi entitas utuh.

        Aturan ini sama dengan `ner_bert_crf.BertCrfNer.extract`: label BIO
        dibuang prefiksnya, token tanpa teks (sub-word) menyatu ke entitas
        sebelumnya, dan label di luar empat kategori proposal diabaikan.
        """
        results: list[ExtractedEntity] = []
        current_type: str | None = None
        current_start = current_end = 0

        def flush():
            if current_type is None or current_end <= current_start:
                return None
            return ExtractedEntity(
                jenis_entitas=current_type,
                nilai_teks=text[current_start:current_end].strip(),
                char_start=current_start,
                char_end=current_end,
            )

        for label_id, (start, end) in zip(tag_ids, offsets):
            label = self._labels[label_id]

            if not label or label == "O" or end <= start:
                finished = flush()
                if finished:
                    results.append(finished)
                current_type = None
                continue

            base_label = label[2:] if label.startswith(("B-", "I-")) else label
            entity_type = LABEL_TO_ENTITY_TYPE.get(base_label)
            if entity_type is None:
                finished = flush()
                if finished:
                    results.append(finished)
                current_type = None
                continue

            starts_new = entity_type != current_type or label.startswith("B-")
            if starts_new:
                finished = flush()
                if finished:
                    results.append(finished)
                current_type = entity_type
                current_start, current_end = start, end
            else:
                current_end = end

        finished = flush()
        if finished:
            results.append(finished)
        return results


def _session_options():
    """Opsi sesi onnxruntime: batasi thread agar tidak boros RAM."""
    try:
        import onnxruntime as ort
    except ImportError:  # pragma: no cover - sudah dicek di __init__
        return None

    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    return options
