"""Compute corpus-level WER for one split from transcripts/<split>/hypotheses.jsonl.

References come from LibriSpeech's own .trans.txt files. Both sides pass
through OpenAI's EnglishTextNormalizer (vendored in normalizers/). WER is
aggregated at the corpus level: (S + D + I) / N summed over every utterance,
not a mean of per-utterance rates.

    python compute_wer.py --split test-clean
"""

import argparse
import json
from pathlib import Path

import jiwer

from normalizers import EnglishTextNormalizer

HERE = Path(__file__).resolve().parent
DATA = HERE / "data" / "LibriSpeech"
OUT = HERE / "transcripts"


def references(split: str) -> dict:
    refs = {}
    for trans in sorted((DATA / split).glob("*/*/*.trans.txt")):
        for line in trans.read_text(encoding="utf-8").splitlines():
            if line.strip():
                uid, text = line.split(" ", 1)
                refs[uid] = text
    return refs


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--split", required=True, choices=["test-clean", "test-other"])
    ap.add_argument("--partial", action="store_true",
                    help="score only the utterances transcribed so far (progress check; not a result)")
    args = ap.parse_args()

    refs = references(args.split)
    hyps = {}
    for line in (OUT / args.split / "hypotheses.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            hyps[row["id"]] = row["text"]

    missing = sorted(set(refs) - set(hyps))
    if args.partial:
        refs = {k: v for k, v in refs.items() if k in hyps}
    elif missing:
        raise SystemExit(f"{len(missing)} utterances have no hypothesis (first: {missing[0]}); finish inference.py")

    norm = EnglishTextNormalizer()
    ids = sorted(refs)
    ref_n = [norm(refs[i]) for i in ids]
    hyp_n = [norm(hyps[i]) for i in ids]
    # jiwer rejects an empty reference; LibriSpeech has none, but guard anyway.
    pairs = [(r, h) for r, h in zip(ref_n, hyp_n) if r.strip()]
    out = jiwer.process_words([r for r, _ in pairs], [h for _, h in pairs])

    n = out.hits + out.substitutions + out.deletions
    result = {
        "split": args.split,
        "utterances": len(ids),
        "reference_words": n,
        "substitutions": out.substitutions,
        "deletions": out.deletions,
        "insertions": out.insertions,
        "wer": round((out.substitutions + out.deletions + out.insertions) / n, 6),
        "jiwer_wer": round(out.wer, 6),
    }
    if args.partial:
        print(json.dumps(result, indent=2))
        print(f"{args.split}: PARTIAL WER {100 * result['wer']:.2f}% over {len(ids)} utterances")
        return
    (OUT / args.split / "wer.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    print(f"{args.split}: WER {100 * result['wer']:.2f}%")


if __name__ == "__main__":
    main()
