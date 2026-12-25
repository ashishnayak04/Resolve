"""Small local ONNX sentence encoder. No runtime downloads or remote code."""
from __future__ import annotations

from pathlib import Path


class OnnxSentenceEncoder:
    """MiniLM-style token embedding + masked mean pooling + L2 normalization."""

    def __init__(self, directory: str):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        ort.disable_telemetry_events()
        path = Path(directory)
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(path / "model.onnx"), sess_options=options,
                                            providers=["CPUExecutionProvider"])
        self.tokenizer = Tokenizer.from_file(str(path / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        self.inputs = {arg.name for arg in self.session.get_inputs()}
        if not {"input_ids", "attention_mask"}.issubset(self.inputs):
            raise ValueError("Not a supported sentence embedding model")
        output_names = {arg.name for arg in self.session.get_outputs()}
        if "last_hidden_state" not in output_names:
            raise ValueError("Model must declare last_hidden_state")

    def encode(self, items: list[str], batch_size: int = 16):
        import numpy as np

        outputs = []
        for offset in range(0, len(items), batch_size):
            batch = self.tokenizer.encode_batch(items[offset:offset + batch_size])
            mask = np.asarray([item.attention_mask for item in batch], dtype=np.int64)
            inputs = {"input_ids": np.asarray([item.ids for item in batch], dtype=np.int64),
                      "attention_mask": mask}
            if "token_type_ids" in self.inputs:
                inputs["token_type_ids"] = np.asarray([item.type_ids for item in batch], dtype=np.int64)
            hidden = self.session.run(["last_hidden_state"], inputs)[0]
            pooled = (hidden * mask[:, :, None]).sum(axis=1) / np.maximum(1, mask.sum(axis=1))[:, None]
            pooled /= np.maximum(1e-9, np.linalg.norm(pooled, axis=1, keepdims=True))
            outputs.append(pooled)
        return np.concatenate(outputs, axis=0)
