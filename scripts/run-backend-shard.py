"""Run one deterministic, nonempty partition of the backend test files."""

import hashlib
import os
from pathlib import Path
import subprocess
import sys

SHARDS = 3
shard = int(os.environ["TEST_SHARD"])
if not 0 <= shard < SHARDS:
    raise SystemExit("Invalid backend test shard")
files = sorted({*Path("tests").rglob("test_*.py"), *Path("tests").rglob("*_test.py")})
selected = [
    str(path) for path in files
    if int.from_bytes(hashlib.sha256(str(path).encode()).digest()[:8], "big") % SHARDS == shard
]
if not selected:
    raise SystemExit("Backend test shard is empty")
print(f"Running {len(selected)} of {len(files)} test files in shard {shard}", flush=True)
sys.exit(subprocess.call([sys.executable, "-m", "pytest", "-q", *selected]))
