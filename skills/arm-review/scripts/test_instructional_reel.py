#!/usr/bin/env python3
"""Unit and integration tests for `instructional_reel.py` (ADR 0020)."""

import base64
import contextlib
import functools
import http.server
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
  sys.path.insert(0, _SCRIPT_DIR)

import cdp_screencast_recorder  # pylint: disable=g-import-not-at-top
import instructional_reel as reel  # pylint: disable=g-import-not-at-top

FIXTURE_APP = """<!DOCTYPE html>
<html>
<head>
  <meta http-equiv="Content-Security-Policy" content="require-trusted-types-for 'script';">
  <title>Orders fixture (__VARIANT__)</title>
  <style>
    body { margin: 0; font: 16px system-ui, sans-serif; background: #f6f7f9; }
    header { height: 64px; background: #fff; display: flex; align-items: center;
             padding: 0 24px; border-bottom: 1px solid #ddd; }
    main { padding: 24px 32px; }
    .bar { display: flex; gap: 12px; align-items: center; }
    h1 { margin: 0 auto 0 0; font-size: 26px; }
    button { height: 40px; padding: 0 18px; border-radius: 20px; border: 1px solid #bbb;
             background: #fff; font: inherit; }
    #export { background: #1a73e8; color: #fff; border: 0; }
    #count { display: inline-block; margin: 14px 0; color: #555; }
    #toast { position: fixed; right: 24px; bottom: 24px; background: #202124; color: #fff;
             padding: 12px 18px; border-radius: 8px; display: none; }
    #name { height: 36px; width: 240px; }
  </style>
</head>
<body>
  <header>Storefront Admin</header>
  <main>
    <div class="bar"><h1>Orders</h1>
      <button id="filter">All statuses</button>
      <button id="export">Export CSV</button></div>
    <div id="count">Showing 1,284 orders</div>
    <div><input id="name" name="note" placeholder="Note"></div>
    <input id="secret" type="password" value="hunter2">
  </main>
  <div id="toast"></div>
  <script>
    const VARIANT = '__VARIANT__';
    let filtered = false;
    window.__exported = false;
    const render = () => {
      document.getElementById('filter').textContent =
          filtered ? 'Status: Pending' : 'All statuses';
      document.getElementById('count').textContent =
          filtered ? 'Showing 42 of 1,284 orders' : 'Showing 1,284 orders';
    };
    document.getElementById('filter').addEventListener('click', () => {
      filtered = !filtered; render();
    });
    document.getElementById('export').addEventListener('click', () => {
      const rows = filtered ? 42 : 1284;
      if (VARIANT === 'baseline') { filtered = false; render(); }
      const t = document.getElementById('toast');
      t.textContent = 'orders.csv downloaded \\u00b7 ' + rows + ' rows';
      t.style.display = 'block';
      setTimeout(() => { window.__exported = true; }, 900);
    });
    if (location.search.includes('filtered=1')) { filtered = true; }
    render();
  </script>
</body>
</html>
"""


def _serve(directory: str) -> tuple[http.server.ThreadingHTTPServer, int]:
  """Serves `directory` over HTTP on a free port in a daemon thread."""
  handler = functools.partial(
      http.server.SimpleHTTPRequestHandler, directory=directory
  )
  handler.log_message = lambda *a, **k: None  # type: ignore[assignment]
  server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
  threading.Thread(target=server.serve_forever, daemon=True).start()
  return server, server.server_address[1]


def _words(n: int) -> str:
  """Returns `n` placeholder words."""
  return " ".join(["word"] * n)


class PacingAndTokensTest(unittest.TestCase):
  """Pacing formulas, token contrast, and overlay script hygiene."""

  def test_coach_hold_matches_spec_examples(self):
    self.assertAlmostEqual(reel.coach_hold_seconds(_words(19)), 5.4)
    self.assertEqual(reel.coach_hold_seconds("Short."), 2.0)
    self.assertEqual(reel.beat_hold_seconds("Selecting Standard Preset..."), 1.3)
    self.assertAlmostEqual(reel.beat_hold_seconds(_words(8)), 2.5)

  def test_card_hold_ignores_kicker_and_has_floor(self):
    self.assertAlmostEqual(reel.card_hold_seconds(_words(23)), 1.0 + 23 / 4.5)
    self.assertEqual(reel.card_hold_seconds("Hi"), 2.7)

  def test_recap_and_override_only_raise(self):
    self.assertEqual(reel.recap_hold_seconds("Tiny."), 3.3)
    self.assertEqual(reel.resolve_hold(5.0, 2.0), 5.0)
    self.assertEqual(reel.resolve_hold(5.0, 7.5), 7.5)
    self.assertEqual(reel.resolve_hold(5.0, None), 5.0)

  def test_cursor_travel_is_clamped_linear(self):
    self.assertAlmostEqual(reel.cursor_travel_seconds(50), 0.4)
    self.assertAlmostEqual(reel.cursor_travel_seconds(700), 0.575)
    self.assertAlmostEqual(reel.cursor_travel_seconds(5000), 0.75)

  def test_every_token_pair_meets_its_contrast_minimum(self):
    """Every text pair in CONTRAST_PAIRS meets its minimum ratio."""
    expected = {
        "coach primary": 13.3,
        "coach secondary": 10.5,
        "coach eyebrow": 9.1,
        "beat hint text": 13.3,
        "coach BEFORE badge": 13.3,
        "coach AFTER badge": 9.5,
        "BEFORE badge": 13.1,
        "AFTER badge": 9.4,
        "card headline": 21.0,
        "card body": 13.0,
        "card number and kicker": 15.0,
        "chip text": 13.3,
        "fast-forward elapsed clock": 10.5,
        "outro check": 8.2,
        "recap BEFORE swatch": 13.1,
        "recap AFTER swatch": 9.4,
        "active step dot (non-text)": 13.3,
    }
    report = {e["label"]: e for e in reel.token_contrast_report()}
    self.assertEqual(set(report), set(expected))
    for label, ratio in expected.items():
      self.assertTrue(report[label]["passes"], label)
      self.assertAlmostEqual(report[label]["ratio"], ratio, delta=0.1)

  def test_overlay_and_card_js_have_no_html_string_sinks(self):
    for js in (reel.REEL_OVERLAY_JS, reel.REEL_CARD_JS):
      self.assertNotIn("innerHTML", js)
      self.assertNotIn("outerHTML", js)
      self.assertNotIn("insertAdjacentHTML", js)
      self.assertNotIn("__TOKENS__", js)
    self.assertNotIn("cdp-demo-overlay-root", reel.REEL_OVERLAY_JS)
    self.assertIn("armature-rec-coach", reel.REEL_OVERLAY_JS)
    self.assertIn("armature-rec-beat", reel.REEL_OVERLAY_JS)
    self.assertEqual(reel.DESIGN_TOKENS["color"]["chip.bg"], "#FDD663")
    self.assertEqual(reel.DESIGN_TOKENS["color"]["chip.text"], "#181200")


class ValidationTest(unittest.TestCase):
  """Recipe validation errors and warnings."""

  def _base(self):
    """Returns a minimal valid current-only recipe."""
    return {
        "reel": {
            "title": "Filtering orders",
            "summary": "One scenario.",
            "scenarios": [{
                "id": "filter",
                "title": "Filter",
                "goal": "Filter the list.",
                "watch_for": "the count.",
                "url": "http://localhost:1/",
                "steps": [{"action": "narrate", "text": "Hi."}],
            }],
            "outro": {"items": ["Filter works"]},
        }
    }

  def test_valid_current_only_spec(self):
    errors, warnings = reel.validate_reel_spec(self._base())
    self.assertEqual(errors, [])
    self.assertEqual(warnings, [])

  def test_compare_requires_both_variants_and_takeaway(self):
    spec = self._base()
    sc = spec["reel"]["scenarios"][0]
    sc["compare"] = {"before": {"url": "http://localhost:1/", "steps": []}}
    errors, _ = reel.validate_reel_spec(spec)
    self.assertIn(
        "reel.scenarios[0].compare.before.steps must be a non-empty list",
        errors,
    )
    self.assertIn("reel.scenarios[0].compare.after.url is required", errors)
    self.assertIn("reel.scenarios[0].compare.takeaway is required", errors)

  def test_length_limits_warn(self):
    spec = self._base()
    spec["reel"]["scenarios"][0]["steps"][0]["text"] = "x" * 95
    _, warnings = reel.validate_reel_spec(spec)
    self.assertTrue(any("coach.primary" in w for w in warnings))

  def test_eval_screenshot_and_narrate_shapes_are_validated(self):
    """Steps that would crash run_reel are rejected up front."""
    spec = self._base()
    spec["reel"]["scenarios"][0]["steps"] = [
        {"action": "eval"},
        {"action": "screenshot"},
        {"action": "click", "selector": "#a", "narrate": "See it?"},
        {"action": "type", "selector": "#b", "value": "x", "narrate": {}},
    ]
    errors, _ = reel.validate_reel_spec(spec)
    self.assertEqual(len(errors), 4, errors)

  def test_unknown_action_and_missing_selector_are_errors(self):
    spec = self._base()
    spec["reel"]["scenarios"][0]["steps"] = [
        {"action": "dance"},
        {"action": "click"},
        {"action": "beat"},
        {"action": "beat", "selector": "#a"},
        {"action": "click", "selector": "#a", "beat": ""},
    ]
    errors, _ = reel.validate_reel_spec(spec)
    self.assertEqual(len(errors), 6, errors)

  def test_copy_hygiene_warns_on_code_jargon_and_ai_filler(self):
    """Warns when user-facing screencast text leaks jargon or AI filler."""
    spec = self._base()
    sc = spec["reel"]["scenarios"][0]
    sc["title"] = "Run _internal_helper with __EXPORT_FLAG"
    sc["goal"] = "Call load_or_synthesize_raw_spec() and pass UNVERIFIED_CLEAN."
    sc["steps"] = [
        {
            "action": "beat",
            "selector": "#btn",
            "text": "Seamlessly hitting /v1/alerts/dryrun",
        },
        {
            "action": "narrate",
            "text": 'Reading "/api/v2/reconcile" status.',
        },
        {
            "action": "click",
            "selector": "#btn",
            "beat": "Selecting Standard Preset...",
        },
    ]
    errors, warnings = reel.validate_reel_spec(spec)
    self.assertEqual(errors, [])
    joined = "\n".join(warnings)
    self.assertIn("load_or_synthesize_raw_spec", joined)
    self.assertIn("_internal_helper", joined)
    self.assertIn("__EXPORT_FLAG", joined)
    self.assertIn("UNVERIFIED_CLEAN", joined)
    self.assertIn("/v1/alerts/dryrun", joined)
    self.assertIn("/api/v2/reconcile", joined)
    self.assertIn("AI-filler", joined)
    self.assertNotIn("Selecting Standard Preset", joined)

  def test_copy_hygiene_warns_on_backend_and_state_jargon(self):
    """Warns on lowercase backend/test jargon and passes plain UX copy."""
    spec = self._base()
    spec["reel"]["summary"] = "Build latches once on first open"
    sc = spec["reel"]["scenarios"][0]
    sc["title"] = "Project reads stay read-only"
    sc["goal"] = "Solid mesh part where status stays at none"
    sc["steps"] = [
        {"action": "narrate", "text": "Step 2 has an unmatched part."}
    ]
    errors, warnings = reel.validate_reel_spec(spec)
    self.assertEqual(errors, [])
    joined = "\n".join(warnings)
    for term in (
        "read-only",
        "latches",
        "mesh",
        "status stays at none",
        "unmatched",
    ):
      self.assertIn(term, joined)

    plain = self._base()
    plain["reel"]["scenarios"][0][
        "title"
    ] = "Open Build to refresh an outdated guide"
    plain["reel"]["scenarios"][0]["goal"] = (
        "Skips creating a guide for a one-piece 3D part"
    )
    p_errors, p_warnings = reel.validate_reel_spec(plain)
    self.assertEqual(p_errors, [])
    self.assertEqual(p_warnings, [])

  def test_beat_does_not_increment_coach_step_total(self):
    steps = [
        {"action": "beat", "selector": "#a", "text": "Selecting Standard Preset..."},
        {"action": "click", "selector": "#b", "beat": "Opening draft..."},
        {"action": "narrate", "text": "New parts start in a safe local draft."},
    ]
    self.assertEqual(reel.coach_step_total(steps), 1)

  def test_common_top_level_options_are_validated(self):
    """Validates top-level recording options in `validate_reel_spec`."""
    spec = self._base()
    spec.update({
        "name": "orders_walkthrough",
        "formats": ["mp4", "gif"],
        "gif_fps": 10,
        "webgl": False,
        "cleanup_scratch": True,
        "allow_prototype_harness": True,
        "chrome_bin": "/opt/custom/chrome",
    })
    errors, warnings = reel.validate_reel_spec(spec)
    self.assertEqual(errors, [])
    self.assertEqual(warnings, [])

    bad = self._base()
    bad.update({
        "name": "../bad",
        "formats": ["mp4", "avi"],
        "gif_fps": True,
        "webgl": "false",
        "cleanup_scratch": 1,
        "allow_prototype_harness": "yes",
        "chrome_bin": "   ",
    })
    bad_errors, _ = reel.validate_reel_spec(bad)
    joined = "\n".join(bad_errors)
    self.assertIn("name:", joined)
    self.assertIn("Unsupported output format", joined)
    self.assertIn("gif_fps must be a positive integer", joined)
    self.assertIn("webgl must be a boolean", joined)
    self.assertIn("cleanup_scratch must be a boolean", joined)
    self.assertIn("allow_prototype_harness must be a boolean", joined)
    self.assertIn("chrome_bin must be a non-empty string", joined)

    non_dict_errors, _ = reel.validate_reel_spec(["not-a-dict"])
    self.assertEqual(non_dict_errors, ["spec must be a JSON object"])

  def test_drag_and_record_realtime_validation_hermetic(self):
    """Validates drag and record_realtime schemas without needing Chrome."""
    spec = self._base()
    spec["reel"]["scenarios"][0]["steps"] = [
        {
            "action": "drag",
            "selector": "#handle",
            "dx": 80,
            "dy": -40,
            "duration_s": 0.6,
            "beat": "Dragging the handle",
            "narrate": {"text": "The shape updates live."},
        },
        {
            "action": "record_realtime",
            "duration_s": 1.2,
            "label": "Live playback",
            "selector": "#stage",
        },
    ]
    errors, warnings = reel.validate_reel_spec(spec)
    self.assertEqual(errors, [])
    self.assertEqual(warnings, [])

  def test_synthetic_urls_blocked_unless_allow_prototype_harness(self):
    """Rejects file://, data:, and about: URLs during validation by default."""
    current_spec = self._base()
    current_spec["reel"]["scenarios"][0]["url"] = "file:///tmp/mock.html"
    current_spec["reel"]["scenarios"][0]["steps"] = [
        {"action": "navigate", "url": "about:blank"},
        {"action": "narrate", "text": "Inspect page."},
    ]
    errs, _ = reel.validate_reel_spec(current_spec)
    self.assertTrue(
        any("reel.scenarios[0].url" in e and "file://" in e for e in errs),
        errs,
    )
    self.assertTrue(
        any(
            "reel.scenarios[0].steps[0].url" in e and "about:blank" in e
            for e in errs
        ),
        errs,
    )

    # Non-boolean truthy value must not bypass the synthetic URL check.
    bad_flag = self._base()
    bad_flag["allow_prototype_harness"] = "true"
    bad_flag["reel"]["scenarios"][0]["url"] = "file:///tmp/mock.html"
    bad_flag_errs, _ = reel.validate_reel_spec(bad_flag)
    self.assertTrue(any("must be a boolean" in e for e in bad_flag_errs))
    self.assertTrue(any("rejected synthetic URL" in e for e in bad_flag_errs))

    # Compare variants check both before and after URLs plus nested navigate.
    cmp_spec = self._base()
    del cmp_spec["reel"]["scenarios"][0]["url"]
    cmp_spec["reel"]["scenarios"][0]["compare"] = {
        "before": {
            "url": "FILE:///tmp/before.html",
            "steps": [{"action": "navigate", "url": "javascript:void(0)"}],
        },
        "after": {
            "url": "data:text/html,<h1>after</h1>",
            "steps": [{"action": "narrate", "text": "Done."}],
        },
        "takeaway": "Shows difference.",
    }
    cmp_errs, _ = reel.validate_reel_spec(cmp_spec)
    self.assertEqual(len(cmp_errs), 3, cmp_errs)

    # Opting in via allow_prototype_harness=True allows both forms cleanly.
    current_spec["allow_prototype_harness"] = True
    self.assertEqual(reel.validate_reel_spec(current_spec)[0], [])
    cmp_spec["allow_prototype_harness"] = True
    self.assertEqual(reel.validate_reel_spec(cmp_spec)[0], [])

    # Both CLI entry points reject file:// v2 reels under --validate_only.
    with tempfile.TemporaryDirectory() as tmp_dir:
      path = os.path.join(tmp_dir, "file_reel.json")
      blocked_spec = self._base()
      blocked_spec["reel"]["scenarios"][0]["url"] = "file:///tmp/mock.html"
      with open(path, "w", encoding="utf-8") as f:
        json.dump(blocked_spec, f)
      for entry_fn in (reel.main, cdp_screencast_recorder.main):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
          with self.assertRaises(SystemExit) as ctx:
            entry_fn(["--spec", path, "--validate_only"])
        self.assertEqual(ctx.exception.code, 1)
        payload = json.loads(buf.getvalue())
        self.assertTrue(
            any("rejected synthetic URL" in e for e in payload["errors"]),
            payload,
        )

  def test_beat_and_narrate_hold_seconds_validation(self):
    """Rejects non-numeric, boolean, negative, or non-finite hold_seconds."""
    ok_spec = self._base()
    ok_spec["reel"]["scenarios"][0]["steps"] = [
        {
            "action": "beat",
            "selector": "#a",
            "text": "Opening...",
            "hold_seconds": 1.5,
            "hover_delay_s": 0.25,
        },
        {
            "action": "click",
            "selector": "#b",
            "beat": {"text": "Clicking...", "hold_seconds": 0},
            "narrate": {"text": "Updated count.", "hold_seconds": 3.0},
        },
        {"action": "narrate", "text": "Done.", "hold_seconds": None},
    ]
    self.assertEqual(reel.validate_reel_spec(ok_spec)[0], [])

    bad_spec = self._base()
    bad_spec["reel"]["scenarios"][0]["steps"] = [
        {
            "action": "beat",
            "selector": "#a",
            "text": "Opening...",
            "hold_seconds": "two",
            "hover_delay_s": -0.5,
        },
        {
            "action": "click",
            "selector": "#b",
            "beat": {"text": "Clicking...", "hold_seconds": True},
            "narrate": {"text": "Done.", "hold_seconds": float("nan")},
        },
        {"action": "narrate", "text": "Step.", "hold_seconds": False},
    ]
    errs, _ = reel.validate_reel_spec(bad_spec)
    self.assertEqual(len(errs), 5, errs)
    for e in errs:
      self.assertIn("must be a non-negative finite number", e)


class RunReelHermeticTest(unittest.TestCase):
  """Mocked unit tests covering run_reel orchestration, CLI, and cleanup."""

  def _spec(self, out_dir: str, **overrides: object) -> dict[str, object]:
    """Returns a minimal v2 reel spec writing outputs into `out_dir`."""
    base: dict[str, object] = {
        "name": "orders_reel",
        "out_dir": out_dir,
        "reel": {
            "title": "Filtering orders",
            "summary": "Check the filter toggle.",
            "scenarios": [{
                "id": "filter",
                "title": "Filter list",
                "goal": "Narrow the list to pending orders.",
                "watch_for": "row count.",
                "url": "http://127.0.0.1:1/",
                "steps": [{"action": "narrate", "text": "Here is the list."}],
            }],
            "outro": {"items": ["Filter works"]},
        },
    }
    base.update(overrides)
    return base

  def _make_fake_recorder_cls(
      self,
      out_dir: str,
      init_calls: list[dict[str, object]],
      *,
      inject_violation: bool = False,
  ):
    """Builds a lightweight `ReelRecorder` double for hermetic tests."""

    class _FakeReelRecorder:
      """In-memory test double recording frame logs and segment directories."""

      def __init__(self, **kwargs):
        init_calls.append(dict(kwargs))
        self.name = kwargs["name"]
        self.fps = kwargs["fps"]
        base_scratch = kwargs.get("scratch_dir") or os.path.join(
            out_dir, "scratch", "frames"
        )
        self._initial_frame_dir = os.path.join(base_scratch, self.name)
        os.makedirs(self._initial_frame_dir, exist_ok=True)
        self.segment_root = os.path.join(base_scratch, f"{self.name}_segments")
        os.makedirs(self.segment_root, exist_ok=True)
        self._segment_frame_dirs: list[str] = []
        self.segments: list[str] = []
        self.frame_log: list[dict[str, object]] = []
        self.scenario_id: str | None = None
        self._count = 0
        self._label = ""
        self.closed = False

      def begin_segment(self, label: str) -> None:
        self._count += 1
        self._label = label
        frame_dir = os.path.join(
            self.segment_root, f"{self._count:02d}_{label}_frames"
        )
        os.makedirs(frame_dir, exist_ok=True)
        with open(os.path.join(frame_dir, "frame_0000.png"), "wb") as f:
          f.write(b"png")
        self._segment_frame_dirs.append(frame_dir)

      def render_card(self, card, computed, fade_in, fade_out, kind) -> None:
        del card, fade_in, fade_out
        readable = (
            0.5 if (inject_violation and self._label == "intro") else computed
        )
        self.frame_log.append({
            "segment": self._label,
            "kind": kind,
            "text": "Card text",
            "computed_hold_s": computed,
            "held_s": readable,
            "readable_s": readable,
            "scenario_id": self.scenario_id,
        })

      def end_segment(self, fade_in: float, fade_out: float) -> str:
        del fade_in, fade_out
        seg = os.path.join(
            self.segment_root, f"{self._count:02d}_{self._label}.mp4"
        )
        with open(seg, "wb") as f:
          f.write(b"mp4")
        self.segments.append(seg)
        return seg

      def open_fresh_tab(self) -> None:
        pass

      def navigate(self, url: str) -> None:
        del url

      def hold_frames(self, seconds: float) -> int:
        del seconds
        return 1

      def narrate(self, *args, **kwargs) -> float:
        del args, kwargs
        return 2.0

      def clean_png(self) -> bytes:
        return b"png"

      def cleanup_scratch_frames(self) -> list[str]:
        removed = []
        for frame_dir in list(self._segment_frame_dirs) + [
            self._initial_frame_dir
        ]:
          if os.path.isdir(frame_dir):
            shutil.rmtree(frame_dir)
            removed.append(frame_dir)
        return removed

      def close(self) -> None:
        self.closed = True

    return _FakeReelRecorder

  def test_run_reel_forwards_options_uses_gif_fps_10_and_skips_webm(self):
    """Forwards recorder options, defaults gif_fps=10, and skips webm."""
    with tempfile.TemporaryDirectory() as tmp_dir:
      init_calls: list[dict[str, object]] = []
      stitch_calls: list[dict[str, object]] = []
      fake_cls = self._make_fake_recorder_cls(tmp_dir, init_calls)

      def _fake_stitch(
          clip_paths,
          out_mp4,
          out_webm=None,
          out_gif=None,
          gif_width=1080,
          fps=10,
      ):
        stitch_calls.append({
            "clip_paths": list(clip_paths),
            "out_mp4": out_mp4,
            "out_webm": out_webm,
            "out_gif": out_gif,
            "gif_width": gif_width,
            "fps": fps,
        })
        res = {"mp4": out_mp4}
        if out_webm:
          res["webm"] = out_webm
        if out_gif:
          res["gif"] = out_gif
        return res

      spec = self._spec(
          tmp_dir,
          chrome_bin="/opt/custom/chrome",
          allow_prototype_harness=True,
          webgl=False,
          formats=["mp4", "gif"],
          cleanup_scratch=True,
      )
      with (
          mock.patch.object(reel, "ReelRecorder", fake_cls),
          mock.patch.object(
              cdp_screencast_recorder,
              "stitch_scenario_clips",
              side_effect=_fake_stitch,
          ),
      ):
        res = reel.run_reel(spec)

      self.assertEqual(init_calls[0]["chrome_bin"], "/opt/custom/chrome")
      self.assertTrue(init_calls[0]["allow_prototype_harness"])
      self.assertFalse(init_calls[0]["webgl"])
      self.assertEqual(stitch_calls[0]["fps"], 10)
      self.assertIsNone(stitch_calls[0]["out_webm"])
      self.assertIsNotNone(stitch_calls[0]["out_gif"])
      self.assertIsNone(res["webm"])
      self.assertEqual(res["formats"], ["mp4", "gif"])
      self.assertEqual(res["readability_violations"], [])
      self.assertEqual(res["warnings"], [])
      self.assertTrue(res["scratch_cleaned"])
      with open(res["frame_log"], encoding="utf-8") as f:
        entries = json.load(f)["entries"]
      by_seg = {entry["segment"]: entry for entry in entries}
      self.assertIsNone(by_seg["intro"]["scenario_id"])
      self.assertEqual(by_seg["s1_card"]["scenario_id"], "filter")
      self.assertIsNone(by_seg["outro"]["scenario_id"])
      # Segment PNG frame directories are removed, but segment .mp4s remain.
      seg_root = os.path.join(
          tmp_dir, "scratch", "frames", "orders_reel_segments"
      )
      self.assertTrue(all(os.path.exists(s) for s in res["segments"]))
      leftover_dirs = [
          entry for entry in os.listdir(seg_root) if entry.endswith("_frames")
      ]
      self.assertEqual(leftover_dirs, [])

      # Default gif_fps can still be overridden explicitly.
      explicit_spec = self._spec(tmp_dir, name="custom_fps", gif_fps=12)
      with (
          mock.patch.object(reel, "ReelRecorder", fake_cls),
          mock.patch.object(
              cdp_screencast_recorder,
              "stitch_scenario_clips",
              side_effect=_fake_stitch,
          ),
      ):
        res2 = reel.run_reel(explicit_spec)
      self.assertEqual(stitch_calls[1]["fps"], 12)
      self.assertIsNone(init_calls[1]["chrome_bin"])
      self.assertIsNotNone(stitch_calls[1]["out_webm"])
      self.assertEqual(res2["formats"], ["mp4", "webm", "gif"])
      self.assertFalse(res2["scratch_cleaned"])
      seg_root2 = os.path.join(
          tmp_dir, "scratch", "frames", "custom_fps_segments"
      )
      kept_dirs = [
          entry for entry in os.listdir(seg_root2) if entry.endswith("_frames")
      ]
      self.assertTrue(kept_dirs)

  def test_run_reel_surfaces_readability_violations_in_result_and_warnings(
      self,
  ):
    """Includes readability violations in both returned JSON and warnings."""
    with tempfile.TemporaryDirectory() as tmp_dir:
      init_calls: list[dict[str, object]] = []
      fake_cls = self._make_fake_recorder_cls(
          tmp_dir, init_calls, inject_violation=True
      )
      with (
          mock.patch.object(reel, "ReelRecorder", fake_cls),
          mock.patch.object(
              cdp_screencast_recorder,
              "stitch_scenario_clips",
              return_value={
                  "mp4": os.path.join(tmp_dir, "orders_reel.mp4"),
                  "webm": os.path.join(tmp_dir, "orders_reel.webm"),
                  "gif": os.path.join(tmp_dir, "orders_reel.gif"),
              },
          ),
      ):
        res = reel.run_reel(self._spec(tmp_dir))

      self.assertEqual(len(res["readability_violations"]), 1)
      self.assertIn("intro", res["readability_violations"][0])
      self.assertTrue(
          any(
              w.startswith("readability: ") and "intro" in w
              for w in res["warnings"]
          ),
          res["warnings"],
      )
      with open(res["frame_log"], encoding="utf-8") as f:
        frame_log_payload = json.load(f)
      self.assertEqual(
          frame_log_payload["readability_violations"],
          res["readability_violations"],
      )
      self.assertEqual(frame_log_payload["warnings"], res["warnings"])

  def test_run_reel_preserves_scratch_pngs_on_encode_failure(self):
    """Keeps intermediate frame PNG directories when stitching fails."""
    with tempfile.TemporaryDirectory() as tmp_dir:
      init_calls: list[dict[str, object]] = []
      fake_cls = self._make_fake_recorder_cls(tmp_dir, init_calls)
      spec = self._spec(tmp_dir, cleanup_scratch=True)
      with (
          mock.patch.object(reel, "ReelRecorder", fake_cls),
          mock.patch.object(
              cdp_screencast_recorder,
              "stitch_scenario_clips",
              side_effect=RuntimeError("ffmpeg concat failed: broken pipe"),
          ),
      ):
        with self.assertRaisesRegex(RuntimeError, "broken pipe"):
          reel.run_reel(spec)
      seg_root = os.path.join(
          tmp_dir, "scratch", "frames", "orders_reel_segments"
      )
      kept_dirs = [
          entry for entry in os.listdir(seg_root) if entry.endswith("_frames")
      ]
      self.assertTrue(kept_dirs)

  def test_end_segment_surfaces_ffmpeg_stderr(self):
    """Raises RuntimeError with the captured ffmpeg stderr tail on failure."""
    with tempfile.TemporaryDirectory() as tmp_dir:
      with (
          mock.patch.object(
              cdp_screencast_recorder,
              "resolve_chrome_binary",
              return_value="/usr/bin/google-chrome",
          ),
          mock.patch.object(
              cdp_screencast_recorder, "find_free_port", return_value=9443
          ),
          mock.patch.object(cdp_screencast_recorder.subprocess, "Popen"),
          mock.patch.object(reel.ReelRecorder, "_connect", return_value=None),
      ):
        rec = reel.ReelRecorder(name="seg_err", out_dir=tmp_dir)
      try:
        rec.begin_segment("intro")
        rec.frame_idx = 10
        fail_proc = subprocess.CompletedProcess(
            args=["ffmpeg"],
            returncode=1,
            stdout=None,
            stderr="libx264 error: height not divisible by 2\n",
        )
        with mock.patch.object(
            cdp_screencast_recorder.subprocess, "run", return_value=fail_proc
        ):
          with self.assertRaises(RuntimeError) as ctx:
            rec.end_segment(0.35, 0.4)
        self.assertIn("segment 'intro' encode", str(ctx.exception))
        self.assertIn("height not divisible by 2", str(ctx.exception))
      finally:
        rec.proc = None

  def test_real_cleanup_scratch_frames_preserves_segment_mp4s(self):
    """ReelRecorder.cleanup_scratch_frames deletes frame dirs, keeping .mp4s."""
    with tempfile.TemporaryDirectory() as tmp_dir:
      with (
          mock.patch.object(
              cdp_screencast_recorder,
              "resolve_chrome_binary",
              return_value="/usr/bin/google-chrome",
          ),
          mock.patch.object(
              cdp_screencast_recorder, "find_free_port", return_value=9444
          ),
          mock.patch.object(cdp_screencast_recorder.subprocess, "Popen"),
          mock.patch.object(reel.ReelRecorder, "_connect", return_value=None),
      ):
        rec = reel.ReelRecorder(name="clean_me", out_dir=tmp_dir)
      try:
        rec.begin_segment("intro")
        png_path = os.path.join(rec.frame_dir, "frame_0000.png")
        with open(png_path, "wb") as f:
          f.write(b"png")
        seg_mp4 = os.path.join(rec.segment_root, "01_intro.mp4")
        with open(seg_mp4, "wb") as f:
          f.write(b"mp4")
        rec.segments.append(seg_mp4)
        initial_dir = os.path.join(tmp_dir, "scratch", "frames", "clean_me")
        seg_frame_dir = rec.frame_dir
        self.assertTrue(os.path.isdir(initial_dir))
        self.assertTrue(os.path.isdir(seg_frame_dir))

        removed = rec.cleanup_scratch_frames()
        self.assertIn(seg_frame_dir, removed)
        self.assertIn(initial_dir, removed)
        self.assertFalse(os.path.exists(seg_frame_dir))
        self.assertFalse(os.path.exists(initial_dir))
        self.assertTrue(os.path.exists(seg_mp4))
      finally:
        rec.proc = None

  def test_cli_validate_only_and_flag_overrides(self):
    """Verifies `--validate_only` and CLI flag overrides in `main()`."""
    with tempfile.TemporaryDirectory() as tmp_dir:
      spec_path = os.path.join(tmp_dir, "reel.json")
      with open(spec_path, "w", encoding="utf-8") as f:
        json.dump(self._spec(tmp_dir), f)

      buf = io.StringIO()
      with contextlib.redirect_stdout(buf):
        with self.assertRaises(SystemExit) as ctx:
          reel.main([
              "--spec",
              spec_path,
              "--validate_only",
              "--formats",
              "mp4,gif",
              "--gif_fps",
              "10",
              "--cleanup_scratch",
              "--no-webgl",
          ])
      self.assertEqual(ctx.exception.code, 0)
      self.assertEqual(json.loads(buf.getvalue())["errors"], [])

      buf_err = io.StringIO()
      with contextlib.redirect_stdout(buf_err):
        with self.assertRaises(SystemExit) as err_ctx:
          reel.main(
              ["--spec", spec_path, "--validate_only", "--formats", "mkv"]
          )
      self.assertEqual(err_ctx.exception.code, 1)
      self.assertTrue(
          any(
              "Unsupported output format" in e
              for e in json.loads(buf_err.getvalue())["errors"]
          )
      )

      captured_spec: dict[str, object] = {}

      def _fake_run_reel(spec):
        captured_spec.update(spec)
        return {"name": "orders_reel"}

      buf_run = io.StringIO()
      with (
          mock.patch.object(reel, "run_reel", side_effect=_fake_run_reel),
          contextlib.redirect_stdout(buf_run),
      ):
        reel.main([
            "--spec",
            spec_path,
            "--formats",
            "mp4,gif",
            "--gif_fps",
            "8",
            "--cleanup_scratch",
            "--no-webgl",
        ])
      self.assertEqual(captured_spec["formats"], ["mp4", "gif"])
      self.assertEqual(captured_spec["gif_fps"], 8)
      self.assertIs(captured_spec["cleanup_scratch"], True)
      self.assertIs(captured_spec["webgl"], False)


@unittest.skipUnless(
    cdp_screencast_recorder.resolve_chrome_binary() and shutil.which("ffmpeg"),
    "requires Chrome and ffmpeg",
)
class ReelIntegrationTest(unittest.TestCase):
  """End-to-end reel against baseline and current fixture servers."""

  def setUp(self):
    super().setUp()
    self.tmp = tempfile.mkdtemp(prefix="reel_test_")
    self.servers = []
    ports = {}
    for variant in ("baseline", "current"):
      d = os.path.join(self.tmp, variant)
      os.makedirs(d)
      with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as f:
        f.write(FIXTURE_APP.replace("__VARIANT__", variant))
      server, port = _serve(d)
      self.servers.append(server)
      ports[variant] = port
    self.base = f"http://127.0.0.1:{ports['baseline']}/index.html"
    self.cur = f"http://127.0.0.1:{ports['current']}/index.html"

  def tearDown(self):
    for s in self.servers:
      s.shutdown()
      s.server_close()
    if not os.environ.get("KEEP_REEL_OUTPUT"):
      shutil.rmtree(self.tmp, ignore_errors=True)
    super().tearDown()

  def _spec(self):
    """Returns a two-scenario recipe (current-only + compare)."""
    export_steps = lambda url: [
        {
            "action": "narrate",
            "selector": "#count",
            "text": "Here's the list, filtered to 42 pending orders.",
        },
        {
            "action": "click",
            "selector": "#export",
            "narrate": {
                "selector": "#count",
                "text": "See what happens to the filter?",
                "secondary": "Check the toast for the row count.",
            },
        },
        {
            "action": "wait_for_js",
            "predicate_js": "window.__exported === true",
            "timeout_s": 10,
            "capture_interval_s": 0.3,
        },
    ]
    return {
        "name": "fixture_reel",
        "out_dir": (
            os.environ.get("KEEP_REEL_OUTPUT") or os.path.join(self.tmp, "out")
        ),
        "width": 1280,
        "height": 720,
        "reel": {
            "title": "Filtering and exporting orders",
            "summary": "Filter the list, then export it with the filter kept.",
            "scenarios": [
                {
                    "id": "filter",
                    "title": "Filter orders by status",
                    "goal": "Narrow the list to pending orders.",
                    "watch_for": "the row count under the title.",
                    "url": self.cur,
                    "steps": [
                        {
                            "action": "narrate",
                            "selector": "#count",
                            "text": "Here's the Orders list with all orders.",
                        },
                        {
                            "action": "beat",
                            "selector": "#filter",
                            "text": "Narrowing to pending orders...",
                        },
                        {
                            "action": "click",
                            "selector": "#filter",
                            "beat": "Filtering list...",
                            "narrate": {
                                "selector": "#count",
                                "text": "See how it now shows 42 orders?",
                            },
                        },
                        {
                            "action": "type",
                            "selector": "#name",
                            "value": "rush",
                            "narrate": {
                                "text": "All updates stay local to this draft.",
                            },
                        },
                    ],
                },
                {
                    "id": "export",
                    "title": "Export respects the active filter",
                    "goal": "Export the filtered list, old then new.",
                    "watch_for": "the row count in the toast.",
                    "compare": {
                        "before": {
                            "url": self.base + "?filtered=1",
                            "steps": export_steps(self.base),
                        },
                        "after": {
                            "url": self.cur + "?filtered=1",
                            "steps": export_steps(self.cur),
                        },
                        "before_label": "Filter cleared",
                        "after_label": "Filter kept",
                        "takeaway": "Export no longer resets the filter.",
                    },
                },
            ],
            "outro": {
                "items": ["Filter narrows the list", "Export keeps the filter"]
            },
        },
    }

  def test_reel_structure_pacing_and_modes(self):
    """Segments, readability, scenario modes, and 30 fps output."""
    res = cdp_screencast_recorder.run_spec_file(self._write(self._spec()))
    for key in ("mp4", "webm", "gif"):
      self.assertGreater(os.path.getsize(res[key]), 0, key)
    labels = [os.path.basename(p).split(".")[0] for p in res["segments"]]
    self.assertEqual(
        [l.split("_", 1)[1] for l in labels],
        [
            "intro",
            "s1_card",
            "s1_current",
            "s2_card",
            "s2_before",
            "s2_switch",
            "s2_after",
            "s2_recap",
            "outro",
        ],
    )
    with open(res["frame_log"], encoding="utf-8") as f:
      log_payload = json.load(f)
      log = log_payload["entries"]
    self.assertEqual(reel.readability_violations(log), [])
    self.assertEqual(res["readability_violations"], [])
    self.assertEqual(log_payload["readability_violations"], [])
    self.assertEqual(res["formats"], ["mp4", "webm", "gif"])
    self.assertFalse(res["scratch_cleaned"])
    intro_entries = [e for e in log if e.get("segment") == "intro"]
    outro_entries = [e for e in log if e.get("segment") == "outro"]
    self.assertEqual(len(intro_entries), 1)
    self.assertEqual(len(outro_entries), 1)
    self.assertIsNone(intro_entries[0].get("scenario_id"))
    self.assertIsNone(outro_entries[0].get("scenario_id"))
    current = [e for e in log if e.get("segment") == "s1_current"]
    self.assertTrue(current)
    for e in current:
      self.assertIsNone(e.get("badge"))
      self.assertNotIn("chip", e)
    before = [e for e in log if e.get("segment") == "s2_before"]
    after = [e for e in log if e.get("segment") == "s2_after"]
    self.assertTrue(all(e["badge"] == "before" for e in before))
    self.assertTrue(all(e["badge"] == "after" for e in after))
    self.assertTrue(any(e["kind"] == "interstitial" for e in log))
    self.assertTrue(any(e["kind"] == "recap" for e in log))
    beat_entries = [e for e in log if e.get("kind") == "beat"]
    self.assertGreaterEqual(len(beat_entries), 2)
    self.assertEqual({e.get("tailed") for e in beat_entries}, {True})
    stage_entries = [
        e
        for e in current
        if e.get("kind") == "coach" and e.get("placement") == "center"
    ]
    self.assertTrue(stage_entries)
    self.assertEqual({e.get("tailed") for e in stage_entries}, {False})
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=r_frame_rate",
            "-of",
            "csv=p=0",
            res["segments"][0],
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    self.assertEqual(probe.stdout.strip(), "30/1")

  def test_coach_never_overlaps_ring_near_any_edge(self):
    """Coach placement stays clear of the ring box at all four frame edges."""
    page = os.path.join(self.tmp, "current", "edges.html")
    spots = {
        "tl": "left:8px;top:8px",
        "tr": "right:8px;top:8px",
        "bl": "left:8px;bottom:8px",
        "br": "right:8px;bottom:8px",
        "wide": "left:200px;right:200px;top:300px;height:80px",
        "tall": "left:560px;width:160px;top:40px;bottom:40px",
    }
    with open(page, "w", encoding="utf-8") as f:
      f.write(
          "<!DOCTYPE html><html><body style='margin:0'>"
          + "".join(
              f"<button id='{k}' style='position:fixed;{v};"
              "min-width:120px;min-height:40px'>x</button>"
              for k, v in spots.items()
          )
          + "</body></html>"
      )
    rec = reel.ReelRecorder(
        name="edges",
        out_dir=os.path.join(self.tmp, "e"),
        width=1280,
        height=720,
    )
    try:
      rec.open_fresh_tab()
      rec.navigate(self.cur.replace("index.html", "edges.html"))
      ring = (
          reel.DESIGN_TOKENS["layout"]["spot.pad"]
          + reel.DESIGN_TOKENS["layout"]["spot.stroke"]
      ) * rec.scale
      for sel in spots:
        placed = rec.show_coach(
            "#" + sel,
            "Here is a fairly long line of narration text.",
            "And a secondary line.",
            1,
            1,
            None,
        )
        r = rec.eval_js(f"window.__armRec.rect('#{sel}')")
        box = (
            r["left"] - ring,
            r["top"] - ring,
            r["right"] + ring,
            r["bottom"] + ring,
        )
        c = (
            placed["left"],
            placed["top"],
            placed["left"] + placed["width"],
            placed["top"] + placed["height"],
        )
        overlap = not (
            c[2] <= box[0] or c[0] >= box[2] or c[3] <= box[1] or c[1] >= box[3]
        )
        self.assertFalse(
            overlap, f"{sel}: coach {c} overlaps ring {box} ({placed['side']})"
        )
        self.assertGreaterEqual(c[0], 0, sel)
        self.assertGreaterEqual(c[1], 0, sel)
        self.assertLessEqual(c[2], 1280, sel)
        self.assertLessEqual(c[3], 720, sel)
        self.assertTrue(placed["tailed"], sel)
        beat_placed = rec.show_beat("#" + sel, "Selecting Standard Preset...")
        self.assertTrue(beat_placed["tailed"], sel)
        if beat_placed["side"] in ("left", "right"):
          tail_geom = rec.eval_js(
              "(() => { const b = document.getElementById('armature-rec-beat');"
              " const t = b.firstElementChild;"
              " return {top: parseFloat(t.style.top), bh: b.offsetHeight,"
              " ts: t.offsetHeight}; })()"
          )
          expected_top = (tail_geom["bh"] - tail_geom["ts"]) / 2
          self.assertAlmostEqual(
              tail_geom["top"], expected_top, delta=1.5, msg=sel
          )
      unanchored = rec.show_coach(None, "All checks passed.", None, 1, 1, None)
      self.assertEqual(unanchored["side"], "center")
      self.assertFalse(unanchored["tailed"])
      rec.eval_js("window.__armRec.ff('Fast-forward ×9', '12s')")
      chip_styles = rec.eval_js(
          "(() => { const c = document.getElementById('armature-rec-chip');"
          " const f = document.getElementById('armature-rec-ff-chip');"
          " const fs = getComputedStyle(f);"
          " return {scenarioChipExists: c !== null,"
          " fBg: fs.backgroundColor, fColor: fs.color,"
          " fClockColor: getComputedStyle(f.lastElementChild).color}; })()"
      )
      self.assertFalse(chip_styles["scenarioChipExists"])
      self.assertEqual(chip_styles["fBg"], "rgb(253, 214, 99)")
      self.assertEqual(chip_styles["fColor"], "rgb(24, 18, 0)")
      self.assertEqual(chip_styles["fClockColor"], "rgb(51, 39, 0)")
    finally:
      rec.close()

  def test_fast_forward_accepts_dom_node_predicates(self):
    """A predicate returning a DOM node counts as true."""
    rec = reel.ReelRecorder(
        name="ff", out_dir=os.path.join(self.tmp, "f"), width=1280, height=720
    )
    try:
      rec.begin_segment("ff")
      rec.open_fresh_tab()
      rec.navigate(self.cur)
      elapsed = rec.fast_forward_wait(
          "document.querySelector('#count');",
          timeout_s=5,
          capture_interval_s=0.2,
      )
      self.assertLess(elapsed, 5)
    finally:
      rec.close()

  def test_drag_and_record_realtime_validation(self):
    """Validates drag and record_realtime schemas and copy hygiene."""
    spec = {
        "reel": {
            "title": "Live interactions",
            "summary": "Verify drag and realtime playback.",
            "scenarios": [{
                "id": "live",
                "title": "Drag and play",
                "goal": "Drag a handle and record live playback.",
                "watch_for": "smooth motion.",
                "url": "http://localhost:1/",
                "steps": [
                    {
                        "action": "drag",
                        "selector": "#handle",
                        "dx": 80,
                        "dy": -40,
                        "duration_s": 0.6,
                        "beat": "Dragging the curve handle",
                        "narrate": {"text": "The curve reshapes live."},
                    },
                    {
                        "action": "record_realtime",
                        "duration_s": 1.2,
                        "label": "Live playback",
                        "selector": "#stage",
                    },
                ],
            }],
            "outro": {"items": ["Drag and playback work"]},
        }
    }
    errors, warnings = reel.validate_reel_spec(spec)
    self.assertEqual(errors, [])
    self.assertEqual(warnings, [])
    self.assertEqual(
        reel.coach_step_total(spec["reel"]["scenarios"][0]["steps"]), 1
    )

    bad = {
        "reel": {
            "title": "Bad",
            "summary": "Bad shapes.",
            "scenarios": [{
                "id": "bad",
                "title": "Bad",
                "goal": "Goal.",
                "watch_for": "Watch.",
                "url": "http://localhost:1/",
                "steps": [
                    {"action": "drag", "selector": "#h"},
                    {"action": "drag", "selector": "#h", "dx": "nope"},
                    {
                        "action": "drag",
                        "selector": "#h",
                        "to_selector": "   ",
                        "dx": 50,
                    },
                    {"action": "drag", "selector": "#h", "dx": float("nan")},
                    {"action": "record_realtime", "duration_s": 0.05},
                    {
                        "action": "record_realtime",
                        "duration_s": 1.0,
                        "label": "",
                    },
                ],
            }],
            "outro": {"items": ["Done"]},
        }
    }
    bad_errors, _ = reel.validate_reel_spec(bad)
    self.assertGreaterEqual(len(bad_errors), 6, bad_errors)

    # duration_s: None is allowed on drag and falls back to default in _run_variant.
    null_dur = {
        "reel": {
            "title": "Null dur",
            "summary": "Verify default drag duration.",
            "scenarios": [{
                "id": "nd",
                "title": "Drag default",
                "goal": "Drag with default duration.",
                "watch_for": "smooth motion.",
                "url": "http://localhost:1/",
                "steps": [{
                    "action": "drag",
                    "selector": "#h",
                    "dx": 20,
                    "duration_s": None,
                }],
            }],
            "outro": {"items": ["Done"]},
        }
    }
    nd_errors, _ = reel.validate_reel_spec(null_dur)
    self.assertEqual(nd_errors, [])
    self.assertFalse(reel._is_number(float("nan")))
    self.assertFalse(reel._is_number(float("inf")))

  def test_drag_and_record_realtime_execution(self):
    """Drag dispatches pointer events and record_realtime captures live frames."""
    rec = reel.ReelRecorder(
        name="live_exec",
        out_dir=os.path.join(self.tmp, "live_exec"),
        width=1280,
        height=720,
    )
    try:
      rec.begin_segment("live")
      rec.open_fresh_tab()
      rec.navigate(self.cur)
      rec.eval_js(
          "(() => { window.__dragLog = []; const el ="
          " document.getElementById('filter');"
          " el.addEventListener('pointerdown', (e) =>"
          " window.__dragLog.push('down:' + Math.round(e.clientX)));"
          " window.addEventListener('pointermove', (e) => { if (e.buttons ==="
          " 1) window.__dragLog.push('move:' + Math.round(e.clientX)); });"
          " window.addEventListener('pointerup', (e) =>"
          " window.__dragLog.push('up:' + Math.round(e.clientX))); })()"
      )
      rec.drag(
          "#filter",
          None,
          1,
          1,
          to_selector="#count",
          from_offset=(2, 0),
          to_offset=(-2, 0),
          duration_s=0.4,
          observe=False,
      )
      log = rec.eval_js("window.__dragLog")
      self.assertTrue(any(e.startswith("down:") for e in log), log)
      self.assertTrue(any(e.startswith("move:") for e in log), log)
      self.assertTrue(any(e.startswith("up:") for e in log), log)
      # Verify mouseReleased cleanup runs even if a mid-drag mouseMoved fails.
      rec.eval_js("window.__dragLog = [];")
      orig_call = rec.call

      def _boom_mid_drag(method, params=None):
        if (
            method == "Input.dispatchMouseEvent"
            and isinstance(params, dict)
            and params.get("type") == "mouseMoved"
            and params.get("buttons") == 1
        ):
          raise RuntimeError("simulated mid-drag failure")
        return orig_call(method, params)

      rec.call = _boom_mid_drag
      with self.assertRaises(RuntimeError):
        rec.drag(
            "#filter", None, 1, 1, dx=40, dy=0, duration_s=0.3, observe=False
        )
      rec.call = orig_call
      cleanup_log = rec.eval_js("window.__dragLog")
      self.assertTrue(
          any(e.startswith("down:") for e in cleanup_log), cleanup_log
      )
      self.assertTrue(
          any(e.startswith("up:") for e in cleanup_log), cleanup_log
      )
      # Verify wall-clock 1x pacing stays bounded even under slow captures.
      t0 = time.monotonic()
      frames = rec.record_realtime(
          0.5, label="Live playback", selector="#count"
      )
      elapsed = time.monotonic() - t0
      self.assertEqual(frames, max(2, int(round(0.5 * rec.fps))))
      self.assertLess(elapsed, 1.5)
      self.assertEqual(reel.readability_violations(rec.frame_log), [])
      with self.assertRaises(ValueError):
        rec.drag("#filter", None, 1, 1, dx=10, dy=0, duration_s=0)
      with self.assertRaises(ValueError):
        rec.record_realtime(0)
    finally:
      rec.close()

  def test_overlay_promotes_above_modal_dialog(self):
    """Overlay root uses manual popover to stay above top-layer <dialog>."""
    rec = reel.ReelRecorder(
        name="modal_top_layer",
        out_dir=os.path.join(self.tmp, "modal_top_layer"),
        width=1280,
        height=720,
    )
    try:
      rec.begin_segment("modal")
      rec.open_fresh_tab()
      rec.navigate(self.cur)
      rec.eval_js(
          "(() => { const d = document.createElement('dialog');"
          " d.id = 'test-modal'; d.textContent = 'Modal body';"
          " d.style.cssText = 'width:320px;height:160px;';"
          " document.body.appendChild(d); d.showModal(); })()"
      )
      rec.show_coach(
          "#test-modal", "Coach stays sharp over modal.", None, 1, 1, None
      )
      state = rec.eval_js(
          "(() => { const r = document.getElementById('armature-rec-root');"
          " return {popover: r && r.getAttribute('popover'), open: Boolean(r &&"
          " r.matches && r.matches(':popover-open')), modalOpen:"
          " Boolean(document.getElementById('test-modal')?.open)}; })()"
      )
      self.assertEqual(state["popover"], "manual")
      self.assertTrue(state["open"], state)
      self.assertTrue(state["modalOpen"], state)
    finally:
      rec.close()

  def test_overlay_stays_sharp_above_cdk_popover_backdrop(self):
    """Overlay root promotes above later [popover='manual'] blurred scrims."""
    rec = reel.ReelRecorder(
        name="popover_scrim_top_layer",
        out_dir=os.path.join(self.tmp, "popover_scrim_top_layer"),
        width=1280,
        height=720,
    )
    try:
      rec.begin_segment("popover")
      rec.open_fresh_tab()
      rec.navigate(self.cur)
      rec.ensure_overlay()

      def _decode_rgb(png_bytes: bytes, x: int, y: int) -> tuple[int, int, int]:
        raw = subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-f",
                "image2pipe",
                "-vcodec",
                "png",
                "-i",
                "pipe:0",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "rgb24",
                "pipe:1",
            ],
            input=png_bytes,
        )
        idx = (y * 1280 + x) * 3
        return raw[idx], raw[idx + 1], raw[idx + 2]

      def _el_sample_pt(
          el_id: str, dx_from_right: int, dy_from_bottom: int | None
      ) -> dict[str, int]:
        return rec.eval_js(
            "(() => { const el ="
            f" document.getElementById({json.dumps(el_id)}); const r ="
            " el.getBoundingClientRect(); return {x: Math.round(r.right -"
            f" {dx_from_right}),"
            + (
                f" y: Math.round(r.bottom - {dy_from_bottom})}}; }})()"
                if dy_from_bottom is not None
                else " y: Math.round(r.top + r.height / 2)}; })()"
            )
        )

      def _sample_coach_bg() -> tuple[int, int, int]:
        rect = _el_sample_pt("armature-rec-coach", 14, 12)
        shot = rec.call("Page.captureScreenshot", {"format": "png"})
        return _decode_rgb(
            base64.b64decode(str(shot["data"])), rect["x"], rect["y"]
        )

      # Click a button that synchronously opens a [popover='manual'] blurred
      # scrim while the fast-forward chip + beat are displayed, and assert the
      # post-click frame before cursor(false) or show_coach() is already sharp.
      rec.ensure_overlay()
      rec.eval_js("window.__armRec.ff('Fast-forward ×9', '12s')")
      rec.eval_js(
          "(() => { const p = document.createElement('div');"
          " p.id = 'cdk-scrim';"
          " p.setAttribute('popover', 'manual');"
          " p.style.cssText = 'position:fixed;inset:0;width:100vw;"
          "height:100vh;margin:0;padding:0;border:0;"
          "background:rgba(0,0,0,0.82);backdrop-filter:blur(12px);';"
          " document.body.appendChild(p);"
          " const b = document.createElement('button');"
          " b.id = 'open-popover-btn'; b.textContent = 'Open';"
          " b.style.cssText = 'position:fixed;left:40px;top:40px;width:90px;"
          "height:32px;';"
          " b.addEventListener('click', () => p.showPopover());"
          " document.body.appendChild(b); })()"
      )
      chip_pt = _el_sample_pt("armature-rec-ff-chip", 5, None)
      rec.click(
          "#open-popover-btn",
          None,
          1,
          1,
          None,
          observe=False,
          beat="Opens modal scrim",
      )
      post_click_frame = os.path.join(
          rec.frame_dir, f"frame_{rec.frame_idx - 2:04d}.png"
      )
      with open(post_click_frame, "rb") as f:
        r, g, _b = _decode_rgb(f.read(), chip_pt["x"], chip_pt["y"])
      self.assertGreater(
          r, 220, f"Post-click chip darkened behind scrim: {(r, g, _b)}"
      )
      self.assertGreater(
          g, 180, f"Post-click chip darkened behind scrim: {(r, g, _b)}"
      )

      # Show coach and reopen the same popover without calling show_coach again.
      rec.show_coach(
          None, "Coach stays sharp above CDK popover.", None, 1, 1, None
      )
      rec.eval_js(
          "(() => { const p = document.getElementById('cdk-scrim');"
          " p.hidePopover(); p.showPopover(); })()"
      )
      r2, g2, b2 = _sample_coach_bg()
      self.assertGreater(
          r2, 220, f"Coach darkened after reopen: {(r2, g2, b2)}"
      )
      self.assertGreater(
          g2, 180, f"Coach darkened after reopen: {(r2, g2, b2)}"
      )

      # Shadow DOM <dialog>.showModal() (e.g. md-dialog) promotes coach too.
      rec.eval_js(
          "(() => {"
          " const host = document.createElement('div');"
          " document.body.appendChild(host);"
          " const sr = host.attachShadow({mode: 'open'});"
          " const d = document.createElement('dialog');"
          " d.style.cssText = 'position:fixed;inset:0;width:100vw;"
          "height:100vh;max-width:none;max-height:none;margin:0;"
          "background:rgba(0,0,0,0.88);border:0;';"
          " sr.appendChild(d); d.showModal(); })()"
      )
      r3, g3, b3 = _sample_coach_bg()
      self.assertGreater(
          r3, 220, f"Coach darkened behind Shadow DOM dialog: {(r3, g3, b3)}"
      )
      self.assertGreater(
          g3, 180, f"Coach darkened behind Shadow DOM dialog: {(r3, g3, b3)}"
      )
    finally:
      rec.close()

  def test_beat_triggers_hover_tooltip_and_expands_spotlight(self):
    """beat() dispatches real hover, encloses visible tooltip, and avoids overlap."""
    rec = reel.ReelRecorder(
        name="hover_tip",
        out_dir=os.path.join(self.tmp, "hover_tip"),
        width=1280,
        height=720,
    )
    try:
      rec.navigate(self.cur)
      rec.eval_js(
          "(() => {"
          " const btn = document.createElement('button');"
          " btn.id = 'tip-btn';"
          " btn.textContent = 'Mode';"
          " btn.setAttribute('aria-describedby', 'tip-box');"
          " btn.style.cssText = 'position:fixed;left:120px;top:560px;"
          "width:120px;height:36px;';"
          " const tip = document.createElement('div');"
          " tip.id = 'tip-box';"
          " tip.setAttribute('role', 'tooltip');"
          " tip.textContent = 'Mode: Fast. Click to change.';"
          " tip.style.cssText = 'position:fixed;left:120px;top:522px;"
          "padding:5px 8px;background:#362c2d;color:#fff;opacity:0;"
          "visibility:hidden;pointer-events:none;white-space:nowrap;';"
          " btn.addEventListener('pointerenter', () => {"
          "   setTimeout(() => {"
          "     tip.style.opacity = '1'; tip.style.visibility = 'visible';"
          "   }, 120);"
          " });"
          " document.body.appendChild(btn);"
          " document.body.appendChild(tip);"
          "})()"
      )
      rec.beat(
          "#tip-btn", "Mode tooltip stays inside the ring.", hover_delay_s=0.3
      )
      rects = rec.eval_js(
          "(() => { const r = (sel) => {   const b ="
          " document.querySelector(sel).getBoundingClientRect();   return"
          " {l:b.left,t:b.top,r:b.right,b:b.bottom}; }; return {   tipVis:"
          " getComputedStyle(document.querySelector('#tip-box')).visibility,  "
          " btn: r('#tip-btn'),   tip: r('#tip-box'),   spot:"
          " r('#armature-rec-spot'),   beat: r('#armature-rec-beat'), };})()"
      )
      self.assertEqual(rects["tipVis"], "visible")
      # Spotlight encloses both the button and its hovered tooltip.
      self.assertLessEqual(rects["spot"]["l"], rects["btn"]["l"])
      self.assertLessEqual(rects["spot"]["t"], rects["tip"]["t"])
      self.assertGreaterEqual(rects["spot"]["r"], rects["tip"]["r"])
      self.assertGreaterEqual(rects["spot"]["b"], rects["btn"]["b"])
      # Beat hint does not overlap the visible tooltip.
      overlaps = (
          rects["beat"]["l"] < rects["tip"]["r"]
          and rects["beat"]["r"] > rects["tip"]["l"]
          and rects["beat"]["t"] < rects["tip"]["b"]
          and rects["beat"]["b"] > rects["tip"]["t"]
      )
      self.assertFalse(overlaps, f"Beat overlapped tooltip: {rects}")
    finally:
      rec.close()

  def _write(self, spec):
    """Writes `spec` to a temp JSON file and returns its path."""
    path = os.path.join(self.tmp, "spec.json")
    with open(path, "w", encoding="utf-8") as f:
      json.dump(spec, f)
    return path


if __name__ == "__main__":
  unittest.main()
