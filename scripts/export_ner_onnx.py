"""Ekspor checkpoint BERT-CRF tim ke ONNX (fp32 dan int8 terkuantisasi).

Checkpoint asli adalah arsitektur kustom: BERT -> BiLSTM -> Linear -> CRF.
`BertForTokenClassification` standar HuggingFace tidak bisa memakainya, jadi
ekspor ini membangun `nn.Module` yang sama seperti `app/services/ner_bert_crf.py`
lalu diekspor ke ONNX dengan `torch.onnx.export`.

Skrip ini HANYA berjalan di environment yang punya torch + transformers
(lokal atau CI), tidak pernah di produksi. Hasilnya (folder `onnx/`) diunggah
ke penyimpanan eksternal dan diunduh saat runtime produksi.

Cara pakai:
    python -m scripts.export_ner_onnx
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import torch
from torch import nn

REPO_ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = REPO_ROOT / "Model-20261025T155233Z-1-001" / "Model"
OUT_DIR = REPO_ROOT / "onnx"

MAX_LENGTH = 128
OPSET = 14


class _BertCrfForOnnx(nn.Module):
    """Arsitektur yang sama dengan `ner_bert_crf.BertCrfNer`, tanpa CRF.

    Lapisan CRF digantikan oleh logits per-token. Decoding Viterbi dilakukan
    di runtime (NumPy) pada `app/services/ner_onnx.py`, karena operator CRF
    tidak punya padanan ONNX standar.
    """

    def __init__(self, config, lstm_hidden_size: int, num_labels: int):
        super().__init__()
        from transformers import BertModel

        # Pooler tidak dipakai: keluaran yang dibutuhkan hanya
        # `last_hidden_state`. Menghapus pooler juga menghapus reshape
        # hard-coded pada Gemm pooler yang membuat panjang sekuens tidak
        # dinamis saat runtime ONNX.
        self.encoder = BertModel(config, add_pooling_layer=False)
        self.lstm = nn.LSTM(
            input_size=config.hidden_size,
            hidden_size=lstm_hidden_size,
            num_layers=1,
            batch_first=True,
            bidirectional=True,
        )
        self.classifier = nn.Linear(lstm_hidden_size * 2, num_labels)

    def forward(self, input_ids, attention_mask, token_type_ids):
        outputs = self.encoder(
            input_ids=input_ids,
            attention_mask=attention_mask,
            token_type_ids=token_type_ids,
        )
        sequence, _ = self.lstm(outputs.last_hidden_state)
        return self.classifier(sequence)


def _build_config_and_weights():
    """Bangun config BERT + bobot dari checkpoint."""
    from transformers import BertConfig, BertModel

    state_dict = torch.load(
        MODEL_DIR / "best_model.pt", map_location="cpu", weights_only=False
    )
    if hasattr(state_dict, "state_dict"):
        state_dict = state_dict.state_dict()

    word_embeddings = state_dict["bert.embeddings.word_embeddings.weight"]
    position_embeddings = state_dict["bert.embeddings.position_embeddings.weight"]
    lstm_weight = state_dict["lstm.weight_ih_l0"]
    classifier_weight = state_dict["classifier.weight"]

    lstm_hidden_size = lstm_weight.shape[0] // 4
    num_layers = 1 + max(
        int(k.split(".")[3]) for k in state_dict if k.startswith("bert.encoder.layer.")
    )

    config = BertConfig(
        vocab_size=word_embeddings.shape[0],
        hidden_size=word_embeddings.shape[1],
        num_hidden_layers=num_layers,
        num_attention_heads=12,
        intermediate_size=state_dict[
            "bert.encoder.layer.0.intermediate.dense.weight"
        ].shape[0],
        max_position_embeddings=position_embeddings.shape[0],
        type_vocab_size=state_dict[
            "bert.embeddings.token_type_embeddings.weight"
        ].shape[0],
    )

    model = _BertCrfForOnnx(config, lstm_hidden_size, classifier_weight.shape[0])

    bert_state = {
        k[len("bert.") :]: v
        for k, v in state_dict.items()
        # Pooler dibuang: model ONNX tidak punya lapisan ini.
        if k.startswith("bert.") and not k.startswith("bert.pooler.")
    }
    missing, unexpected = model.encoder.load_state_dict(bert_state, strict=False)
    if missing or unexpected:
        raise RuntimeError(
            f"Bobot BERT tidak cocok. missing={len(missing)} unexpected={len(unexpected)}"
        )

    lstm_state = {
        k[len("lstm.") :]: v for k, v in state_dict.items() if k.startswith("lstm.")
    }
    model.lstm.load_state_dict(lstm_state)
    model.classifier.load_state_dict(
        {
            "weight": state_dict["classifier.weight"],
            "bias": state_dict["classifier.bias"],
        }
    )

    crf_state = {
        "start_transitions": state_dict["crf.start_transitions"],
        "end_transitions": state_dict["crf.end_transitions"],
        "transitions": state_dict["crf.transitions"],
    }
    model.eval()
    return model, config, crf_state


class _Wrapper(nn.Module):
    """Bungkus model agar ONNX punya input berupa tensor int64."""

    def __init__(self, model):
        super().__init__()
        self.model = model

    def forward(self, input_ids, attention_mask, token_type_ids):
        return self.model(input_ids, attention_mask, token_type_ids)


def _dummy_inputs():
    input_ids = torch.ones((1, MAX_LENGTH), dtype=torch.long)
    attention_mask = torch.ones((1, MAX_LENGTH), dtype=torch.long)
    token_type_ids = torch.zeros((1, MAX_LENGTH), dtype=torch.long)
    return input_ids, attention_mask, token_type_ids


def export_fp32(model) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / "ner_bert_crf.onnx"
    wrapper = _Wrapper(model)

    # `dynamo=False` memakai exporter TorchScript klasik. Exporter baru
    # (dynamo) membekukan panjang sekuens pada beberapa operator, sehingga
    # ONNX tidak bisa menerima kalimat dengan panjang varied. Exporter
    # klasik menghormati `dynamic_axes` dan menghasilkan graph yang fleksibel.
    try:
        torch.onnx.export(
            wrapper,
            _dummy_inputs(),
            str(path),
            input_names=["input_ids", "attention_mask", "token_type_ids"],
            output_names=["logits"],
            dynamic_axes={
                "input_ids": {0: "batch", 1: "sequence"},
                "attention_mask": {0: "batch", 1: "sequence"},
                "token_type_ids": {0: "batch", 1: "sequence"},
                "logits": {0: "batch", 1: "sequence"},
            },
            opset_version=OPSET,
            do_constant_folding=True,
            dynamo=False,
        )
    except TypeError:
        # torch lama tidak punya argumen `dynamo`.
        torch.onnx.export(
            wrapper,
            _dummy_inputs(),
            str(path),
            input_names=["input_ids", "attention_mask", "token_type_ids"],
            output_names=["logits"],
            dynamic_axes={
                "input_ids": {0: "batch", 1: "sequence"},
                "attention_mask": {0: "batch", 1: "sequence"},
                "token_type_ids": {0: "batch", 1: "sequence"},
                "logits": {0: "batch", 1: "sequence"},
            },
            opset_version=OPSET,
            do_constant_folding=True,
        )
    return path


def export_int8(model, fp32_path: Path) -> Path | None:
    """Kuantisasi int8 statis memakai bobot yang dikuantisasi.

    ONNX Runtime membungkus model dengan `QuantType.QInt8` sehingga operator
    inti (MatMul/Gemm) berjalan di int8. Aktivasi tetap float32, jadi ini
    metode kuantisasi dinamis yang aman untuk akurasi.
    """
    try:
        from onnxruntime.quantization import (
            QuantFormat,
            QuantType,
            quantize_dynamic,
        )
    except ImportError:
        return None

    path = OUT_DIR / "ner_bert_crf_int8.onnx"
    try:
        quantize_dynamic(
            model_input=str(fp32_path),
            model_output=str(path),
            weight_type=QuantType.QInt8,
            per_channel=True,
            reduce_range=False,
            extra_options={
                "QuantFormat": QuantFormat.QDQ,
                "MatMulConstBOnly": True,
            },
        )
    except Exception as exc:  # noqa: BLE001 - kuantisasi bersifat opsional
        print(f"  kuantisasi int8 gagal: {exc}")
        return None
    return path


def main() -> None:
    print("Membangun model dari checkpoint BERT-CRF...")
    model, config, crf_state = _build_config_and_weights()

    print("Mengekspor ONNX fp32...")
    fp32_path = export_fp32(model)
    print(f"  -> {fp32_path} ({fp32_path.stat().st_size:,} byte)")

    print("Mengekspor ONNX int8...")
    int8_path = export_int8(model, fp32_path)
    if int8_path is not None:
        print(f"  -> {int8_path} ({int8_path.stat().st_size:,} byte)")
    else:
        print("  dilewati (onnxruntime.quantization tidak tersedia)")

    # Bobot CRF diekspor terpisah sebagai JSON supaya decoding Viterbi di
    # runtime tidak butuh torch sama sekali.
    crf_out = OUT_DIR / "crf_transitions.json"
    crf_out.write_text(
        json.dumps(
            {
                "start_transitions": crf_state["start_transitions"].tolist(),
                "end_transitions": crf_state["end_transitions"].tolist(),
                "transitions": crf_state["transitions"].tolist(),
            }
        ),
        encoding="utf-8",
    )
    print(f"  -> {crf_out}")

    # Tokenizer disalin supaya runtime tidak perlu transformers.
    for name in ("tokenizer.json", "tokenizer_config.json", "label2id.json"):
        src = MODEL_DIR / name
        if src.exists():
            shutil.copy2(src, OUT_DIR / name)
            print(f"  -> {OUT_DIR / name}")


if __name__ == "__main__":
    main()
