#!/usr/bin/env python3
"""Rebuild rankings from data.

    python3 scripts/build_rankings.py                  # every ranking
    python3 scripts/build_rankings.py money demographics  # only these folders
    python3 scripts/build_rankings.py --out /tmp/x     # write somewhere else
"""
import argparse
import importlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rankings.common import ROOT

GROUPS = ["academics", "admissions", "demographics", "majors", "money", "outcomes", "safety", "sports", "student-experience"]

parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
parser.add_argument("groups", nargs="*", choices=GROUPS + [[]], help="folders to rebuild (default: all)")
parser.add_argument("--out", default=os.path.join(ROOT, "rankings"))
args = parser.parse_args()
for group in args.groups or GROUPS:
    importlib.import_module(f"rankings.{group.replace('-', '_')}").build(args.out)
    print("built", group)
