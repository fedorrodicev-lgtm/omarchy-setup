#!/usr/bin/python3
"""Wrapper around Omarchy's Antigravity usage collector.

Google's `retrieveUserQuotaSummary` currently omits the Gemini bucket for some
consumer accounts and only returns the 3P ("Claude and GPT models") group,
causing the stock collector to misread untouched 3P quota (0%, no reset time)
as Antigravity's main session/weekly limits.

When `retrieveUserQuotaSummary` returns no Gemini group, this wrapper queries
`retrieveUserQuota` for the live Gemini 5-hour bucket and prepends it as the
Gemini group so Antigravity displays real session usage and reset countdown.
"""

from __future__ import annotations

import os
import sys
from importlib.machinery import SourceFileLoader

os.environ.setdefault("OMARCHY_PATH", "/usr/share/omarchy")
sys.dont_write_bytecode = True

STOCK_COLLECTOR = os.path.join(os.environ["OMARCHY_PATH"], "bin", "omarchy-agent-usage-agy")
mod = SourceFileLoader("omarchy_agent_usage_agy", STOCK_COLLECTOR).load_module()

_orig_post = mod.post


def _gemini_group_from_quota(quota_data):
  if not isinstance(quota_data, dict):
    return None
  buckets = quota_data.get("buckets")
  if not isinstance(buckets, list):
    return None

  best_rem = None
  best_reset = ""
  for bucket in buckets:
    if not isinstance(bucket, dict):
      continue
    model_id = str(bucket.get("modelId") or "").lower()
    if not model_id.startswith("gemini-"):
      continue
    rem = bucket.get("remainingFraction", bucket.get("remaining_fraction"))
    if isinstance(rem, bool) or not isinstance(rem, (int, float)):
      continue
    reset = str(bucket.get("resetTime") or bucket.get("reset_time") or "")
    if best_rem is None or rem < best_rem or (rem == best_rem and reset and not best_reset):
      best_rem = float(rem)
      best_reset = reset

  if best_rem is None:
    return None

  entry = {
    "bucketId": "gemini-5h",
    "displayName": "Five Hour Limit Remaining",
    "window": "5h",
    "remainingFraction": best_rem,
  }
  if best_reset:
    entry["resetTime"] = best_reset
  return {
    "displayName": "Gemini",
    "buckets": [entry],
  }


def _patched_post(endpoint, token, body=None):
  data = _orig_post(endpoint, token, body)
  if endpoint == "retrieveUserQuotaSummary" and isinstance(data, dict) and "error" not in data:
    groups = data.get("groups")
    has_gemini = isinstance(groups, list) and any(
      isinstance(g, dict) and "gemini" in str(g.get("displayName") or "").lower()
      for g in groups
    )
    if not has_gemini:
      try:
        raw_quota = _orig_post("retrieveUserQuota", token, body)
        gemini_group = _gemini_group_from_quota(raw_quota)
        if gemini_group:
          merged_groups = [gemini_group] + ([g for g in groups if isinstance(g, dict)] if isinstance(groups, list) else [])
          data = dict(data)
          data["groups"] = merged_groups
      except Exception:
        pass
  return data


mod.post = _patched_post

if __name__ == "__main__":
  raise SystemExit(mod.main())
