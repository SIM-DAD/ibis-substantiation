"""Run the whole benchmark unattended: both splits, then WER for both.

Each step's output goes to transcripts/_run_all.log. A step that finishes
writes transcripts/_<step>.DONE; a failure writes transcripts/_FAILED and
stops. Safe to rerun: inference.py resumes from its hypotheses file.

    python run_all.py --machine "<hardware description>"
"""

import argparse
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "transcripts"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--machine", default="")
    ap.add_argument("--device", default="cpu")
    args = ap.parse_args()

    # pythonw has no console; use python.exe beside it for the children.
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":
        exe = exe.with_name("python.exe")

    steps = []
    for split in ("test-clean", "test-other"):
        steps.append((f"infer-{split}", ["inference.py", "--split", split, "--device", args.device,
                                         "--machine", args.machine]))
    for split in ("test-clean", "test-other"):
        steps.append((f"wer-{split}", ["compute_wer.py", "--split", split]))

    OUT.mkdir(exist_ok=True)
    with (OUT / "_run_all.log").open("a", encoding="utf-8") as log:
        for name, cmd in steps:
            if (OUT / f"_{name}.DONE").exists():
                continue
            log.write(f"== {name} {datetime.now(timezone.utc).isoformat()}\n")
            log.flush()
            rc = subprocess.call([str(exe), *cmd], cwd=HERE, stdout=log, stderr=subprocess.STDOUT,
                                 creationflags=NO_WINDOW, env={**os.environ, "PYTHONUTF8": "1"})
            if rc != 0:
                (OUT / "_FAILED").write_text(f"{name} rc={rc}\n")
                log.write(f"== {name} FAILED rc={rc}\n")
                return
            (OUT / f"_{name}.DONE").write_text(datetime.now(timezone.utc).isoformat() + "\n")
        log.write(f"== ALL DONE {datetime.now(timezone.utc).isoformat()}\n")


if __name__ == "__main__":
    main()
