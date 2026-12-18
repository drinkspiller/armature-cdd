#!/usr/bin/env python3
"""Instructional reel engine for `/arm-review` screencasts (ADR 0020).

Builds self-explaining demo reels on top of the ADR 0019 CDP recorder:

  1. Reel structure: intro card, a numbered title card on black before every
     scenario, narrated footage, and an outro card, with fades to and from black
     at every seam. Scenarios show the current implementation by default; a
     scenario may opt into a before/after comparison (`compare`).
  2. Reading-time pacing (`PACING`): every coach mark, beat hint, and card stays
     on screen for a duration computed from its word count. Explicit holds only
     raise the computed value.
  3. Unified Warm Amber design system (`DESIGN_TOKENS`): Direction C title cards
     with Warm Amber (`#FDD663`) accents, matching `#FDD663` spotlight rings,
     and `#FDD663` Warm Amber Note in-app callouts (`#181200` ink, >= 7:1
     contrast), using one referent rule across Beat Hints (`beat`) and Step
     Cards (`narrate`): `selector` present -> spotlight border + pointer tail;
     `selector` omitted -> tailless stage-narrative card.

In-app overlays are built only with `document.createElement`,
`document.createElementNS`, `.textContent`, and `.style` (TrustedTypes-safe).
The authoritative spec is
`armature/tracks/screencast-instructional-layer/design_spec.md`.
"""

import argparse
import base64
from collections.abc import Sequence
import json
import math
import os
import re
import shutil
import sys
import time
import urllib.request

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
  sys.path.insert(0, _SCRIPT_DIR)

import cdp_screencast_recorder as cdp  # pylint: disable=g-import-not-at-top

REFERENCE_WIDTH = 1920
REFERENCE_HEIGHT = 1080

DESIGN_TOKENS: dict[str, dict[str, object]] = {
    "color": {
        "card.bg": "#000000",
        "card.text": "#FFFFFF",
        "card.text-secondary": "#C8CCD4",
        "accent": "#FDD663",
        "coach.bg": "#FDD663",
        "coach.text": "#181200",
        "coach.text-secondary": "#332700",
        "coach.eyebrow": "#403000",
        "coach.border": "rgba(24,18,0,0.28)",
        "coach.step-on": "#181200",
        "coach.step-off": "rgba(24,18,0,0.22)",
        "coach.badge.before.bg": "#181200",
        "coach.badge.before.text": "#FDD663",
        "coach.badge.after.bg": "#181200",
        "coach.badge.after.text": "#81C995",
        "beat.bg": "#FDD663",
        "beat.text": "#181200",
        "beat.border": "rgba(24,18,0,0.28)",
        "state.before": "#FDD663",
        "state.after": "#81C995",
        "on-state": "#1B1300",
        "on-state.swatch": "#141414",
        "on-check": "#0D2614",
        "chip.bg": "#FDD663",
        "chip.text": "#181200",
        "chip.text-secondary": "#332700",
        "chip.border": "rgba(24,18,0,0.28)",
        "spot.ring": "#FDD663",
        "spot.glow": "rgba(253,214,99,0.45)",
        "spot.scrim": "rgba(0,0,0,0.57)",
        "cursor.fill": "#FFFFFF",
        "cursor.stroke": "#111111",
    },
    "font": {
        "family": (
            '"Google Sans Text", "Google Sans", system-ui, -apple-system,'
            ' "Segoe UI", Roboto, sans-serif'
        ),
        "mono": '"Google Sans Mono", ui-monospace, "SF Mono", Menlo, monospace',
    },
    # name: [size_px, line_height, weight, tracking_em]
    "type": {
        "card.number": [300, 1.0, 700, -0.04],
        "card.kicker": [20, 1.3, 700, 0.16],
        "card.headline": [70, 1.08, 700, -0.015],
        "card.body": [30, 1.45, 400, 0.0],
        "card.watch": [26, 1.4, 400, 0.0],
        "outro.item": [30, 1.3, 400, 0.0],
        "recap.header": [20, 1.3, 500, 0.14],
        "recap.label": [26, 1.3, 500, 0.0],
        "recap.takeaway": [34, 1.3, 500, 0.0],
        "coach.eyebrow": [16, 1.3, 700, 0.10],
        "coach.badge": [16, 1.0, 700, 0.06],
        "coach.primary": [30, 1.3, 500, 0.0],
        "coach.secondary": [22, 1.45, 400, 0.0],
        "beat.text": [22, 1.35, 500, 0.0],
        "chip": [18, 1.0, 500, 0.0],
    },
    "radius": {
        "coach": 18,
        "beat": 12,
        "spot": 14,
        "recap.thumb": 14,
        "recap.swatch": 8,
        "pill": 999,
        "step": 3,
    },
    "shadow": {
        "coach": "0 16px 48px rgba(0,0,0,0.46)",
        "beat": "0 12px 32px rgba(0,0,0,0.42)",
        "chip": "0 12px 32px rgba(0,0,0,0.42)",
        "cursor": "drop-shadow(0 2px 4px rgba(0,0,0,0.40))",
    },
    "motion": {
        "ease.ui": "cubic-bezier(0.2, 0, 0, 1)",
        "fast_ms": 160,
        "base_ms": 240,
        "slow_ms": 400,
        "ripple_ms": 450,
    },
    "layout": {
        "card.pad_x": 160,
        "card.number_col": 520,
        "card.col_gap": 72,
        "coach.width": 640,
        "coach.pad": [26, 28, 22, 28],
        "coach.gap": 36,
        "coach.margin": 40,
        "coach.below_threshold": 500,
        "beat.max_width": 460,
        "beat.pad": [13, 18, 13, 18],
        "beat.gap": 24,
        "tail.size": 16,
        "spot.pad": 8,
        "spot.stroke": 4,
        "spot.glow_blur": 32,
        "spot.glow_spread": 8,
        "chip.top": 32,
        "chip.height": 38,
        "chip.pad_x": 16,
        "chip.gap": 10,
        "cursor.size": 34,
        "cursor.hotspot": 0.55,
        "recap.pad": [72, 96, 64, 96],
        "recap.gap": 36,
        "recap.col_gap": 40,
    },
}

# (foreground token, background token, minimum ratio, label). A background of
# "<token>@white" means `<token>` composited over white (worst case).
CONTRAST_PAIRS: list[tuple[str, str, float, str]] = [
    ("coach.text", "coach.bg", 7.0, "coach primary"),
    ("coach.text-secondary", "coach.bg", 7.0, "coach secondary"),
    ("coach.eyebrow", "coach.bg", 7.0, "coach eyebrow"),
    ("beat.text", "beat.bg", 7.0, "beat hint text"),
    (
        "coach.badge.before.text",
        "coach.badge.before.bg",
        7.0,
        "coach BEFORE badge",
    ),
    (
        "coach.badge.after.text",
        "coach.badge.after.bg",
        7.0,
        "coach AFTER badge",
    ),
    ("on-state", "state.before", 7.0, "BEFORE badge"),
    ("on-state", "state.after", 7.0, "AFTER badge"),
    ("card.text", "card.bg", 7.0, "card headline"),
    ("card.text-secondary", "card.bg", 7.0, "card body"),
    ("accent", "card.bg", 7.0, "card number and kicker"),
    ("chip.text", "chip.bg", 7.0, "chip text"),
    ("chip.text-secondary", "chip.bg", 7.0, "fast-forward elapsed clock"),
    ("on-check", "state.after", 7.0, "outro check"),
    ("on-state.swatch", "state.before", 7.0, "recap BEFORE swatch"),
    ("on-state.swatch", "state.after", 7.0, "recap AFTER swatch"),
    ("coach.step-on", "coach.bg", 3.0, "active step dot (non-text)"),
]

PACING: dict[str, float] = {
    "coach.min": 2.0,
    "coach.settle": 0.65,
    "coach.wpm": 240.0,
    "beat.min": 1.3,
    "beat.settle": 0.5,
    "card.min": 2.7,
    "card.settle": 1.0,
    "card.wpm": 270.0,
    "recap.min": 3.3,
    "recap.settle": 1.7,
    "recap.wpm": 210.0,
    "interstitial.hold": 1.3,
    "cursor.min_s": 0.4,
    "cursor.max_s": 0.75,
    "cursor.near_px": 200.0,
    "cursor.far_px": 1200.0,
    "click.dwell": 0.55,
    "click.observe_min": 1.0,
    "click.result_delay": 0.35,
    "type.cps": 18.0,
    "scene.settle": 0.7,
    "ff.margin": 0.7,
    "ff.sample_default": 0.9,
    "fade.in": 0.35,
    "fade.out": 0.4,
    "fade.through": 0.25,
    "fps.capture": 10.0,
    "fps.output": 30.0,
}

CONTENT_LIMITS: dict[str, int] = {
    "card.headline": 48,
    "card.body": 100,
    "card.watch": 80,
    "coach.primary": 90,
    "coach.secondary": 120,
    "beat.text": 48,
    "recap.takeaway": 110,
    "outro.item": 60,
}

STEP_ACTIONS = (
    "narrate",
    "beat",
    "click",
    "drag",
    "type",
    "record_realtime",
    "wait_for_js",
    "navigate",
    "mask_secrets",
    "eval",
    "screenshot",
)


def _is_number(value: object) -> bool:
  """Returns True for finite int/float values (excluding bool)."""
  return (
      isinstance(value, (int, float))
      and not isinstance(value, bool)
      and math.isfinite(value)
  )


# --------------------------------------------------------------------------
# Pacing
# --------------------------------------------------------------------------


def word_count(*texts: str | None) -> int:
  """Counts whitespace-separated words across `texts`, ignoring `None`."""
  return sum(len((t or "").split()) for t in texts)


def coach_hold_seconds(primary: str, secondary: str | None = None) -> float:
  """Returns the reading hold for a coach mark (design spec Section 5)."""
  words = word_count(primary, secondary)
  return max(
      PACING["coach.min"],
      PACING["coach.settle"] + words / PACING["coach.wpm"] * 60.0,
  )


def beat_hold_seconds(text: str) -> float:
  """Returns the reading hold for a compact beat callout."""
  words = word_count(text)
  return max(
      PACING["beat.min"],
      PACING["beat.settle"] + words / PACING["coach.wpm"] * 60.0,
  )


def card_hold_seconds(
    headline: str,
    body: str | None = None,
    watch: str | None = None,
    items: list[str] | tuple[str, ...] = (),
) -> float:
  """Returns the reading hold for a title card; the kicker is not counted."""
  words = word_count(headline, body, watch, *items)
  return max(
      PACING["card.min"],
      PACING["card.settle"] + words / PACING["card.wpm"] * 60.0,
  )


def recap_hold_seconds(takeaway: str) -> float:
  """Returns the reading hold for a compare recap card."""
  words = word_count(takeaway)
  return max(
      PACING["recap.min"],
      PACING["recap.settle"] + words / PACING["recap.wpm"] * 60.0,
  )


def resolve_hold(computed: float, override: float | None) -> float:
  """Applies an explicit hold, which may only raise the computed value."""
  if override is None:
    return computed
  return max(computed, float(override))


def cursor_travel_seconds(distance_ref_px: float) -> float:
  """Maps cursor travel distance (reference px) to 0.4-0.75 s, linear."""
  near, far = PACING["cursor.near_px"], PACING["cursor.far_px"]
  frac = min(1.0, max(0.0, (distance_ref_px - near) / (far - near)))
  return PACING["cursor.min_s"] + frac * (
      PACING["cursor.max_s"] - PACING["cursor.min_s"]
  )


# --------------------------------------------------------------------------
# Contrast
# --------------------------------------------------------------------------


def _parse_color(value: str) -> tuple[float, float, float, float]:
  """Parses `#RRGGBB` or `rgba(r,g,b,a)` into 0-255 channels plus alpha."""
  v = value.strip()
  if v.startswith("#"):
    h = v[1:]
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 1.0)
  if v.startswith("rgba(") and v.endswith(")"):
    parts = [p.strip() for p in v[5:-1].split(",")]
    return (float(parts[0]), float(parts[1]), float(parts[2]), float(parts[3]))
  raise ValueError(f"Unsupported color: {value!r}")


def _composite(fg: str, bg_hex: str) -> str:
  """Composites a possibly translucent `fg` over an opaque `bg_hex`."""
  r, g, b, a = _parse_color(fg)
  br, bgc, bb, _ = _parse_color(bg_hex)
  mix = [round(c * a + d * (1 - a)) for c, d in ((r, br), (g, bgc), (b, bb))]
  return "#{:02X}{:02X}{:02X}".format(*mix)


def _relative_luminance(hex_color: str) -> float:
  """Computes WCAG relative luminance for an opaque color."""
  r, g, b, _ = _parse_color(hex_color)

  def channel(c: float) -> float:
    c /= 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast_ratio(fg: str, bg: str) -> float:
  """Returns the WCAG contrast ratio between two opaque colors."""
  la, lb = sorted(
      (_relative_luminance(fg), _relative_luminance(bg)), reverse=True
  )
  return (la + 0.05) / (lb + 0.05)


def token_contrast_report() -> list[dict[str, object]]:
  """Computes the contrast ratio of every pair in `CONTRAST_PAIRS`."""
  colors = DESIGN_TOKENS["color"]
  report = []
  for fg_key, bg_key, minimum, label in CONTRAST_PAIRS:
    if bg_key.endswith("@white"):
      bg = _composite(str(colors[bg_key[: -len("@white")]]), "#FFFFFF")
    else:
      bg = str(colors[bg_key])
    ratio = contrast_ratio(str(colors[fg_key]), bg)
    report.append({
        "label": label,
        "fg": fg_key,
        "bg": bg_key,
        "ratio": round(ratio, 1),
        "minimum": minimum,
        "passes": ratio >= minimum,
    })
  return report


# --------------------------------------------------------------------------
# Recipe validation
# --------------------------------------------------------------------------


_COPY_HYGIENE_CHECKS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"\b_*[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b"),
        "contains snake_case code identifier",
    ),
    (
        re.compile(r"\b_*[A-Z]{2,}(?:_[A-Z0-9]+)+\b"),
        "contains ALL_CAPS constant/enum",
    ),
    (
        re.compile(
            r"(?<![A-Za-z0-9_:])/(?:api|v[0-9]+|rpc|graphql|internal|"
            r"google|cns|tmp|usr|etc|var|opt|home|src)/[^\s\"'`)]*"
        ),
        "contains internal API route or filesystem path",
    ),
    (
        re.compile(r"\b[a-zA-Z_][a-zA-Z0-9_]*\(\)"),
        "contains function call syntax",
    ),
    (
        re.compile(
            r"\b(?:cleanly|seamlessly|effortlessly|leverage|robust|delve|"
            r"tapestry|testament|groundbreaking)\b",
            re.IGNORECASE,
        ),
        "contains AI-filler phrasing; use plain UX copy",
    ),
    (
        re.compile(
            r"\b(?:mesh|GLB|latches?|read-only|RPC|payload|unmatched)\b",
            re.IGNORECASE,
        ),
        (
            "contains backend/test jargon; describe what is visible on screen"
            " in plain language"
        ),
    ),
    (
        re.compile(
            r"\bstatus\s+(?:stays\s+at|is|=)\s+(?:none|null)\b",
            re.IGNORECASE,
        ),
        "contains internal state jargon; describe what the user sees instead",
    ),
)


def _check_len(
    warnings: list[str], where: str, limit_key: str, text: str | None
) -> None:
  """Adds a warning when `text` exceeds its content limit."""
  if text and len(text) > CONTENT_LIMITS[limit_key]:
    warnings.append(
        f"{where}: {len(text)} chars exceeds {limit_key} limit"
        f" {CONTENT_LIMITS[limit_key]}"
    )


def _check_copy_hygiene(
    warnings: list[str], where: str, text: str | None
) -> None:
  """Adds a warning when on-screen text includes code jargon or AI filler."""
  if not text:
    return
  for pattern, reason in _COPY_HYGIENE_CHECKS:
    match = pattern.search(text)
    if match:
      warnings.append(f"{where}: {reason} ({match.group(0)!r})")


def _validate_optional_non_neg_number(
    value: object, loc: str, field: str, errors: list[str]
) -> None:
  """Rejects non-numeric, boolean, non-finite, or negative timing values."""
  if value is None:
    return
  if not _is_number(value) or float(value) < 0.0:
    errors.append(f"{loc}: {field} must be a non-negative finite number")


def _validate_beat_value(
    beat_val: object, loc: str, errors: list[str], warnings: list[str]
) -> None:
  """Validates an optional `beat` field attached to a `click` or `type`."""
  if isinstance(beat_val, str):
    if not beat_val.strip():
      errors.append(f"{loc}: beat string must be non-empty")
      return
    _check_len(warnings, f"{loc}.beat", "beat.text", beat_val)
    _check_copy_hygiene(warnings, f"{loc}.beat", beat_val)
    return
  if isinstance(beat_val, dict):
    text = beat_val.get("text")
    if not isinstance(text, str) or not text.strip():
      errors.append(f"{loc}: beat must be a string or an object with text")
      return
    _validate_optional_non_neg_number(
        beat_val.get("hold_seconds"),
        f"{loc}.beat",
        "hold_seconds",
        errors,
    )
    _check_len(warnings, f"{loc}.beat", "beat.text", text)
    _check_copy_hygiene(warnings, f"{loc}.beat", text)
    return
  errors.append(f"{loc}: beat must be a string or an object with text")


def _validate_target_url(
    url: object,
    where: str,
    allow_prototype_harness: bool,
    errors: list[str],
) -> None:
  """Rejects non-http(s) URLs unless `allow_prototype_harness` is True."""
  if not isinstance(url, str) or not url.strip():
    return
  if not allow_prototype_harness and not cdp.is_live_http_url(url):
    errors.append(
        f"{where}: rejected synthetic URL {url!r} (set"
        " allow_prototype_harness=true to allow non-http(s) URLs)"
    )


def _validate_steps(
    steps: object,
    where: str,
    errors: list[str],
    warnings: list[str],
    allow_prototype_harness: bool = False,
) -> None:
  """Validates a step list, beat hints, and narration copy hygiene."""
  if not isinstance(steps, list) or not steps:
    errors.append(f"{where}.steps must be a non-empty list")
    return
  for i, step in enumerate(steps):
    loc = f"{where}.steps[{i}]"
    if not isinstance(step, dict) or step.get("action") not in STEP_ACTIONS:
      errors.append(f"{loc}: unknown or missing action")
      continue
    action = step["action"]
    if action in ("click", "drag", "type", "beat"):
      if not step.get("selector"):
        errors.append(f"{loc}: {action} requires selector")
    if action == "drag":
      raw_to_sel = step.get("to_selector")
      if "to_selector" in step and raw_to_sel is not None:
        if not isinstance(raw_to_sel, str) or not raw_to_sel.strip():
          errors.append(f"{loc}: drag to_selector must be a non-empty str")
      has_to_sel = isinstance(raw_to_sel, str) and bool(raw_to_sel.strip())
      has_dx = "dx" in step
      has_dy = "dy" in step
      if not has_to_sel and not (has_dx or has_dy):
        errors.append(f"{loc}: drag requires to_selector or numeric dx/dy")
      if has_dx and not _is_number(step["dx"]):
        errors.append(f"{loc}: drag dx must be a number")
      if has_dy and not _is_number(step["dy"]):
        errors.append(f"{loc}: drag dy must be a number")
      for off_key in ("from_offset", "to_offset"):
        if off_key in step and step[off_key] is not None:
          off = step[off_key]
          if (
              not isinstance(off, (list, tuple))
              or len(off) != 2
              or not (_is_number(off[0]) and _is_number(off[1]))
          ):
            errors.append(f"{loc}: {off_key} must be a [dx, dy] number pair")
      if "duration_s" in step and step["duration_s"] is not None:
        dur = step["duration_s"]
        if not _is_number(dur) or float(dur) < 0.1 or float(dur) > 15.0:
          errors.append(f"{loc}: drag duration_s must be in [0.1, 15.0]")
    if action == "record_realtime":
      dur = step.get("duration_s")
      if not _is_number(dur) or float(dur) < 0.2 or float(dur) > 20.0:
        errors.append(
            f"{loc}: record_realtime requires duration_s in [0.2, 20.0]"
        )
      if "label" in step and step["label"] is not None:
        lbl = step["label"]
        if not isinstance(lbl, str) or not lbl.strip():
          errors.append(f"{loc}: record_realtime label must be a non-empty str")
        else:
          _check_len(warnings, f"{loc}.label", "beat.text", lbl)
          _check_copy_hygiene(warnings, f"{loc}.label", lbl)
      if "selector" in step and step["selector"] is not None:
        if (
            not isinstance(step["selector"], str)
            or not step["selector"].strip()
        ):
          errors.append(f"{loc}: record_realtime selector must be non-empty")
    if action == "narrate" and not step.get("text"):
      errors.append(f"{loc}: narrate requires text")
    if action == "beat":
      text = step.get("text")
      if not isinstance(text, str) or not text.strip():
        errors.append(f"{loc}: beat requires text")
      else:
        _check_len(warnings, loc, "beat.text", text)
        _check_copy_hygiene(warnings, loc, text)
      _validate_optional_non_neg_number(
          step.get("hold_seconds"), loc, "hold_seconds", errors
      )
      _validate_optional_non_neg_number(
          step.get("hover_delay_s"), loc, "hover_delay_s", errors
      )
    if action == "type" and "value" not in step:
      errors.append(f"{loc}: type requires value")
    if action == "wait_for_js" and not step.get("predicate_js"):
      errors.append(f"{loc}: wait_for_js requires predicate_js")
    if action == "navigate":
      nav_url = step.get("url")
      if not isinstance(nav_url, str) or not nav_url.strip():
        errors.append(f"{loc}: navigate requires url")
      else:
        _validate_target_url(
            nav_url, f"{loc}.url", allow_prototype_harness, errors
        )
    if action == "eval" and not step.get("expression"):
      errors.append(f"{loc}: eval requires expression")
    if action == "screenshot" and not step.get("path"):
      errors.append(f"{loc}: screenshot requires path")
    if action in ("click", "drag", "type") and step.get("beat") is not None:
      _validate_beat_value(step["beat"], loc, errors, warnings)
    if (
        action in ("click", "drag", "type", "record_realtime")
        and step.get("narrate") is not None
    ):
      nar = step["narrate"]
      if not isinstance(nar, dict) or not nar.get("text"):
        errors.append(f"{loc}: narrate must be an object with text")
    narration = step.get("narrate") if action != "narrate" else step
    if isinstance(narration, dict):
      nar_loc = loc if action == "narrate" else f"{loc}.narrate"
      _validate_optional_non_neg_number(
          narration.get("hold_seconds"), nar_loc, "hold_seconds", errors
      )
      _check_len(warnings, loc, "coach.primary", narration.get("text"))
      _check_len(warnings, loc, "coach.secondary", narration.get("secondary"))
      _check_copy_hygiene(warnings, f"{loc}.text", narration.get("text"))
      _check_copy_hygiene(
          warnings, f"{loc}.secondary", narration.get("secondary")
      )


def validate_reel_spec(spec: object) -> tuple[list[str], list[str]]:
  """Validates a v2 `reel` recipe and returns `(errors, warnings)`."""
  if not isinstance(spec, dict):
    return (["spec must be a JSON object"], [])
  errors: list[str] = []
  warnings: list[str] = []
  reel = spec.get("reel")
  if not isinstance(reel, dict):
    return (["missing top-level 'reel' object"], [])
  cdp.validate_common_spec_options(spec, errors)
  raw_allow_proto = spec.get("allow_prototype_harness")
  allow_proto = isinstance(raw_allow_proto, bool) and raw_allow_proto
  for key in ("title", "summary"):
    if not reel.get(key):
      errors.append(f"reel.{key} is required")
  _check_len(warnings, "reel.title", "card.headline", reel.get("title"))
  _check_len(warnings, "reel.summary", "card.body", reel.get("summary"))
  _check_copy_hygiene(warnings, "reel.title", reel.get("title"))
  _check_copy_hygiene(warnings, "reel.summary", reel.get("summary"))
  scenarios = reel.get("scenarios")
  if not isinstance(scenarios, list) or not scenarios:
    errors.append("reel.scenarios must be a non-empty list")
    scenarios = []
  seen_ids: set[str] = set()
  for k, sc in enumerate(scenarios):
    where = f"reel.scenarios[{k}]"
    if not isinstance(sc, dict):
      errors.append(f"{where} must be an object")
      continue
    for key in ("id", "title", "goal", "watch_for"):
      if not sc.get(key):
        errors.append(f"{where}.{key} is required")
    if sc.get("id") in seen_ids:
      errors.append(f"{where}.id {sc.get('id')!r} is duplicated")
    seen_ids.add(str(sc.get("id")))
    _check_len(warnings, f"{where}.title", "card.headline", sc.get("title"))
    _check_len(warnings, f"{where}.goal", "card.body", sc.get("goal"))
    _check_len(
        warnings, f"{where}.watch_for", "card.watch", sc.get("watch_for")
    )
    _check_copy_hygiene(warnings, f"{where}.title", sc.get("title"))
    _check_copy_hygiene(warnings, f"{where}.goal", sc.get("goal"))
    _check_copy_hygiene(warnings, f"{where}.watch_for", sc.get("watch_for"))
    compare = sc.get("compare")
    if compare is not None:
      if not isinstance(compare, dict):
        errors.append(f"{where}.compare must be an object")
        continue
      for side in ("before", "after"):
        variant = compare.get(side)
        if not isinstance(variant, dict) or not (
            isinstance(variant.get("url"), str) and variant["url"].strip()
        ):
          errors.append(f"{where}.compare.{side}.url is required")
          continue
        _validate_target_url(
            variant.get("url"),
            f"{where}.compare.{side}.url",
            allow_proto,
            errors,
        )
        _validate_steps(
            variant.get("steps"),
            f"{where}.compare.{side}",
            errors,
            warnings,
            allow_prototype_harness=allow_proto,
        )
      if not compare.get("takeaway"):
        errors.append(f"{where}.compare.takeaway is required")
      _check_len(
          warnings,
          f"{where}.compare.takeaway",
          "recap.takeaway",
          compare.get("takeaway"),
      )
      _check_copy_hygiene(
          warnings, f"{where}.compare.takeaway", compare.get("takeaway")
      )
    else:
      sc_url = sc.get("url")
      if not isinstance(sc_url, str) or not sc_url.strip():
        errors.append(f"{where}.url is required unless compare is set")
      else:
        _validate_target_url(sc_url, f"{where}.url", allow_proto, errors)
      _validate_steps(
          sc.get("steps"),
          where,
          errors,
          warnings,
          allow_prototype_harness=allow_proto,
      )
  outro = reel.get("outro")
  items = outro.get("items") if isinstance(outro, dict) else None
  if not isinstance(items, list) or not items:
    errors.append("reel.outro.items must be a non-empty list")
  else:
    if len(items) > 6:
      warnings.append("reel.outro.items: more than 6 items")
    for i, item in enumerate(items):
      _check_len(warnings, f"reel.outro.items[{i}]", "outro.item", item)
      _check_copy_hygiene(warnings, f"reel.outro.items[{i}]", item)
  return (errors, warnings)


def coach_step_total(steps: list[dict[str, object]]) -> int:
  """Counts steps that show a coach mark (`narrate`, or narrated actions)."""
  total = 0
  for step in steps:
    action = step.get("action")
    if action == "narrate" or (
        action in ("click", "drag", "type", "record_realtime")
        and isinstance(step.get("narrate"), dict)
    ):
      total += 1
  return total


# --------------------------------------------------------------------------
# Browser-side overlay (Direction B) and cards (Direction C)
# --------------------------------------------------------------------------

_OVERLAY_JS_TEMPLATE = r"""
(() => {
  const T = __TOKENS__;
  if (window.__armRec && document.getElementById('armature-rec-root')) {
    return true;
  }
  const s = () => window.innerHeight / 1080;
  const px = (v) => (v * s()).toFixed(2) + 'px';
  const C = T.color, Y = T.type, L = T.layout, R = T.radius, M = T.motion;
  const font = (k) => {
    const t = Y[k];
    return 'font:' + t[2] + ' ' + px(t[0]) + '/' + t[1] + ' ' +
        T.font.family + ';letter-spacing:' + t[3] + 'em;';
  };

  const root = document.createElement('div');
  root.id = 'armature-rec-root';
  root.style.cssText = 'position:fixed;inset:0;width:100vw;height:100vh;' +
      'max-width:none;max-height:none;margin:0;padding:0;border:0;' +
      'background:transparent;overflow:visible;pointer-events:none;' +
      'z-index:2147483646;';
  const style = document.createElement('style');
  style.textContent = `
    #armature-rec-root::backdrop {
      display: none !important;
      background: transparent !important;
    }
    @keyframes armRecCoachIn {
      from { opacity: 0; transform: translateY(8px); }
      to { opacity: 1; transform: none; }
    }
    @keyframes armRecRipple {
      from { opacity: 0.6; transform: translate(-50%, -50%) scale(0.4); }
      to { opacity: 0; transform: translate(-50%, -50%) scale(1.6); }
    }
    .cdp-demo-masked-secret,
    input[type="password"],
    [data-secret],
    [name*="token" i],
    [name*="secret" i],
    [name*="key" i],
    [name*="password" i] {
      -webkit-text-security: disc !important;
      filter: blur(5px) !important;
    }
  `;
  root.appendChild(style);

  const spot = document.createElement('div');
  spot.id = 'armature-rec-spot';
  spot.style.cssText = 'position:fixed;display:none;border-radius:' +
      px(R.spot) + ';box-shadow:0 0 0 9999px ' + C['spot.scrim'] +
      ',0 0 0 ' + px(L['spot.stroke']) + ' ' + C['spot.ring'] + ',0 0 ' +
      px(L['spot.glow_blur']) + ' ' + px(L['spot.glow_spread']) + ' ' +
      C['spot.glow'] + ';transition:left ' + M.slow_ms + 'ms ' +
      M['ease.ui'] + ',top ' + M.slow_ms + 'ms ' + M['ease.ui'] +
      ',width ' + M.slow_ms + 'ms ' + M['ease.ui'] + ',height ' +
      M.slow_ms + 'ms ' + M['ease.ui'] + ';';
  root.appendChild(spot);

  const chips = document.createElement('div');
  chips.style.cssText = 'position:fixed;left:50%;transform:translateX(-50%);' +
      'top:' + px(L['chip.top']) + ';display:flex;gap:' + px(L['chip.gap']) +
      ';';
  const mkChip = (id) => {
    const c = document.createElement('div');
    c.id = id;
    c.style.cssText = 'display:none;align-items:center;box-sizing:border-box;' +
        'gap:' + px(L['chip.gap'] - 2) + ';height:' + px(L['chip.height']) +
        ';padding:0 ' + px(L['chip.pad_x']) + ';border-radius:999px;' +
        'background:' + C['chip.bg'] + ';color:' + C['chip.text'] + ';' +
        'border:1.5px solid ' + C['chip.border'] + ';box-shadow:' +
        T.shadow.chip + ';' + font('chip') + 'white-space:nowrap;';
    chips.appendChild(c);
    return c;
  };
  const ffChip = mkChip('armature-rec-ff-chip');
  root.appendChild(chips);

  const mkTail = (bg) => {
    const t = document.createElement('div');
    t.style.cssText = 'position:absolute;display:none;background:' + bg +
        ';transform:rotate(45deg);pointer-events:none;';
    return t;
  };

  const coach = document.createElement('div');
  coach.id = 'armature-rec-coach';
  const pad = L['coach.pad'];
  coach.style.cssText = 'position:fixed;display:none;box-sizing:border-box;' +
      'width:' + px(L['coach.width']) + ';padding:' + px(pad[0]) + ' ' +
      px(pad[1]) + ' ' + px(pad[2]) + ' ' + px(pad[3]) + ';background:' +
      C['coach.bg'] + ';color:' + C['coach.text'] + ';border:1.5px solid ' +
      C['coach.border'] + ';border-radius:' + px(R.coach) + ';box-shadow:' +
      T.shadow.coach + ';';
  const coachBody = document.createElement('div');
  const coachTail = mkTail(C['coach.bg']);
  coach.appendChild(coachTail);
  coach.appendChild(coachBody);
  coach.addEventListener('animationend', () => { coach.style.animation = 'none'; });
  root.appendChild(coach);

  const beat = document.createElement('div');
  beat.id = 'armature-rec-beat';
  beat.addEventListener('animationend', () => { beat.style.animation = 'none'; });
  const bpad = L['beat.pad'];
  beat.style.cssText = 'position:fixed;display:none;box-sizing:border-box;' +
      'width:max-content;max-width:' + px(L['beat.max_width']) + ';padding:' +
      px(bpad[0]) + ' ' + px(bpad[1]) + ' ' + px(bpad[2]) + ' ' +
      px(bpad[3]) + ';background:' + C['beat.bg'] + ';color:' +
      C['beat.text'] + ';border:1.5px solid ' + C['beat.border'] +
      ';border-radius:' + px(R.beat) + ';box-shadow:' + T.shadow.beat +
      ';' + font('beat.text');
  const beatBody = document.createElement('span');
  const beatTail = mkTail(C['beat.bg']);
  beat.appendChild(beatTail);
  beat.appendChild(beatBody);
  root.appendChild(beat);

  const NS = 'http://www.w3.org/2000/svg';
  const cursor = document.createElementNS(NS, 'svg');
  cursor.id = 'armature-rec-cursor';
  cursor.setAttribute('viewBox', '0 0 24 24');
  cursor.style.cssText = 'position:fixed;left:0;top:0;width:' +
      px(L['cursor.size']) + ';height:' + px(L['cursor.size']) +
      ';filter:' + T.shadow.cursor + ';transform:translate(-3px,-2px);';
  const path = document.createElementNS(NS, 'path');
  path.setAttribute('d', 'M4 2l15 11-6.5 1.2L16 21l-3 1.4-3.6-6.8L4 20z');
  path.setAttribute('fill', C['cursor.fill']);
  path.setAttribute('stroke', C['cursor.stroke']);
  path.setAttribute('stroke-width', '1.4');
  path.setAttribute('stroke-linejoin', 'round');
  cursor.appendChild(path);
  root.appendChild(cursor);

  (document.body || document.documentElement).appendChild(root);

__TOP_LAYER_PROMOTER__
  const promoteTopLayer = createTopLayerPromoter(root);
  promoteTopLayer(false);

  const rectOf = (sel) => {
    if (!sel) return null;
    const el = document.querySelector(sel);
    if (!el) return null;
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) return null;
    return {left: r.left, top: r.top, right: r.right, bottom: r.bottom,
            width: r.width, height: r.height};
  };

  const isVisibleTip = (tip) => {
    if (!tip || root.contains(tip)) return false;
    const tr = tip.getBoundingClientRect();
    if (tr.width <= 0 || tr.height <= 0) return false;
    const cs = getComputedStyle(tip);
    return cs.display !== 'none' && cs.visibility !== 'hidden' &&
        parseFloat(cs.opacity || '1') > 0.05;
  };

  // Union of the target rect and any visible associated tooltip so the
  // spotlight ring keeps hovered tooltips undimmed and coach/beat bubbles
  // anchor outside the tooltip instead of covering it.
  const spotRectOf = (sel) => {
    const base = rectOf(sel);
    if (!base) return null;
    const el = document.querySelector(sel);
    let left = base.left, top = base.top,
        right = base.right, bottom = base.bottom;
    const expand = (tr) => {
      left = Math.min(left, tr.left);
      top = Math.min(top, tr.top);
      right = Math.max(right, tr.right);
      bottom = Math.max(bottom, tr.bottom);
    };
    const linkedIds = ((el && el.getAttribute('aria-describedby')) || '')
        .trim().split(' ').filter(Boolean);
    const seen = new Set();
    for (const id of linkedIds) {
      const tip = document.getElementById(id);
      if (tip && tip.getAttribute('role') === 'tooltip' && isVisibleTip(tip)) {
        seen.add(tip);
        expand(tip.getBoundingClientRect());
      }
    }
    const maxGap = 48 * s();
    for (const tip of document.querySelectorAll('[role="tooltip"]')) {
      if (seen.has(tip) || !isVisibleTip(tip)) continue;
      const tr = tip.getBoundingClientRect();
      const dx = Math.max(0, tr.left - base.right, base.left - tr.right);
      const dy = Math.max(0, tr.top - base.bottom, base.top - tr.bottom);
      if (dx <= maxGap && dy <= maxGap) expand(tr);
    }
    return {left, top, right, bottom,
            width: right - left, height: bottom - top};
  };

  const positionTail = (tail, borderColor, side, r, bx, by, bw, bh, corner) => {
    if (!r || side === 'center' || side === 'overlap') {
      tail.style.display = 'none';
      return false;
    }
    const k = s();
    const ts = L['tail.size'] * k;
    const off = -(ts / 2 + 1) + 'px';
    const edgeB = '1.5px solid ' + borderColor;
    const padMin = (corner + 10) * k;
    const padX = Math.min(padMin, Math.max(0, (bw - ts) / 2));
    const padY = Math.min(padMin, Math.max(0, (bh - ts) / 2));
    tail.style.display = 'block';
    tail.style.width = ts + 'px';
    tail.style.height = ts + 'px';
    tail.style.left = '';
    tail.style.right = '';
    tail.style.top = '';
    tail.style.bottom = '';
    tail.style.borderLeft = 'none';
    tail.style.borderTop = 'none';
    tail.style.borderRight = 'none';
    tail.style.borderBottom = 'none';
    if (side === 'below' || side === 'above') {
      const cx = (r.left + r.right) / 2 - bx - ts / 2;
      const maxX = Math.max(padX, bw - padX - ts);
      tail.style.left = Math.min(maxX, Math.max(padX, cx)) + 'px';
      if (side === 'below') {
        tail.style.top = off;
        tail.style.borderLeft = edgeB;
        tail.style.borderTop = edgeB;
      } else {
        tail.style.bottom = off;
        tail.style.borderRight = edgeB;
        tail.style.borderBottom = edgeB;
      }
    } else {
      const cy = (r.top + r.bottom) / 2 - by - ts / 2;
      const maxY = Math.max(padY, bh - padY - ts);
      tail.style.top = Math.min(maxY, Math.max(padY, cy)) + 'px';
      if (side === 'right') {
        tail.style.left = off;
        tail.style.borderLeft = edgeB;
        tail.style.borderBottom = edgeB;
      } else {
        tail.style.right = off;
        tail.style.borderRight = edgeB;
        tail.style.borderTop = edgeB;
      }
    }
    return true;
  };

  const placeBubble = (bubble, tail, borderColor, sel, gapRef, cornerRef) => {
    const W = window.innerWidth, H = window.innerHeight, k = s();
    const gap = gapRef * k, m = L['coach.margin'] * k;
    const bw = bubble.offsetWidth, bh = bubble.offsetHeight;
    const r = spotRectOf(sel);
    let left, top, side = 'center';
    if (!r) {
      left = (W - bw) / 2;
      top = H - bh - m;
    } else {
      const ring = (L['spot.pad'] + L['spot.stroke']) * k;
      const box = {left: r.left - ring, top: r.top - ring,
                   right: r.right + ring, bottom: r.bottom + ring};
      const hLeft = Math.min(W - bw - m, Math.max(m, (r.left + r.right - bw) / 2));
      const vTop = Math.min(H - bh - m,
                            Math.max(m, (box.top + box.bottom - bh) / 2));
      const fits = (y) => y >= m && y + bh <= H - m;
      const belowY = box.bottom + gap, aboveY = box.top - bh - gap;
      const rightX = box.right + gap, leftX = box.left - bw - gap;
      const order = r.top < L['coach.below_threshold'] * k ?
          ['below', 'above'] : ['above', 'below'];
      const cands = {
        below: fits(belowY) ? [hLeft, belowY] : null,
        above: fits(aboveY) ? [hLeft, aboveY] : null,
        right: rightX + bw <= W - m ? [rightX, vTop] : null,
        left: leftX >= m ? [leftX, vTop] : null,
      };
      const roomR = W - box.right, roomL = box.left;
      order.push(roomR >= roomL ? 'right' : 'left',
                 roomR >= roomL ? 'left' : 'right');
      side = order.find((name) => cands[name]);
      if (side) {
        [left, top] = cands[side];
      } else {
        side = 'overlap';
        left = hLeft;
        top = (box.top - m) > (H - m - box.bottom) ? m : H - bh - m;
      }
    }
    bubble.style.left = left + 'px';
    bubble.style.top = top + 'px';
    const tailed = positionTail(
        tail, borderColor, side, r, left, top, bw, bh, cornerRef);
    return {left, top, width: bw, height: bh, side, tailed};
  };

  const api = {
    rect: rectOf,
    cursor(x, y, pressed) {
      promoteTopLayer();
      cursor.style.left = x + 'px';
      cursor.style.top = y + 'px';
      cursor.style.transform = pressed ?
          'translate(-3px,-2px) scale(0.9)' : 'translate(-3px,-2px)';
      return true;
    },
    ripple(x, y) {
      promoteTopLayer();
      const r = document.createElement('div');
      const d = 44 * s();
      r.style.cssText = 'position:fixed;left:' + x + 'px;top:' + y +
          'px;width:' + d + 'px;height:' + d + 'px;border-radius:50%;' +
          'border:' + px(3) + ' solid ' + C.accent + ';animation:armRecRipple ' +
          M.ripple_ms + 'ms ' + M['ease.ui'] + ' forwards;';
      root.appendChild(r);
      setTimeout(() => r.remove(), M.ripple_ms + 50);
      return true;
    },
    spot(sel) {
      promoteTopLayer();
      const r = spotRectOf(sel);
      if (!r) { spot.style.display = 'none'; return null; }
      const p = L['spot.pad'] * s();
      spot.style.display = 'block';
      spot.style.left = (r.left - p) + 'px';
      spot.style.top = (r.top - p) + 'px';
      spot.style.width = (r.width + 2 * p) + 'px';
      spot.style.height = (r.height + 2 * p) + 'px';
      return r;
    },
    ff(text, elapsed) {
      promoteTopLayer();
      ffChip.replaceChildren();
      if (!text) { ffChip.style.display = 'none'; return true; }
      const label = document.createElement('span');
      label.textContent = text;
      const clock = document.createElement('span');
      clock.textContent = elapsed || '';
      clock.style.cssText = 'font-family:' + T.font.mono + ';color:' +
          C['chip.text-secondary'] + ';';
      ffChip.appendChild(label);
      ffChip.appendChild(clock);
      ffChip.style.display = 'inline-flex';
      return true;
    },
    coach(o) {
      promoteTopLayer();
      beat.style.display = 'none';
      coachBody.replaceChildren();
      const eyebrow = document.createElement('div');
      eyebrow.id = 'armature-rec-coach-eyebrow';
      eyebrow.style.cssText = 'display:flex;align-items:center;gap:' +
          px(10) + ';margin-bottom:' + px(10) + ';color:' +
          C['coach.eyebrow'] + ';text-transform:uppercase;' +
          font('coach.eyebrow');
      if (o.state) {
        const badge = document.createElement('span');
        badge.id = 'armature-rec-coach-badge';
        badge.textContent = o.state === 'before' ? 'BEFORE' : 'AFTER';
        badge.style.cssText = 'display:inline-flex;align-items:center;' +
            'height:' + px(26) + ';padding:0 ' + px(10) + ';border-radius:' +
            '999px;background:' + C['coach.badge.' + o.state + '.bg'] +
            ';color:' + C['coach.badge.' + o.state + '.text'] + ';' +
            font('coach.badge');
        eyebrow.appendChild(badge);
      }
      const stepText = document.createElement('span');
      stepText.textContent = 'Step ' + o.step + ' of ' + o.steps;
      eyebrow.appendChild(stepText);
      coachBody.appendChild(eyebrow);
      const primary = document.createElement('div');
      primary.id = 'armature-rec-coach-primary';
      primary.textContent = o.primary;
      primary.style.cssText = font('coach.primary') + 'color:' +
          C['coach.text'] + ';';
      coachBody.appendChild(primary);
      if (o.secondary) {
        const sec = document.createElement('div');
        sec.id = 'armature-rec-coach-secondary';
        sec.textContent = o.secondary;
        sec.style.cssText = font('coach.secondary') + 'color:' +
            C['coach.text-secondary'] + ';margin-top:' + px(8) + ';';
        coachBody.appendChild(sec);
      }
      const dots = document.createElement('div');
      dots.id = 'armature-rec-coach-steps';
      dots.style.cssText = 'display:flex;gap:' + px(6) + ';margin-top:' +
          px(18) + ';';
      for (let i = 1; i <= o.steps; i++) {
        const d = document.createElement('i');
        d.style.cssText = 'display:block;width:' + px(26) + ';height:' +
            px(5) + ';border-radius:' + px(R.step) + ';background:' +
            (i <= o.step ? C['coach.step-on'] : C['coach.step-off']) + ';';
        dots.appendChild(d);
      }
      coachBody.appendChild(dots);
      coach.style.display = 'block';
      coach.style.animation = 'none';
      void coach.offsetHeight;
      coach.style.animation = 'armRecCoachIn ' + M.base_ms + 'ms ' +
          M['ease.ui'] + ' both';
      return placeBubble(
          coach, coachTail, C['coach.border'], o.selector,
          L['coach.gap'], R.coach);
    },
    beat(o) {
      promoteTopLayer();
      coach.style.display = 'none';
      beatBody.textContent = o.text || '';
      beat.style.display = 'inline-flex';
      beat.style.animation = 'none';
      void beat.offsetHeight;
      beat.style.animation = 'armRecCoachIn ' + M.base_ms + 'ms ' +
          M['ease.ui'] + ' both';
      return placeBubble(
          beat, beatTail, C['beat.border'], o.selector,
          L['beat.gap'], R.beat);
    },
    place(sel) {
      promoteTopLayer();
      return placeBubble(
          coach, coachTail, C['coach.border'], sel, L['coach.gap'], R.coach);
    },
    clearBeat() {
      beat.style.display = 'none';
      return true;
    },
    clearCoach() {
      coach.style.display = 'none';
      beat.style.display = 'none';
      spot.style.display = 'none';
      return true;
    },
    setVisible(v) {
      root.style.display = v ? '' : 'none';
      if (v) {
        promoteTopLayer(true);
      } else if (typeof root.hidePopover === 'function') {
        try {
          if (root.matches(':popover-open')) root.hidePopover();
        } catch (_e) {}
      }
      return true;
    },
  };
  window.__armRec = api;
  return true;
})()
"""

_CARD_JS_TEMPLATE = r"""
(() => {
  const T = __TOKENS__;
  window.__armRecCard = (spec) => {
    const s = window.innerHeight / 1080;
    const px = (v) => (v * s).toFixed(2) + 'px';
    const C = T.color, Y = T.type, L = T.layout, R = T.radius;
    const font = (k) => {
      const t = Y[k];
      return 'font:' + t[2] + ' ' + px(t[0]) + '/' + t[1] + ' ' +
          T.font.family + ';letter-spacing:' + t[3] + 'em;';
    };
    const el = (tag, css, text) => {
      const e = document.createElement(tag);
      if (css) e.style.cssText = css;
      if (text != null) e.textContent = text;
      return e;
    };
    document.documentElement.style.cssText = 'background:' + C['card.bg'] + ';';
    document.body.replaceChildren();
    document.body.style.cssText = 'margin:0;background:' + C['card.bg'] +
        ';color:' + C['card.text'] + ';overflow:hidden;';
    const root = el('div', 'position:fixed;inset:0;background:' +
        C['card.bg'] + ';');
    root.id = 'armature-rec-card';
    document.body.appendChild(root);

    const textColumn = () => {
      const col = el('div', '');
      if (spec.kicker) {
        col.appendChild(el('div', font('card.kicker') +
            'text-transform:uppercase;color:' + C.accent + ';', spec.kicker));
      }
      if (spec.headline) {
        col.appendChild(el('h1', font('card.headline') + 'margin:' + px(16) +
            ' 0 ' + px(22) + ';color:' + C['card.text'] + ';',
            spec.headline));
      }
      if (spec.body) {
        col.appendChild(el('p', font('card.body') + 'margin:0;color:' +
            C['card.text-secondary'] + ';', spec.body));
      }
      if (spec.watch) {
        const w = el('div', font('card.watch') + 'margin-top:' + px(26) +
            ';padding-left:' + px(18) + ';border-left:' + px(4) + ' solid ' +
            C.accent + ';color:' + C['card.text'] + ';');
        const b = el('b', 'font-weight:700;', 'Watch for: ');
        w.appendChild(b);
        w.appendChild(document.createTextNode(spec.watch));
        col.appendChild(w);
      }
      if (spec.items) {
        const ul = el('ul', 'list-style:none;padding:0;margin:' + px(28) +
            ' 0 0;display:grid;gap:' + px(16) + ';');
        for (const item of spec.items) {
          const li = el('li', 'display:flex;align-items:center;gap:' +
              px(16) + ';' + font('outro.item') + 'color:' + C['card.text'] +
              ';');
          const d = px(40);
          li.appendChild(el('span', 'flex:none;width:' + d + ';height:' + d +
              ';border-radius:50%;background:' + C['state.after'] + ';color:' +
              C['on-check'] + ';display:grid;place-items:center;font:700 ' +
              px(22) + ' ' + T.font.family + ';', '\u2713'));
          li.appendChild(document.createTextNode(item));
          ul.appendChild(li);
        }
        col.appendChild(ul);
      }
      return col;
    };

    if (spec.type === 'recap') {
      const p = L['recap.pad'];
      const wrap = el('div', 'position:absolute;inset:0;display:grid;' +
          'align-content:center;gap:' + px(L['recap.gap']) + ';padding:' +
          px(p[0]) + ' ' + px(p[1]) + ' ' + px(p[2]) + ' ' + px(p[3]) + ';');
      wrap.appendChild(el('div', font('recap.header') +
          'text-transform:uppercase;color:' + C['card.text-secondary'] + ';',
          spec.header));
      const pair = el('div', 'display:grid;grid-template-columns:1fr 1fr;' +
          'gap:' + px(L['recap.col_gap']) + ';');
      for (const side of ['before', 'after']) {
        const fig = el('figure', 'margin:0;display:grid;gap:' + px(16) + ';');
        const img = el('img', 'width:100%;aspect-ratio:16/9;object-fit:cover;' +
            'object-position:top left;border-radius:' + px(R['recap.thumb']) +
            ';background:#222;display:block;');
        img.alt = side;
        img.src = spec[side + '_image'];
        fig.appendChild(img);
        const cap = el('figcaption', 'display:flex;align-items:center;gap:' +
            px(12) + ';' + font('recap.label') + 'color:' + C['card.text'] +
            ';');
        cap.appendChild(el('span', 'display:inline-flex;align-items:center;' +
            'height:' + px(32) + ';padding:0 ' + px(12) + ';border-radius:' +
            px(R['recap.swatch']) + ';background:' + C['state.' + side] +
            ';color:' + C['on-state.swatch'] + ';font:700 ' + px(18) + ' ' +
            T.font.family + ';letter-spacing:0.08em;',
            side === 'before' ? 'BEFORE' : 'AFTER'));
        cap.appendChild(document.createTextNode(spec[side + '_label'] || ''));
        fig.appendChild(cap);
        pair.appendChild(fig);
      }
      wrap.appendChild(pair);
      wrap.appendChild(el('div', font('recap.takeaway') + 'max-width:' +
          px(1500) + ';color:' + C['card.text'] + ';', spec.takeaway));
      root.appendChild(wrap);
    } else if (spec.type === 'numbered') {
      const grid = el('div', 'position:absolute;inset:0;display:grid;' +
          'grid-template-columns:' + px(L['card.number_col']) + ' 1fr;' +
          'align-items:center;column-gap:' + px(L['card.col_gap']) +
          ';padding:0 ' + px(L['card.pad_x']) + ';');
      grid.appendChild(el('div', font('card.number') + 'color:' + C.accent +
          ';text-align:right;', spec.number));
      grid.appendChild(textColumn());
      root.appendChild(grid);
    } else {
      const solo = el('div', 'position:absolute;inset:0;display:grid;' +
          'align-content:center;padding:0 ' + px(L['card.pad_x']) + ';');
      solo.appendChild(textColumn());
      root.appendChild(solo);
    }
    const waits = [document.fonts ? document.fonts.ready : null];
    for (const img of root.querySelectorAll('img')) {
      waits.push(img.decode ? img.decode().catch(() => null) : null);
    }
    return Promise.all(waits).then(() => true);
  };
  return true;
})()
"""


def build_overlay_js(tokens: dict[str, dict[str, object]] | None = None) -> str:
  """Returns the in-app overlay bootstrap JS with `tokens` inlined."""
  return _OVERLAY_JS_TEMPLATE.replace(
      "__TOKENS__", json.dumps(tokens or DESIGN_TOKENS)
  ).replace("__TOP_LAYER_PROMOTER__", cdp.TOP_LAYER_PROMOTER_JS)


def build_card_js(tokens: dict[str, dict[str, object]] | None = None) -> str:
  """Returns the card renderer bootstrap JS with `tokens` inlined."""
  return _CARD_JS_TEMPLATE.replace(
      "__TOKENS__", json.dumps(tokens or DESIGN_TOKENS)
  )


REEL_OVERLAY_JS = build_overlay_js()
REEL_CARD_JS = build_card_js()


# --------------------------------------------------------------------------
# Recorder
# --------------------------------------------------------------------------


class ReelRecorder(cdp.CDPRecorder):
  """CDP recorder with Direction B overlays, cards, segments, and fades."""

  def __init__(self, *args, **kwargs):
    """Initializes the recorder and its segment staging directory.

    Args:
      *args: Positional arguments forwarded to `CDPRecorder`.
      **kwargs: Keyword arguments forwarded to `CDPRecorder`.
    """
    super().__init__(*args, **kwargs)
    self.segment_root = os.path.join(
        os.path.dirname(self.frame_dir), f"{self.name}_segments"
    )
    if os.path.exists(self.segment_root):
      shutil.rmtree(self.segment_root)
    os.makedirs(self.segment_root, exist_ok=True)
    self.segments: list[str] = []
    self._segment_frame_dirs: list[str] = []
    self.frame_log: list[dict[str, object]] = []
    self._segment_label = ""
    self._segment_count = 0
    self.scenario_id: str | None = None

  # ---- overlay plumbing -------------------------------------------------

  @property
  def scale(self) -> float:
    """Returns the reference-to-viewport scale factor (height / 1080)."""
    return self.height / REFERENCE_HEIGHT

  def ensure_overlay(self) -> None:
    """Mounts the Direction B overlay and restores cursor state."""
    self.eval_js(REEL_OVERLAY_JS)
    self.eval_js(
        f"window.__armRec.cursor({self.cur_x:.1f}, {self.cur_y:.1f}, false)"
    )

  def highlight(self, selector: str | None = None) -> None:
    """Shows the spotlight ring around `selector`, or clears it."""
    self.ensure_overlay()
    self.eval_js(f"window.__armRec.spot({json.dumps(selector or '')})")

  def save_clean_screenshot(self, out_path: str) -> str:
    """Captures a PNG with the reel overlay hidden."""
    with open(out_path, "wb") as f:
      f.write(self.clean_png())
    return out_path

  def clean_png(self) -> bytes:
    """Returns PNG bytes of the page with the overlay temporarily hidden."""
    self.eval_js("window.__armRec && window.__armRec.setVisible(false)")
    shot = self.call("Page.captureScreenshot", {"format": "png"})
    self.eval_js("window.__armRec && window.__armRec.setVisible(true)")
    return base64.b64decode(str(shot["data"]))

  # ---- segments ---------------------------------------------------------

  def begin_segment(self, label: str) -> None:
    """Starts a new segment with its own frame directory."""
    self._segment_count += 1
    self._segment_label = label
    self.frame_dir = os.path.join(
        self.segment_root, f"{self._segment_count:02d}_{label}_frames"
    )
    os.makedirs(self.frame_dir, exist_ok=True)
    self._segment_frame_dirs.append(self.frame_dir)
    self.frame_idx = 0

  def end_segment(self, fade_in: float, fade_out: float) -> str | None:
    """Encodes the current segment at the output frame rate with fades."""
    if self.frame_idx == 0:
      return None
    duration = self.frame_idx / self.fps
    fade_out_start = max(0.0, duration - fade_out)
    out_fps = int(PACING["fps.output"])
    vf = (
        f"fps={out_fps},fade=t=in:st=0:d={fade_in:.3f},"
        f"fade=t=out:st={fade_out_start:.3f}:d={fade_out:.3f}"
    )
    target = os.path.join(
        self.segment_root,
        f"{self._segment_count:02d}_{self._segment_label}.mp4",
    )
    cdp.run_ffmpeg(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-y",
            "-framerate",
            str(self.fps),
            "-i",
            os.path.join(self.frame_dir, "frame_%04d.png"),
            "-vf",
            vf,
            "-an",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "fast",
            "-crf",
            "20",
            "-r",
            str(out_fps),
            target,
        ],
        context=f"segment '{self._segment_label}' encode",
    )
    self.segments.append(target)
    return target

  def cleanup_scratch_frames(self) -> list[str]:
    """Removes per-segment intermediate PNG frame directories.

    Preserves encoded segment `.mp4` clips inside `self.segment_root` so
    keyframe extraction and scenario re-stitching remain intact.

    Returns:
      List of deleted frame directory paths.
    """
    removed: list[str] = []
    candidates = list(self._segment_frame_dirs)
    if self._initial_frame_dir and self._initial_frame_dir not in candidates:
      candidates.append(self._initial_frame_dir)
    for frame_dir in candidates:
      if frame_dir and os.path.isdir(frame_dir):
        shutil.rmtree(frame_dir)
        removed.append(frame_dir)
    return removed

  def _log(
      self,
      kind: str,
      text: str,
      computed: float,
      frames: int,
      fades: float = 0.0,
      **extra: object,
  ) -> None:
    """Appends a readability record for a coach mark or card."""
    held = frames / self.fps
    entry: dict[str, object] = {
        "segment": self._segment_label,
        "kind": kind,
        "text": text,
        "computed_hold_s": round(computed, 3),
        "held_s": round(held, 3),
        "readable_s": round(held - fades, 3),
        "scenario_id": self.scenario_id,
    }
    entry.update(extra)
    self.frame_log.append(entry)

  def hold_frames(self, seconds: float) -> int:
    """Holds the current frame for `seconds` and returns frames written."""
    count = max(1, int(round(seconds * self.fps)))
    self.snap_frame(repeat=count)
    return count

  # ---- cursor and input ---------------------------------------------------

  def move_to(self, x: float, y: float, steps: int | None = None) -> None:
    """Moves the cursor with distance-scaled `easeInOutCubic` travel."""
    x0, y0 = self.cur_x, self.cur_y
    dist_ref = ((x - x0) ** 2 + (y - y0) ** 2) ** 0.5 / self.scale
    if steps is None:
      steps = max(1, int(round(cursor_travel_seconds(dist_ref) * self.fps)))
    for i in range(1, steps + 1):
      t = i / steps
      ease = 4 * t * t * t if t < 0.5 else 1 - pow(-2 * t + 2, 3) / 2
      self.cur_x = x0 + (x - x0) * ease
      self.cur_y = y0 + (y - y0) * ease
      self.eval_js(
          f"window.__armRec.cursor({self.cur_x:.1f}, {self.cur_y:.1f}, false)"
      )
      self.snap_frame(repeat=1)
    # Dispatch a real CDP mouseMoved at the destination so CSS :hover states
    # and pointerenter-driven tooltips activate on the live page.
    self.call(
        "Input.dispatchMouseEvent",
        {
            "type": "mouseMoved",
            "x": float(x),
            "y": float(y),
            "pointerType": "mouse",
        },
    )

  def _hotspot(self, selector: str) -> tuple[float, float]:
    """Returns the click hotspot (55% / 55%) inside `selector`."""
    rect = self.eval_js(f"window.__armRec.rect({json.dumps(selector)})")
    if not isinstance(rect, dict):
      where = self.eval_js("location.href + ' (' + document.readyState + ')'")
      raise RuntimeError(f"Target not found or hidden: {selector} on {where}")
    k = float(DESIGN_TOKENS["layout"]["cursor.hotspot"])
    return (
        float(rect["left"]) + float(rect["width"]) * k,
        float(rect["top"]) + float(rect["height"]) * k,
    )

  def _center(
      self,
      selector: str,
      offset: list[float] | tuple[float, float] | None = None,
  ) -> tuple[float, float]:
    """Returns the exact center of `selector` plus optional `[ox, oy]` offset."""
    rect = self.eval_js(f"window.__armRec.rect({json.dumps(selector)})")
    if not isinstance(rect, dict):
      where = self.eval_js("location.href + ' (' + document.readyState + ')'")
      raise RuntimeError(f"Target not found or hidden: {selector} on {where}")
    ox = float(offset[0]) if offset else 0.0
    oy = float(offset[1]) if offset else 0.0
    return (
        float(rect["left"]) + float(rect["width"]) * 0.5 + ox,
        float(rect["top"]) + float(rect["height"]) * 0.5 + oy,
    )

  def _dispatch_click(self, x: float, y: float) -> None:
    """Dispatches a real left click at viewport `(x, y)`."""
    for kind in ("mousePressed", "mouseReleased"):
      self.call(
          "Input.dispatchMouseEvent",
          {"type": kind, "x": x, "y": y, "button": "left", "clickCount": 1},
      )

  def drag(
      self,
      selector: str,
      narration: dict[str, object] | None,
      step: int,
      steps: int,
      state: str | None = None,
      to_selector: str | None = None,
      dx: float = 0.0,
      dy: float = 0.0,
      from_offset: list[float] | tuple[float, float] | None = None,
      to_offset: list[float] | tuple[float, float] | None = None,
      duration_s: float = 0.9,
      observe: bool = True,
      beat: str | dict[str, object] | None = None,
  ) -> None:
    """Travels to `selector`, drags smoothly while capturing live frames, releases."""
    self.ensure_overlay()
    self.eval_js("window.__armRec.clearCoach()")
    x0, y0 = self._center(selector, from_offset)
    if to_selector:
      x1, y1 = self._center(to_selector, to_offset)
    else:
      x1, y1 = x0 + float(dx), y0 + float(dy)
    self.eval_js(f"window.__armRec.spot({json.dumps(selector)})")
    self.move_to(x0, y0)
    beat_placement: dict[str, object] = {}
    beat_text = ""
    beat_computed = 0.0
    if beat is not None:
      if isinstance(beat, str):
        beat_text, beat_override = beat, None
      else:
        beat_text = str(beat.get("text", ""))
        beat_override = beat.get("hold_seconds")
      beat_placement = self.show_beat(selector, beat_text)
      beat_computed = resolve_hold(beat_hold_seconds(beat_text), beat_override)
      dwell_s = max(PACING["click.dwell"], beat_computed)
    else:
      dwell_s = PACING["click.dwell"]
    dwell_frames = self.hold_frames(dwell_s)
    if beat_text:
      self._log(
          "beat",
          beat_text,
          beat_computed,
          dwell_frames,
          placement=beat_placement.get("side"),
          tailed=beat_placement.get("tailed"),
      )
    self.eval_js("window.__armRec.clearBeat(); window.__armRec.spot('')")
    self.call(
        "Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x0, "y": y0}
    )
    self.eval_js(
        f"window.__armRec.cursor({x0:.1f}, {y0:.1f}, true);"
        f" window.__armRec.ripple({x0:.1f}, {y0:.1f});"
    )
    if not _is_number(duration_s) or float(duration_s) <= 0:
      raise ValueError(
          f"drag duration_s must be a positive number, got {duration_s!r}"
      )
    self.call(
        "Input.dispatchMouseEvent",
        {
            "type": "mousePressed",
            "x": x0,
            "y": y0,
            "button": "left",
            "buttons": 1,
            "clickCount": 1,
        },
    )
    drag_steps = max(4, int(round(float(duration_s) * self.fps)))
    step_dt = float(duration_s) / drag_steps
    try:
      self.snap_frame(repeat=1)
      for i in range(1, drag_steps + 1):
        t0 = time.monotonic()
        t = i / drag_steps
        ease = 4 * t * t * t if t < 0.5 else 1 - pow(-2 * t + 2, 3) / 2
        cx = x0 + (x1 - x0) * ease
        cy = y0 + (y1 - y0) * ease
        self.cur_x, self.cur_y = cx, cy
        self.call(
            "Input.dispatchMouseEvent",
            {
                "type": "mouseMoved",
                "x": cx,
                "y": cy,
                "button": "left",
                "buttons": 1,
            },
        )
        self.eval_js(f"window.__armRec.cursor({cx:.1f}, {cy:.1f}, true)")
        self.snap_frame(repeat=1)
        rem = step_dt - (time.monotonic() - t0)
        if rem > 0:
          time.sleep(rem)
    finally:
      try:
        self.call(
            "Input.dispatchMouseEvent",
            {
                "type": "mouseReleased",
                "x": self.cur_x,
                "y": self.cur_y,
                "button": "left",
                "buttons": 0,
                "clickCount": 1,
            },
        )
      except Exception:  # pylint: disable=broad-except
        pass
      try:
        self.eval_js(
            f"window.__armRec && window.__armRec.cursor({self.cur_x:.1f},"
            f" {self.cur_y:.1f}, false)"
        )
      except Exception:  # pylint: disable=broad-except
        pass
    self.snap_frame(repeat=2)
    self._log("drag", beat_text or selector, float(duration_s), drag_steps + 3)
    if not narration:
      if observe:
        self.hold_frames(PACING["click.observe_min"])
      return
    self.hold_frames(PACING["click.result_delay"])
    self.ensure_overlay()
    target = narration.get("selector")
    text = str(narration.get("text", ""))
    secondary = narration.get("secondary")
    placement = self.show_coach(
        str(target) if target else None,
        text,
        str(secondary) if secondary else None,
        step,
        steps,
        state,
    )
    computed = resolve_hold(
        max(
            PACING["click.observe_min"],
            coach_hold_seconds(text, str(secondary or "")),
        ),
        narration.get("hold_seconds"),
    )
    frames = self.hold_frames(computed)
    self._log(
        "coach",
        text,
        computed,
        frames,
        badge=state,
        placement=placement.get("side"),
        tailed=placement.get("tailed"),
    )

  def record_realtime(
      self,
      duration_s: float,
      label: str | None = None,
      selector: str | None = None,
      narration: dict[str, object] | None = None,
      step: int = 1,
      steps: int = 1,
      state: str | None = None,
  ) -> int:
    """Captures true 1x real-time frames for `duration_s` without freezing."""
    if not _is_number(duration_s) or float(duration_s) <= 0:
      raise ValueError(
          f"record_realtime duration_s must be positive, got {duration_s!r}"
      )
    dur_s = float(duration_s)
    self.ensure_overlay()
    self.eval_js("window.__armRec.clearCoach(); window.__armRec.clearBeat();")
    if selector:
      self.eval_js(f"window.__armRec.spot({json.dumps(selector)})")
    else:
      self.eval_js("window.__armRec.spot('')")
    total_frames = max(2, int(round(dur_s * self.fps)))
    frame_dt = 1.0 / self.fps
    start = time.monotonic()
    written = 0
    while written < total_frames:
      elapsed = time.monotonic() - start
      if label:
        shown_s = min(elapsed, dur_s)
        self.eval_js(
            f"window.__armRec.ff({json.dumps(label)},"
            f" {json.dumps(f'{shown_s:.1f}s')})"
        )
      due_after = int(round((time.monotonic() - start + frame_dt) * self.fps))
      rep = max(1, min(total_frames - written, due_after - written))
      self.snap_frame(repeat=rep)
      written += rep
      if written >= total_frames:
        break
      target_t = start + written * frame_dt
      rem = target_t - time.monotonic()
      if rem > 0:
        time.sleep(rem)
    self.eval_js("window.__armRec.ff('', ''); window.__armRec.spot('');")
    self._log("realtime", label or "Live playback", dur_s, written)
    if narration:
      raw_target = narration.get("selector")
      target = str(raw_target) if raw_target else None
      self.narrate(
          target,
          str(narration.get("text", "")),
          narration.get("secondary"),
          step,
          steps,
          state,
          narration.get("hold_seconds"),
          travel=(target is not None),
      )
    return written

  # ---- narration ----------------------------------------------------------

  def show_coach(
      self,
      selector: str | None,
      text: str,
      secondary: str | None,
      step: int,
      steps: int,
      state: str | None,
  ) -> dict[str, object]:
    """Spotlights `selector` and shows the coach mark beside it."""
    self.ensure_overlay()
    if selector:
      self.eval_js(f"window.__armRec.spot({json.dumps(selector)})")
    else:
      self.eval_js("window.__armRec.spot('')")
    placement = self.eval_js(
        "window.__armRec.coach("
        + json.dumps({
            "selector": selector or "",
            "primary": text,
            "secondary": secondary or "",
            "step": step,
            "steps": steps,
            "state": state,
        })
        + ")"
    )
    self._capture_transition()
    return placement if isinstance(placement, dict) else {}

  def _capture_transition(self) -> None:
    """Records the coach entrance and spotlight move until they settle.

    Screenshots are taken in real time, so holding the first frame right
    after showing the coach would freeze it mid-fade.
    """
    settle_s = (
        max(
            float(DESIGN_TOKENS["motion"]["base_ms"]),
            float(DESIGN_TOKENS["motion"]["slow_ms"]),
        )
        / 1000.0
        + 0.05
    )
    step = 1.0 / self.fps
    start = time.time()
    while time.time() - start < settle_s:
      self.snap_frame(repeat=1)
      time.sleep(step / 2)

  def show_beat(
      self, selector: str, text: str, spotlight: bool = True
  ) -> dict[str, object]:
    """Spotlights `selector` (plus any visible tooltip) and shows a beat hint."""
    self.ensure_overlay()
    self.eval_js(
        f"window.__armRec.spot({json.dumps(selector if spotlight else '')})"
    )
    placement = self.eval_js(
        "window.__armRec.beat("
        + json.dumps({"selector": selector, "text": text})
        + ")"
    )
    self._capture_transition()
    return placement if isinstance(placement, dict) else {}

  def beat(
      self,
      selector: str,
      text: str,
      hold_seconds: float | None = None,
      travel: bool = True,
      hover_delay_s: float = 0.45,
      spotlight: bool = True,
  ) -> float:
    """Shows a compact tailed beat hint on `selector` for its reading time."""
    self.ensure_overlay()
    self.eval_js("window.__armRec.clearCoach()")
    x, y = self._hotspot(selector)
    if spotlight:
      self.eval_js(f"window.__armRec.spot({json.dumps(selector)})")
    else:
      self.eval_js("window.__armRec.spot('')")
    if travel:
      self.move_to(x, y)
    else:
      self.call(
          "Input.dispatchMouseEvent",
          {
              "type": "mouseMoved",
              "x": float(x),
              "y": float(y),
              "pointerType": "mouse",
          },
      )
    if hover_delay_s > 0:
      time.sleep(hover_delay_s)
    placement = self.show_beat(selector, text, spotlight=spotlight)
    computed = resolve_hold(beat_hold_seconds(text), hold_seconds)
    frames = self.hold_frames(computed)
    self._log(
        "beat",
        text,
        computed,
        frames,
        placement=placement.get("side"),
        tailed=placement.get("tailed"),
    )
    return computed

  def narrate(
      self,
      selector: str | None,
      text: str,
      secondary: str | None,
      step: int,
      steps: int,
      state: str | None = None,
      hold_seconds: float | None = None,
      travel: bool = True,
  ) -> float:
    """Shows a coach mark and holds it for its computed reading time."""
    self.ensure_overlay()
    self.eval_js("window.__armRec.clearCoach()")
    if selector:
      x, y = self._hotspot(selector)
      self.eval_js(f"window.__armRec.spot({json.dumps(selector)})")
      if travel:
        self.move_to(x, y)
    placement = self.show_coach(selector, text, secondary, step, steps, state)
    computed = resolve_hold(coach_hold_seconds(text, secondary), hold_seconds)
    frames = self.hold_frames(computed)
    self._log(
        "coach",
        text,
        computed,
        frames,
        badge=state,
        placement=placement.get("side"),
        tailed=placement.get("tailed"),
    )
    return computed

  def click(
      self,
      selector: str,
      narration: dict[str, object] | None,
      step: int,
      steps: int,
      state: str | None = None,
      observe: bool = True,
      beat: str | dict[str, object] | None = None,
  ) -> None:
    """Travel, dwell (with optional beat hint), click, then observe."""
    self.ensure_overlay()
    self.eval_js("window.__armRec.clearCoach()")
    x, y = self._hotspot(selector)
    self.eval_js(f"window.__armRec.spot({json.dumps(selector)})")
    self.move_to(x, y)
    beat_placement: dict[str, object] = {}
    beat_text = ""
    beat_computed = 0.0
    if beat is not None:
      if isinstance(beat, str):
        beat_text, beat_override = beat, None
      else:
        beat_text = str(beat.get("text", ""))
        beat_override = beat.get("hold_seconds")
      beat_placement = self.show_beat(selector, beat_text)
      beat_computed = resolve_hold(beat_hold_seconds(beat_text), beat_override)
      dwell_s = max(PACING["click.dwell"], beat_computed)
    else:
      dwell_s = PACING["click.dwell"]
    dwell_frames = self.hold_frames(dwell_s)
    if beat_text:
      self._log(
          "beat",
          beat_text,
          beat_computed,
          dwell_frames,
          placement=beat_placement.get("side"),
          tailed=beat_placement.get("tailed"),
      )
    self.eval_js(
        f"window.__armRec.cursor({x:.1f}, {y:.1f}, true);"
        f" window.__armRec.ripple({x:.1f}, {y:.1f});"
    )
    self._dispatch_click(x, y)
    self.snap_frame(repeat=2)
    self.eval_js(f"window.__armRec.cursor({x:.1f}, {y:.1f}, false)")
    self.eval_js("window.__armRec.clearBeat(); window.__armRec.spot('')")
    if not narration:
      if observe:
        self.hold_frames(PACING["click.observe_min"])
      return
    self.hold_frames(PACING["click.result_delay"])
    self.ensure_overlay()
    target = narration.get("selector")
    text = str(narration.get("text", ""))
    secondary = narration.get("secondary")
    placement = self.show_coach(
        str(target) if target else None,
        text,
        str(secondary) if secondary else None,
        step,
        steps,
        state,
    )
    computed = resolve_hold(
        max(
            PACING["click.observe_min"],
            coach_hold_seconds(text, str(secondary or "")),
        ),
        narration.get("hold_seconds"),
    )
    frames = self.hold_frames(computed)
    self._log(
        "coach",
        text,
        computed,
        frames,
        badge=state,
        placement=placement.get("side"),
        tailed=placement.get("tailed"),
    )

  def type_text(
      self,
      selector: str,
      value: str,
      narration: dict[str, object] | None,
      step: int,
      steps: int,
      state: str | None = None,
      beat: str | dict[str, object] | None = None,
  ) -> None:
    """Clicks into `selector`, types `value` at `type.cps`, then observes."""
    self.click(selector, None, step, steps, state, observe=False, beat=beat)
    written = 0
    for i, ch in enumerate(value):
      self.call("Input.insertText", {"text": ch})
      due = int(round((i + 1) / PACING["type.cps"] * self.fps))
      while written < due:
        self.snap_frame(repeat=1)
        written += 1
    if not narration:
      self.hold_frames(PACING["click.observe_min"])
      return
    raw_target = narration.get("selector")
    target = str(raw_target) if raw_target else None
    self.narrate(
        target,
        str(narration.get("text", "")),
        narration.get("secondary"),
        step,
        steps,
        state,
        narration.get("hold_seconds"),
        travel=(target is not None and target != selector),
    )

  def fast_forward_wait(
      self,
      predicate_js: str,
      timeout_s: float = 300.0,
      capture_interval_s: float | None = None,
      phase_expr_js: str | None = None,
      fatal_error_selector: str | None = None,
  ) -> float:
    """Captures a labeled fast-forward segment until `predicate_js` is true."""
    interval = capture_interval_s or PACING["ff.sample_default"]
    speedup = max(1, round(interval * self.fps))
    self.ensure_overlay()
    self.eval_js("window.__armRec.clearCoach()")
    self.hold_frames(PACING["ff.margin"])
    start = time.time()
    while True:
      elapsed = time.time() - start
      phase = ""
      if phase_expr_js:
        try:
          phase = str(self.eval_js(phase_expr_js) or "")
        except RuntimeError:
          phase = ""
      label = f"Fast-forward \u00d7{speedup}" + (
          f" \u00b7 {phase}" if phase else ""
      )
      self.eval_js(
          f"window.__armRec.ff({json.dumps(label)},"
          f" {json.dumps(f'{int(elapsed)}s')})"
      )
      self.snap_frame(repeat=1)
      if fatal_error_selector and self.eval_js(
          "(() => { const el = document.querySelector("
          + json.dumps(fatal_error_selector)
          + "); if (!el) return false; const r = el.getBoundingClientRect();"
          " return r.width > 0 || r.height > 0; })()"
      ):
        self._diagnostic("fatal error banner visible")
        raise RuntimeError(
            f"Fatal error banner visible: {fatal_error_selector}"
        )
      if self.eval_js(f"Boolean(({predicate_js.strip().rstrip(';')}))"):
        break
      if elapsed > timeout_s:
        self._diagnostic(f"timed out after {timeout_s:.0f}s")
        raise TimeoutError(f"wait_for_js timed out after {timeout_s:.0f}s")
      time.sleep(interval)
    self.eval_js("window.__armRec.ff('', '')")
    self.hold_frames(PACING["ff.margin"])
    return time.time() - start

  def _diagnostic(self, reason: str) -> str:
    """Saves a diagnostic PNG for a stalled or failed wait."""
    target = os.path.join(self.out_dir, f"{self.name}_diagnostic.png")
    shot = self.call("Page.captureScreenshot", {"format": "png"})
    with open(target, "wb") as f:
      f.write(base64.b64decode(str(shot["data"])))
    self.frame_log.append(
        {"kind": "diagnostic", "reason": reason, "path": target}
    )
    return target

  # ---- tabs ---------------------------------------------------------------

  def _new_target(self) -> str:
    """Creates an `about:blank` page target and returns its id."""
    req = urllib.request.Request(
        f"http://127.0.0.1:{self.port}/json/new?about:blank", method="PUT"
    )
    with urllib.request.urlopen(req, timeout=5.0) as resp:
      return str(json.loads(resp.read().decode("utf-8"))["id"])

  def _close_target(self, target_id: str | None) -> None:
    """Closes a page target, ignoring errors."""
    if not target_id:
      return
    try:
      urllib.request.urlopen(
          f"http://127.0.0.1:{self.port}/json/close/{target_id}", timeout=3.0
      ).close()
    except OSError:
      pass

  def open_fresh_tab(self) -> None:
    """Moves recording to a new tab before loading the next variant.

    Each footage variant starts in its own tab so scenarios never share app
    state, and so the first load of every variant is a fresh navigation
    (managed Chrome can reject a later cross-origin `Page.navigate` in a tab
    that already handled input, with `net::ERR_BLOCKED_BY_ADMINISTRATOR`).
    """
    old_id = getattr(self, "_page_target_id", None)
    if old_id is None and self.attach_port is None:
      # First variant in a recorder-launched browser: retire its initial tab.
      with urllib.request.urlopen(
          f"http://127.0.0.1:{self.port}/json/list", timeout=5.0
      ) as resp:
        targets = json.loads(resp.read().decode("utf-8"))
      card_id = getattr(self, "_card_target_id", None)
      for target in targets:
        if target.get("type") == "page" and target.get("id") != card_id:
          old_id = str(target.get("id"))
          break
    new_id = self._new_target()
    if self.ws is not None:
      self.ws.close()
    self.ws = cdp.open_cdp_page_ws(self.port, new_id)
    self._page_target_id = new_id
    self.call("Page.bringToFront")
    self.call("Page.enable")
    self.call("Runtime.enable")
    self.call(
        "Emulation.setDeviceMetricsOverride",
        {
            "width": self.width,
            "height": self.height,
            "deviceScaleFactor": 1,
            "mobile": False,
        },
    )
    # Only ever closes tabs this recorder created (or the initial tab of a
    # browser it launched); an attached user browser keeps its own tabs.
    self._close_target(old_id)

  # ---- cards --------------------------------------------------------------

  def _card_tab(self) -> cdp.MiniCDPWebSocket:
    """Returns (creating on first use) the dedicated card tab's socket.

    Cards render in their own `about:blank` tab, so the recording tab and its
    app state are never touched by card rendering.
    """
    if getattr(self, "_card_ws", None) is not None:
      return self._card_ws
    self._card_target_id = self._new_target()
    ws = cdp.open_cdp_page_ws(self.port, self._card_target_id)
    ws.call("Page.enable")
    ws.call("Runtime.enable")
    ws.call(
        "Emulation.setDeviceMetricsOverride",
        {
            "width": self.width,
            "height": self.height,
            "deviceScaleFactor": 1,
            "mobile": False,
        },
    )
    self._card_ws = ws
    self._card_eval(REEL_CARD_JS)
    return ws

  def _card_eval(self, expr: str) -> object:
    """Evaluates `expr` in the card tab and returns its value."""
    res = self._card_ws.call(
        "Runtime.evaluate",
        {"expression": expr, "returnByValue": True, "awaitPromise": True},
    )
    if res.get("exceptionDetails"):
      raise RuntimeError(f"Card render failed: {res['exceptionDetails']}")
    result = res.get("result")
    return result.get("value") if isinstance(result, dict) else None

  def render_card(
      self,
      card: dict[str, object],
      computed: float,
      fade_in: float,
      fade_out: float,
      kind: str,
  ) -> None:
    """Renders a Direction C card in the card tab and holds it.

    The hold is extended by the fade durations so readable time stays at
    least `computed`.

    Args:
      card: Card spec passed to `window.__armRecCard` (type, text, images).
      computed: Reading-time hold in seconds before fades are added.
      fade_in: Fade-in duration of the enclosing segment, in seconds.
      fade_out: Fade-out duration of the enclosing segment, in seconds.
      kind: Frame-log kind (`card`, `interstitial`, or `recap`).
    """
    ws = self._card_tab()
    # Background tabs do not paint in headless Chrome, so screenshots of a
    # hidden card tab never resolve; bring it to the front first.
    ws.call("Page.bringToFront")
    self._card_eval("window.__armRecCard(" + json.dumps(card) + ")")
    time.sleep(0.05)
    shot = ws.call("Page.captureScreenshot", {"format": "png"})
    png = base64.b64decode(str(shot["data"]))
    count = max(1, int(round((computed + fade_in + fade_out) * self.fps)))
    for _ in range(count):
      path = os.path.join(self.frame_dir, f"frame_{self.frame_idx:04d}.png")
      with open(path, "wb") as f:
        f.write(png)
      self.frame_idx += 1
    text = str(card.get("headline") or card.get("takeaway") or "")
    self._log(kind, text, computed, count, fades=fade_in + fade_out)

  def close(self) -> None:
    """Closes the card tab and any recorder-created page tab, then Chrome."""
    ws = getattr(self, "_card_ws", None)
    if ws is not None:
      ws.close()
      self._card_ws = None
      self._close_target(self._card_target_id)
    page_id = getattr(self, "_page_target_id", None)
    if page_id is not None:
      if self.ws is not None:
        self.ws.close()
        self.ws = None
      self._close_target(page_id)
      self._page_target_id = None
    super().close()


# --------------------------------------------------------------------------
# Reel runner
# --------------------------------------------------------------------------


def _run_variant(
    rec: ReelRecorder,
    url: str,
    steps: list[dict[str, object]],
    state: str | None,
) -> bytes:
  """Runs one footage variant and returns a clean PNG of its final state."""
  total = coach_step_total(steps)
  n = 0
  rec.open_fresh_tab()
  rec.navigate(url)
  rec.hold_frames(PACING["scene.settle"])
  for step in steps:
    action = step["action"]
    if action == "narrate":
      n += 1
      rec.narrate(
          step.get("selector"),
          str(step["text"]),
          step.get("secondary"),
          n,
          total,
          state,
          step.get("hold_seconds"),
      )
    elif action == "beat":
      rec.beat(
          str(step["selector"]),
          str(step["text"]),
          step.get("hold_seconds"),
          hover_delay_s=(
              float(step["hover_delay_s"])
              if step.get("hover_delay_s") is not None
              else 0.45
          ),
          spotlight=bool(step.get("spotlight", True)),
      )
    elif action == "click":
      narration = (
          step.get("narrate") if isinstance(step.get("narrate"), dict) else None
      )
      if narration:
        n += 1
      rec.click(
          str(step["selector"]),
          narration,
          max(n, 1),
          max(total, 1),
          state,
          beat=step.get("beat"),
      )
    elif action == "drag":
      narration = (
          step.get("narrate") if isinstance(step.get("narrate"), dict) else None
      )
      if narration:
        n += 1
      rec.drag(
          str(step["selector"]),
          narration,
          max(n, 1),
          max(total, 1),
          state,
          to_selector=(
              str(step["to_selector"]).strip()
              if isinstance(step.get("to_selector"), str)
              and step["to_selector"].strip()
              else None
          ),
          dx=float(step.get("dx", 0.0)),
          dy=float(step.get("dy", 0.0)),
          from_offset=step.get("from_offset"),
          to_offset=step.get("to_offset"),
          duration_s=(
              float(step["duration_s"])
              if step.get("duration_s") is not None
              else 0.9
          ),
          beat=step.get("beat"),
      )
    elif action == "record_realtime":
      narration = (
          step.get("narrate") if isinstance(step.get("narrate"), dict) else None
      )
      if narration:
        n += 1
      rec.record_realtime(
          float(step["duration_s"]),
          label=str(step["label"]) if step.get("label") else None,
          selector=str(step["selector"]) if step.get("selector") else None,
          narration=narration,
          step=max(n, 1),
          steps=max(total, 1),
          state=state,
      )
    elif action == "type":
      narration = (
          step.get("narrate") if isinstance(step.get("narrate"), dict) else None
      )
      if narration:
        n += 1
      rec.type_text(
          str(step["selector"]),
          str(step["value"]),
          narration,
          max(n, 1),
          max(total, 1),
          state,
          beat=step.get("beat"),
      )
    elif action == "wait_for_js":
      rec.fast_forward_wait(
          str(step["predicate_js"]),
          timeout_s=float(step.get("timeout_s", 300.0)),
          capture_interval_s=step.get("capture_interval_s"),
          phase_expr_js=step.get("phase_expr_js"),
          fatal_error_selector=step.get("fatal_error_selector"),
      )
    elif action == "navigate":
      rec.navigate(str(step["url"]))
      rec.hold_frames(PACING["scene.settle"])
    elif action == "mask_secrets":
      rec.mask_sensitive_dom(step.get("extra_selectors"))
    elif action == "eval":
      rec.eval_js(str(step["expression"]))
    elif action == "screenshot":
      rec.save_clean_screenshot(str(step["path"]))
  final = rec.clean_png()
  rec.hold_frames(PACING["fade.out"])
  return final


def run_reel(spec: dict[str, object]) -> dict[str, object]:
  """Records a v2 instructional reel and returns output paths and logs."""
  errors, warnings = validate_reel_spec(spec)
  if errors:
    raise ValueError("Invalid reel spec:\n  " + "\n  ".join(errors))
  reel = spec["reel"]
  assert isinstance(reel, dict)
  raw_name = spec.get("name")
  name = "reel" if raw_name is None else str(raw_name)
  raw_out_dir = spec.get("out_dir")
  out_dir = os.path.abspath(
      str(raw_out_dir) if raw_out_dir is not None else "/tmp/armature_reels"
  )
  os.makedirs(out_dir, exist_ok=True)
  formats = cdp.normalize_formats(spec.get("formats"))
  raw_width = spec.get("width")
  width = 1440 if raw_width is None else int(raw_width)
  raw_height = spec.get("height")
  height = 900 if raw_height is None else int(raw_height)
  raw_gif_width = spec.get("gif_width")
  gif_width = 1080 if raw_gif_width is None else int(raw_gif_width)
  raw_gif_fps = spec.get("gif_fps")
  gif_fps = cdp.DEFAULT_GIF_FPS if raw_gif_fps is None else int(raw_gif_fps)
  raw_chrome_bin = spec.get("chrome_bin")
  chrome_bin = str(raw_chrome_bin) if raw_chrome_bin is not None else None
  raw_allow_proto = spec.get("allow_prototype_harness")
  allow_prototype_harness = (
      False if raw_allow_proto is None else bool(raw_allow_proto)
  )
  raw_webgl = spec.get("webgl")
  webgl = True if raw_webgl is None else bool(raw_webgl)
  raw_cleanup = spec.get("cleanup_scratch")
  cleanup_scratch = False if raw_cleanup is None else bool(raw_cleanup)
  fi, fo, ft = PACING["fade.in"], PACING["fade.out"], PACING["fade.through"]
  rec = ReelRecorder(
      name=name,
      out_dir=out_dir,
      scratch_dir=spec.get("scratch_dir"),
      width=width,
      height=height,
      fps=int(PACING["fps.capture"]),
      allow_prototype_harness=allow_prototype_harness,
      chrome_bin=chrome_bin,
      attach_port=spec.get("attach_port"),
      webgl=webgl,
  )
  scenarios = list(reel["scenarios"])
  total = len(scenarios)
  try:
    rec.begin_segment("intro")
    intro = {
        "type": "solo",
        "kicker": str(reel.get("kicker") or "Armature review"),
        "headline": reel["title"],
        "body": reel["summary"],
    }
    rec.render_card(
        intro, card_hold_seconds(reel["title"], reel["summary"]), fi, fo, "card"
    )
    rec.end_segment(fi, fo)

    for k, sc in enumerate(scenarios, start=1):
      rec.scenario_id = str(sc["id"])
      rec.begin_segment(f"s{k}_card")
      card = {
          "type": "numbered",
          "number": f"{k:02d}",
          "kicker": f"Scenario {k} of {total}",
          "headline": sc["title"],
          "body": sc["goal"],
          "watch": sc["watch_for"],
      }
      rec.render_card(
          card,
          card_hold_seconds(sc["title"], sc["goal"], sc["watch_for"]),
          fi,
          fo,
          "card",
      )
      rec.end_segment(fi, fo)
      compare = sc.get("compare")
      if not compare:
        rec.begin_segment(f"s{k}_current")
        _run_variant(rec, sc["url"], sc["steps"], None)
        rec.end_segment(fi, fo)
        continue
      rec.begin_segment(f"s{k}_before")
      before_png = _run_variant(
          rec, compare["before"]["url"], compare["before"]["steps"], "before"
      )
      rec.end_segment(fi, ft)
      rec.begin_segment(f"s{k}_switch")
      rec.render_card(
          {
              "type": "solo",
              "kicker": "Switching versions",
              "headline": "Now the new version",
          },
          PACING["interstitial.hold"],
          ft,
          ft,
          "interstitial",
      )
      rec.end_segment(ft, ft)
      rec.begin_segment(f"s{k}_after")
      after_png = _run_variant(
          rec, compare["after"]["url"], compare["after"]["steps"], "after"
      )
      rec.end_segment(ft, fo)
      if compare.get("recap", True):
        rec.begin_segment(f"s{k}_recap")
        recap = {
            "type": "recap",
            "header": f"Scenario {k} recap",
            "before_image": (
                "data:image/png;base64,"
                + base64.b64encode(before_png).decode("ascii")
            ),
            "after_image": (
                "data:image/png;base64,"
                + base64.b64encode(after_png).decode("ascii")
            ),
            "before_label": str(compare.get("before_label", "")),
            "after_label": str(compare.get("after_label", "")),
            "takeaway": compare["takeaway"],
        }
        rec.render_card(
            recap, recap_hold_seconds(compare["takeaway"]), fi, fo, "recap"
        )
        rec.end_segment(fi, fo)

    rec.scenario_id = None
    outro_cfg = reel.get("outro") or {}
    items = list(outro_cfg.get("items", []))
    outro_title = str(outro_cfg.get("title") or "What this reel verified")
    rec.begin_segment("outro")
    rec.render_card(
        {
            "type": "solo",
            "kicker": "Summary",
            "headline": outro_title,
            "items": items,
        },
        card_hold_seconds(outro_title, items=items),
        fi,
        fo,
        "card",
    )
    rec.end_segment(fi, fo)

    outputs = cdp.stitch_for_formats(
        clip_paths=rec.segments,
        out_dir=out_dir,
        name=name,
        formats=formats,
        gif_width=gif_width,
        gif_fps=gif_fps,
    )
    violations = readability_violations(rec.frame_log)
    all_warnings = list(warnings)
    for violation in violations:
      all_warnings.append(f"readability: {violation}")
    log_path = os.path.join(out_dir, f"{name}_frame_log.json")
    with open(log_path, "w", encoding="utf-8") as f:
      json.dump(
          {
              "warnings": all_warnings,
              "readability_violations": violations,
              "entries": rec.frame_log,
          },
          f,
          indent=2,
      )
    scratch_cleaned = False
    if cleanup_scratch:
      rec.cleanup_scratch_frames()
      scratch_cleaned = True
    return {
        "name": name,
        "mp4": outputs["mp4"],
        "webm": outputs["webm"],
        "gif": outputs["gif"],
        "formats": list(formats),
        "segments": list(rec.segments),
        "frame_log": log_path,
        "warnings": all_warnings,
        "readability_violations": violations,
        "scratch_cleaned": scratch_cleaned,
    }
  finally:
    rec.close()


def readability_violations(frame_log: list[dict[str, object]]) -> list[str]:
  """Lists overlays or cards readable for less than their computed hold."""
  problems = []
  for e in frame_log:
    if e.get("kind") in ("coach", "beat", "card", "interstitial", "recap"):
      readable = float(e.get("readable_s", 0.0))
      # One frame of tolerance for rounding to the capture frame rate.
      if readable + 1.0 / PACING["fps.capture"] < float(e["computed_hold_s"]):
        problems.append(
            f"{e.get('segment')}: {e.get('text')!r} readable {readable}s <"
            f" computed {e['computed_hold_s']}s"
        )
  return problems


def main(argv: Sequence[str] | None = None) -> None:
  """CLI entry point: records a v2 reel from a JSON recipe."""
  parser = argparse.ArgumentParser(description="Record an instructional reel.")
  cdp.add_common_cli_args(parser)
  args = parser.parse_args(list(argv) if argv is not None else None)
  with open(args.spec, "r", encoding="utf-8") as f:
    raw_spec = json.load(f)
  if not isinstance(raw_spec, dict):
    if args.validate_only:
      print(
          json.dumps(
              {"errors": ["spec must be a JSON object"], "warnings": []},
              indent=2,
          )
      )
      raise SystemExit(1)
    raise ValueError("Invalid reel spec: top-level JSON must be an object")
  spec = cdp.apply_cli_overrides(raw_spec, args)
  if args.validate_only:
    errors, warnings = validate_reel_spec(spec)
    print(json.dumps({"errors": errors, "warnings": warnings}, indent=2))
    raise SystemExit(1 if errors else 0)
  print(json.dumps(run_reel(spec), indent=2))


if __name__ == "__main__":
  main()
