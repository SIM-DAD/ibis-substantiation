"""Transcribe one LibriSpeech split with the Ibis v1.0 production configuration.

Ibis v1.0 builds its model as WhisperModel(path, device="cpu",
compute_type="int8", cpu_threads=0) and transcribes with vad_filter=True and
faster-whisper's default beam size of 5 (it drops to beam 1 only when less than
8 GB of RAM is free). This script uses the same settings, plus language="en"
to match the conditions of OpenAI's published baselines.

    python inference.py --split test-clean
    python inference.py --split test-clean --device cuda   # throughput only

Hypotheses are appended to transcripts/<split>/hypotheses.jsonl, one JSON
object per utterance, so an interrupted run resumes where it stopped. Run
metadata goes to transcripts/<split>/_run-<UTC timestamp>.json.
"""

import argparse
import json
import os
import platform
import statistics
import sys
import time
from datetime import datetime, timezone
from importlib import metadata
from pathlib import Path

from faster_whisper import WhisperModel

HERE = Path(__file__).resolve().parent
DATA = HERE / "data" / "LibriSpeech"
OUT = HERE / "transcripts"


def utterances(split: str):
    """Yield (utterance_id, flac_path) in sorted order."""
    root = DATA / split
    if not root.is_dir():
        raise SystemExit(f"{root} not found; run download.py first")
    for trans in sorted(root.glob("*/*/*.trans.txt")):
        for line in trans.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            uid = line.split(" ", 1)[0]
            yield uid, trans.parent / f"{uid}.flac"


def versions() -> dict:
    out: dict[str, str | None] = {"python": sys.version.split()[0]}
    for pkg in ("faster-whisper", "ctranslate2", "av", "numpy", "jiwer"):
        try:
            out[pkg] = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            out[pkg] = None
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--split", required=True, choices=["test-clean", "test-other"])
    ap.add_argument("--model", default="large-v3-turbo")
    ap.add_argument("--device", default="cpu", choices=["cpu", "cuda"])
    ap.add_argument("--compute-type", default="int8")
    ap.add_argument("--cpu-threads", type=int, default=0, help="0 = CTranslate2 default (the Ibis setting)")
    ap.add_argument("--beam-size", type=int, default=5)
    ap.add_argument("--language", default="en")
    ap.add_argument("--no-vad", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="stop after N new utterances (smoke test)")
    ap.add_argument("--machine", default="", help="free-text hardware description recorded in run metadata")
    args = ap.parse_args()

    out_dir = OUT / args.split
    out_dir.mkdir(parents=True, exist_ok=True)
    hyp_path = out_dir / "hypotheses.jsonl"
    done = set()
    if hyp_path.exists():
        for line in hyp_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                done.add(json.loads(line)["id"])

    todo = [(u, p) for u, p in utterances(args.split) if u not in done]
    print(f"{args.split}: {len(done)} already done, {len(todo)} to go", flush=True)

    started = datetime.now(timezone.utc)
    t0 = time.perf_counter()
    model = WhisperModel(args.model, device=args.device, compute_type=args.compute_type,
                         cpu_threads=args.cpu_threads)
    load_s = time.perf_counter() - t0

    latencies, audio_s = [], 0.0
    progress = out_dir / "_progress.txt"
    with hyp_path.open("a", encoding="utf-8") as hyp:
        for n, (uid, flac) in enumerate(todo, 1):
            t = time.perf_counter()
            segments, info = model.transcribe(str(flac), language=args.language,
                                              beam_size=args.beam_size, vad_filter=not args.no_vad)
            text = "".join(s.text for s in segments).strip()
            dt = time.perf_counter() - t
            latencies.append(dt)
            audio_s += info.duration
            hyp.write(json.dumps({"id": uid, "text": text, "seconds": round(dt, 4),
                                  "audio_seconds": round(info.duration, 4)}) + "\n")
            hyp.flush()
            if n % 25 == 0 or n == len(todo):
                progress.write_text(f"{len(done) + n}/{len(done) + len(todo)} {datetime.now(timezone.utc).isoformat()}\n")
                print(f"{len(done) + n}/{len(done) + len(todo)}", flush=True)
            if args.limit and n >= args.limit:
                break

    infer_s = sum(latencies)
    meta = {
        "split": args.split,
        "started_utc": started.isoformat(),
        "finished_utc": datetime.now(timezone.utc).isoformat(),
        "config": {"model": args.model, "device": args.device, "compute_type": args.compute_type,
                   "cpu_threads": args.cpu_threads, "beam_size": args.beam_size,
                   "language": args.language, "vad_filter": not args.no_vad},
        "machine": args.machine,
        "platform": {"system": platform.platform(), "processor": platform.processor(),
                     "logical_cpus": os.cpu_count()},
        "versions": versions(),
        "utterances_this_run": len(latencies),
        "model_load_seconds": round(load_s, 2),
        "audio_seconds": round(audio_s, 2),
        "inference_seconds": round(infer_s, 2),
        "realtime_factor": round(audio_s / infer_s, 3) if infer_s else None,
        "latency_seconds": ({"mean": round(statistics.mean(latencies), 4),
                             "median": round(statistics.median(latencies), 4),
                             "p95": round(sorted(latencies)[int(0.95 * (len(latencies) - 1))], 4),
                             "max": round(max(latencies), 4)} if latencies else None),
    }
    stamp = started.strftime("%Y%m%dT%H%M%SZ")
    (out_dir / f"_run-{stamp}.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
