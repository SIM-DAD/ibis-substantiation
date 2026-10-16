# ibis-substantiation

Benchmark harness and results for *Local-First Whisper Transcription: Accuracy
and At-Rest Encryption in Ibis v1.0* (Leith, 2026, SIM DAD LLC,
[doi:10.5281/zenodo.19931717](https://doi.org/10.5281/zenodo.19931717)).

It measures the word-error rate (WER) of the transcription configuration that
Ibis v1.0 ships, on the LibriSpeech test-clean and test-other splits:

| Setting | Value |
|---|---|
| Model | Whisper `large-v3-turbo` (CTranslate2 conversion `mobiuslabsgmbh/faster-whisper-large-v3-turbo`, revision `0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf`) |
| Engine | faster-whisper 1.2.1 on CTranslate2 4.7.1 |
| Device and compute type | `cpu`, `int8`, `cpu_threads=0` (the CTranslate2 default), as in Ibis v1.0 |
| Decoding | beam size 5, `vad_filter=True`, `language="en"` |
| Normalization | OpenAI `EnglishTextNormalizer`, vendored unmodified in `benchmarks/librispeech/normalizers/` |
| Scoring | `jiwer` 3.1.0, aggregated over the corpus: (S + D + I) / N |

## Reproduce

Python 3.12. From the repository root:

```
python -m venv venv
venv\Scripts\activate            # Windows; on macOS or Linux: source venv/bin/activate
pip install -r requirements.txt
cd benchmarks/librispeech
python download.py               # about 650 MB from openslr.org, MD5-checked
python inference.py --split test-clean
python inference.py --split test-other
python compute_wer.py --split test-clean
python compute_wer.py --split test-other
```

`run_all.py` runs the same four steps unattended and records completion
markers. `inference.py` resumes an interrupted run from its hypotheses file.
On the CPU of the reference machine (Intel Core i7-10750H) the two splits take
about 18 hours; `--device cuda` changes throughput only.

## What is in the repository

- `benchmarks/librispeech/download.py`: fetches and verifies the two test splits.
- `benchmarks/librispeech/inference.py`: transcribes one split with the Ibis
  configuration and writes `transcripts/<split>/hypotheses.jsonl` plus run
  metadata in `transcripts/<split>/_run-*.json`.
- `benchmarks/librispeech/compute_wer.py`: normalizes both sides and writes
  `transcripts/<split>/wer.json`.
- `benchmarks/librispeech/transcripts/`: the hypotheses, run metadata, and WER
  of the run reported in the paper.

The LibriSpeech corpus (Panayotov et al., 2015) is CC BY 4.0 and is not
redistributed here.

## License

MIT, Copyright (c) 2026 SIM DAD LLC. The vendored normalizer is Copyright (c)
2022 OpenAI, MIT licensed.
