#!/usr/bin/env python3
"""Restore the original H00-02 checkpoint from its lossless zlib archive."""
import hashlib
from pathlib import Path
import zlib

root = Path(__file__).resolve().parent / "checkpoints"
target = root / "omega_engine_gen17_python_code.bin"
source = root / (target.name + ".zlib")
expected = "77df371c6728d0cfc08cfea219ddff57e54a01e7d02357954738e9e2bd71f70a"
compressed_sha = "f2e03b44d6c7190a65f1aa887a2716cee4de20f0afa365d701b4939649bd9cb1"
packed = source.read_bytes()
if hashlib.sha256(packed).hexdigest() != compressed_sha:
    raise SystemExit("Compressed checkpoint SHA256 mismatch")
raw = zlib.decompress(packed)
if len(raw) != 15205560 or hashlib.sha256(raw).hexdigest() != expected:
    raise SystemExit("Restored checkpoint SHA256/size mismatch")
if target.exists() and target.read_bytes() != raw:
    raise SystemExit("Refusing to overwrite a different existing checkpoint")
target.write_bytes(raw)
print(f"Restored {target}: {len(raw)} bytes; SHA256 verified")
