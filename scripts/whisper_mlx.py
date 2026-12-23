"""Local Whisper (large-v3-turbo through mlx_whisper) for voice_check.py: hear a take and time known words.

Needs Apple silicon, `mlx-whisper==0.4.3` and `torch` (to read the checkpoint), and the model file;
it never downloads one. Run voice_check.py through, for example:
  uv run --python 3.12 --with mlx-whisper==0.4.3 --with torch voice_check.py align ...
Nothing is sent anywhere.
"""
import importlib
import os
import re

# large-v3-turbo's word-timing attention heads, as openai-whisper sets them
HEADS = [[2, 4], [2, 11], [3, 3], [3, 6], [3, 11], [3, 14]]


class Whisper:
    def __init__(self, model_path, language):
        model_path = os.path.expanduser(model_path)
        if not os.path.exists(model_path):
            raise FileNotFoundError(f"{model_path} is missing; this tool does not download models")
        import mlx.core as mx
        import mlx_whisper
        import numpy as np
        import torch
        from mlx.utils import tree_flatten, tree_unflatten
        from mlx_whisper import audio, whisper
        from mlx_whisper.timing import find_alignment
        from mlx_whisper.tokenizer import get_tokenizer
        self.mx, self.mlx_whisper, self.audio, self.find_alignment = mx, mlx_whisper, audio, find_alignment
        self.path, self.language, self._loaded = model_path, language, {}

        ck = torch.load(model_path, map_location="cpu", weights_only=True)
        w = {}
        for k, v in ck["model_state_dict"].items():
            if k in ("encoder.positional_embedding", "decoder.mask"):
                continue  # the model builds these itself
            v = mx.array(v.to(torch.float16).numpy())
            w[k.replace("mlp.0", "mlp1").replace("mlp.2", "mlp2")] = v.swapaxes(1, 2) if re.search(r"conv\d\.weight", k) else v
        m = whisper.Whisper(whisper.ModelDimensions(**ck["dims"]), mx.float16)
        missing = {k for k, _ in tree_flatten(m.parameters())} - set(w)
        if missing != {"alignment_heads"}:
            raise RuntimeError(f"{model_path} is not a large-v3-turbo checkpoint")
        m.update(tree_unflatten(list(w.items())))
        m.set_alignment_heads(np.array(HEADS))
        mx.eval(m.parameters())
        holder = importlib.import_module("mlx_whisper.transcribe").ModelHolder
        holder.model, holder.model_path = m, model_path
        self.model = m
        self.tok = get_tokenizer(m.is_multilingual, num_languages=m.num_languages, language=language, task="transcribe")

    def _audio(self, path):
        if path not in self._loaded:
            self._loaded[path] = self.audio.load_audio(path)
        return self._loaded[path]

    def duration(self, path):
        return len(self._audio(path)) / self.audio.SAMPLE_RATE

    def transcribe(self, path):
        """[[start, end, word]] as heard, without the script."""
        r = self.mlx_whisper.transcribe(self._audio(path), path_or_hf_repo=self.path, language=self.language,
                                        word_timestamps=True, temperature=0, condition_on_previous_text=False)
        return [[round(float(w["start"]), 3), round(float(w["end"]), 3), w["word"].strip()]
                for g in r["segments"] for w in g["words"]]

    def align(self, path, start, end, words):
        """Time known `words` inside [start, end] (at most 30 s): [[start, end, probability]] in take seconds."""
        sr, mx = self.audio.SAMPLE_RATE, self.mx
        clip = self._audio(path)[int(start * sr):int(end * sr)]
        mel = self.audio.log_mel_spectrogram(self.audio.pad_or_trim(clip), n_mels=self.model.dims.n_mels).astype(mx.float16)
        al = self.find_alignment(self.model, self.tok, self.tok.encode(" " + " ".join(words)), mel, int((end - start) * 100))
        # whisper splits its own words; hand their times back to the script's words by character position
        spans, text = [], ""
        for t in al:
            if t.word.strip():
                spans.append((len(text), len(text) + len(t.word.strip()), t))
                text += t.word.strip()
        if text != "".join(words):
            raise RuntimeError(f"alignment at {start:.1f} s did not keep the script's words")
        pos, times = 0, []
        for w in words:
            hit = [t for x, y, t in spans if x < pos + len(w) and y > pos]
            pos += len(w)
            times.append([start + hit[0].start, start + hit[-1].end, min(t.probability for t in hit)])
        return times
