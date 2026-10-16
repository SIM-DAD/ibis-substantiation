# Vendored: OpenAI Whisper text normalizer

The files `__init__.py`, `basic.py`, `english.py`, and `english.json` in this
directory are copied unmodified from the openai-whisper repository:

- Source: https://github.com/openai/whisper/tree/86098128c0b4f24f0e2aa2994de830614b474227/whisper/normalizers
- Commit: `86098128c0b4f24f0e2aa2994de830614b474227` (committed 2026-08-31)
- License: MIT, Copyright (c) 2022 OpenAI. The full license text is in
  `LICENSE.openai-whisper` beside this file.

They are vendored so that WER is computed with the same normalizer OpenAI used
for its published LibriSpeech numbers, without installing openai-whisper and
its PyTorch dependency.
