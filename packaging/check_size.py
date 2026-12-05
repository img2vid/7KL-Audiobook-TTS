# SPDX-License-Identifier: GPL-3.0-only
"""Reject any individual GitHub Release asset at or above 2 GB (decimal)."""
import pathlib,sys
p=pathlib.Path(sys.argv[1])
files=[x for x in p.iterdir() if x.is_file()]
if not files: raise SystemExit("No release assets")
for x in files:
    n=x.stat().st_size
    print(f"{x.name}: {n:,} bytes")
    if n>=2_000_000_000: raise SystemExit("Asset exceeds 2 GB cap: "+x.name)
