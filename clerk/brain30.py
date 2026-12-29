import os
from pathlib import Path
from mlx_vlm import load


class TextOnly:
    def __init__(self, language):
        self.language=language
        self.layers=language.layers

    def __call__(self, tokens, cache=None):
        return self.language(tokens,cache=cache).logits


def load_brain():
    root=Path(os.environ["QWEN_DIR"])
    model,processor=load(str(root),lazy=True)
    return TextOnly(model.language_model),processor.tokenizer
