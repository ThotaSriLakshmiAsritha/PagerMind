"""Small 3-way NLI cross-encoder (ONNX, onnxruntime + tokenizers, no PyTorch).

Model: Xenova/nli-deberta-v3-xsmall, an ONNX export of cross-encoder/nli-deberta-v3-xsmall
(Apache-2.0; base microsoft/deberta-v3-xsmall, MIT). Pinned to one commit, never a branch.
Download once with `python -m backend.fetch_nli_model`; at runtime nothing is fetched.
"""

import json
import logging
import os
from pathlib import Path

REPO = "Xenova/nli-deberta-v3-xsmall"
REVISION = "2a4f614a701367a02d51389039afc998faeda637"
FILES = ("config.json", "tokenizer.json", "onnx/model_quantized.onnx")
LABELS = ("entailment", "contradiction", "neutral")

log = logging.getLogger("pagermind.nli")


def model_dir() -> Path:
    root = os.environ.get("PAGERMIND_NLI_DIR") or str(Path(__file__).resolve().parents[2] / ".cache" / "nli")
    return Path(root) / REVISION


def label_indices(config: dict) -> dict[str, int]:
    """Map entailment/contradiction/neutral to output indices from config.json id2label.
    Raises ValueError if any of the three cannot be resolved."""
    id2label = config.get("id2label")
    if not isinstance(id2label, dict) or not id2label:
        raise ValueError("config.json has no id2label")
    found: dict[str, int] = {}
    for idx, name in id2label.items():
        key = str(name).strip().lower()
        if key in LABELS:
            if key in found:
                raise ValueError(f"duplicate label {key!r} in id2label")
            found[key] = int(idx)
    missing = [l for l in LABELS if l not in found]
    if missing:
        raise ValueError(f"id2label lacks {missing}: {id2label}")
    return found


class OnnxNLI:
    """predict(pairs) -> [{"entailment": p, "contradiction": p, "neutral": p}, ...]"""

    def __init__(self, path: Path | None = None, max_length: int = 256):
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer

        path = path or model_dir()
        missing = [f for f in FILES if not (path / f).exists()]
        if missing:
            raise FileNotFoundError(f"NLI model files missing in {path}: {missing}. Run: python -m backend.fetch_nli_model")
        self._np = np
        self.labels = label_indices(json.loads((path / "config.json").read_text()))
        self.tokenizer = Tokenizer.from_file(str(path / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=max_length)
        self.tokenizer.enable_padding()
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = max(1, min(4, os.cpu_count() or 1))
        self.session = ort.InferenceSession(str(path / "onnx/model_quantized.onnx"), opts, providers=["CPUExecutionProvider"])
        self.inputs = {i.name for i in self.session.get_inputs()}

    def __call__(self, pairs: list[tuple[str, str]]) -> list[dict[str, float]]:
        if not pairs:
            return []
        np = self._np
        enc = self.tokenizer.encode_batch([(p, h) for p, h in pairs])
        feed = {
            "input_ids": np.array([e.ids for e in enc], dtype=np.int64),
            "attention_mask": np.array([e.attention_mask for e in enc], dtype=np.int64),
        }
        if "token_type_ids" in self.inputs:
            feed["token_type_ids"] = np.array([e.type_ids for e in enc], dtype=np.int64)
        logits = self.session.run(None, {k: v for k, v in feed.items() if k in self.inputs})[0]
        logits = logits - logits.max(axis=1, keepdims=True)
        probs = np.exp(logits) / np.exp(logits).sum(axis=1, keepdims=True)
        return [{name: float(row[i]) for name, i in self.labels.items()} for row in probs]


def load_or_none() -> "OnnxNLI | None":
    """The model, warmed up; None (with a warning) if it is missing or broken."""
    try:
        model = OnnxNLI()
        model([("warm-up line", "warm-up claim")])
        return model
    except Exception as exc:  # fail closed: the verifier treats None as UNCONFIRMED
        log.warning("NLI verifier model unavailable, every NLI check will be UNCONFIRMED: %s", exc)
        return None
