"""Kontrak dan implementasi NER dengan label dinamis.

Model NER boleh mengeluarkan label apa pun, bukan hanya empat kategori
proposal (Person, Date, Location, Disaster). Label ditentukan oleh checkpoint
yang dipakai, dan label baru harus bisa disimpan tanpa migrasi database.

Karena itu tidak ada lagi daftar tipe yang diizinkan di lapisan ini.
Penggunaan tipe tertentu (mis. peta butuh Location) ditangani di sisi
pemanggil lewat `app/services/summary.py`, yang selalu punya fallback.
"""

from dataclasses import dataclass
from typing import Protocol

from app.core.config import Settings


@dataclass(frozen=True)
class ExtractedEntity:
    jenis_entitas: str
    nilai_teks: str
    char_start: int = 0
    char_end: int = 0


class NerEngine(Protocol):
    def extract(self, text: str) -> list[ExtractedEntity]: ...


def normalisasi_tipe_entitas(jenis: str) -> str:
    """Bersihkan label tipe entitas: trim, dan samakan kapitalisasi.

    Model berbeda menulis label dengan kapitalisasi berbeda ("location",
    "LOCATION", "Location"). Semua dinormalkan ke bentuk Title Case supaya
    tipe yang sama teragregasi dengan benar di UI.
    """
    cleaned = (jenis or "").strip()
    if not cleaned:
        return ""
    return " ".join(word.capitalize() for word in cleaned.split())


class FakeNer:
    def extract(self, text: str) -> list[ExtractedEntity]:
        return [
            ExtractedEntity("Disaster", "banjir"),
            ExtractedEntity("Location", "Surabaya"),
            ExtractedEntity("Date", "lima Januari"),
            ExtractedEntity("Person", "warga"),
            # Label di luar empat kategori proposal. Backend harus menyimpan
            # label apa adanya supaya tipe baru dari model ikut tampil.
            ExtractedEntity("Infrastruktur", "Jembatan Kalibaru"),
        ]


class TransformersNer:
    """NER dengan checkpoint BERT-CRF milik tim.

    Arsitektur model (BERT -> BiLSTM -> Linear -> CRF) bukan
    `BertForTokenClassification` standar, jadi `pipeline()` bawaan tidak bisa
    memakainya. Implementasi lengkapnya ada di `ner_bert_crf.py`.
    """

    def __init__(self, model_path: str):
        try:
            from app.services.ner_bert_crf import BertCrfNer
        except ImportError as exc:
            raise RuntimeError(
                "Install torch dan transformers untuk NER backend transformers"
            ) from exc
        self._engine = BertCrfNer(model_path)

    def extract(self, text: str) -> list[ExtractedEntity]:
        return self._engine.extract(text)


class OnnxRuntimeNer:
    """NER inference ringan: ONNX + tokenizers, tanpa torch/transformers."""

    def __init__(self, model_path: str):
        try:
            from app.services.ner_onnx import OnnxNer
        except ImportError as exc:
            raise RuntimeError("Install onnxruntime dan tokenizers untuk NER onnx") from exc
        self._engine = OnnxNer(model_path, prefer_int8=True)

    def extract(self, text: str) -> list[ExtractedEntity]:
        return self._engine.extract(text)


# Cache engine per (backend, path). Memuat model butuh beberapa detik.
_ENGINE_CACHE: dict[tuple[str, str], NerEngine] = {}


def build_ner(settings: Settings) -> NerEngine:
    if settings.ner_backend == "fake":
        return FakeNer()
    if settings.ner_backend == "transformers":
        if not settings.ner_model_path:
            raise ValueError("NER_MODEL_PATH wajib diisi untuk backend transformers")
        key = ("transformers", settings.ner_model_path)
        cached = _ENGINE_CACHE.get(key)
        if cached is None:
            cached = TransformersNer(settings.ner_model_path)
            _ENGINE_CACHE[key] = cached
        return cached
    if settings.ner_backend == "onnx":
        if not settings.ner_model_path:
            raise ValueError("NER_MODEL_PATH wajib diisi untuk backend onnx")
        key = ("onnx", settings.ner_model_path)
        cached = _ENGINE_CACHE.get(key)
        if cached is None:
            cached = OnnxRuntimeNer(settings.ner_model_path)
            _ENGINE_CACHE[key] = cached
        return cached
    raise ValueError(f"NER backend tidak dikenal: {settings.ner_backend}")
