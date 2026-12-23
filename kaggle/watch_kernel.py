#!/usr/bin/env python3
"""Watch the Kaggle kernel status and stream logs once the session is running."""
import pathlib
import subprocess
import sys
import time

SLUG = "aaravjuneja/qwen38-abliterated-api"
LOG = pathlib.Path("/tmp/opencode/qwen38-logs.txt")
WAIT_LIMIT = int(sys.argv[1]) if len(sys.argv) > 1 else 4 * 3600

start = time.time()
last_status = None
proc = None
last_size = 0

while time.time() - start < WAIT_LIMIT:
    result = subprocess.run(
        ["kaggle", "kernels", "status", SLUG],
        capture_output=True,
        text=True,
    )
    lines = result.stdout.strip().splitlines()
    status = lines[-1] if lines else "unknown"
    if status != last_status:
        print(f"[{int(time.time() - start)}s] {status}", flush=True)
        last_status = status

    if "RUNNING" in status:
        if proc is None or proc.poll() is not None:
            LOG.write_text("")
            log_handle = open(LOG, "w")
            proc = subprocess.Popen(
                ["kaggle", "kernels", "logs", "-f", SLUG],
                stdout=log_handle,
                stderr=subprocess.STDOUT,
            )
            last_size = 0
        text = LOG.read_text(errors="replace")
        if len(text) > last_size:
            print(text[last_size:], end="", flush=True)
            last_size = len(text)
            if "Traceback" in text or "READY " in text:
                print("=== HIT ===", flush=True)
                break
    elif any(word in status for word in ("COMPLETE", "ERROR", "FAILED", "CANCEL")):
        print("terminal status:", status, flush=True)
        break
    time.sleep(15)
else:
    print("watcher timeout", flush=True)

if proc and proc.poll() is None:
    proc.terminate()
