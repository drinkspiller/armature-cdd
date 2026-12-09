#!/usr/bin/env python3
"""Unit and integration tests for `cdp_screencast_recorder.py` (ADR 0019)."""

import base64
import http.server
import json
import os
import subprocess
import tempfile
import threading
import unittest

import cdp_screencast_recorder

AttachedCDPRecorder = cdp_screencast_recorder.AttachedCDPRecorder
CDPRecorder = cdp_screencast_recorder.CDPRecorder
OVERLAY_INIT_JS = cdp_screencast_recorder.OVERLAY_INIT_JS
check_recording_prerequisites = (
    cdp_screencast_recorder.check_recording_prerequisites
)
publish_oss_media = cdp_screencast_recorder.publish_oss_media
resolve_chrome_binary = cdp_screencast_recorder.resolve_chrome_binary
run_spec_file = cdp_screencast_recorder.run_spec_file
stitch_scenario_clips = cdp_screencast_recorder.stitch_scenario_clips


TRUSTED_TYPES_TEST_HTML = """<!DOCTYPE html>
<html>
<head>
  <meta http-equiv="Content-Security-Policy" content="require-trusted-types-for 'script';">
  <title>TrustedTypes Recorder Test</title>
</head>
<body>
  <input id="secret-pass" type="password" value="super-secret-123" />
  <input id="api-token" name="api_token" value="tok_live_abcdef" />
  <button id="start-btn" onclick="window.__phase='GENERATING'; setTimeout(() => { window.__phase='COMPLETED'; window.__done=true; }, 1200);">Start Job</button>
  <div id="fatal-banner" style="display:none;width:200px;height:40px;">Fatal backend crash</div>
  <script>
    window.__phase = 'IDLE';
    window.__done = false;
  </script>
</body>
</html>
"""


class _Handler(http.server.BaseHTTPRequestHandler):
  """Minimal HTTP handler serving the TrustedTypes CSP test page."""

  def do_GET(self):  # pylint: disable=invalid-name
    """Serves the TrustedTypes HTML fixture with CSP header."""
    body = TRUSTED_TYPES_TEST_HTML.encode("utf-8")
    self.send_response(200)
    self.send_header(
        "Content-Security-Policy", "require-trusted-types-for 'script'"
    )
    self.send_header("Content-Type", "text/html; charset=utf-8")
    self.send_header("Content-Length", str(len(body)))
    self.end_headers()
    self.wfile.write(body)

  def log_message(self, format, *args):  # pylint: disable=redefined-builtin
    """Suppresses default HTTP server stderr logging during unit tests."""
    pass


class CDPScreencastRecorderTest(unittest.TestCase):
  """End-to-end tests for TrustedTypes overlays, secret masking, and timelapse."""

  def test_overlay_init_js_has_zero_inner_html(self):
    """Verifies OVERLAY_INIT_JS uses createElementNS and zero innerHTML sinks."""
    self.assertNotIn("innerHTML", OVERLAY_INIT_JS)
    self.assertNotIn("outerHTML", OVERLAY_INIT_JS)
    self.assertIn("createElementNS", OVERLAY_INIT_JS)
    self.assertIs(AttachedCDPRecorder, CDPRecorder)

  def test_prerequisite_check_rejects_file_and_data_urls(self):
    """Verifies pre-flight checks reject synthetic schemes and find Chrome."""
    res_file = check_recording_prerequisites(
        "screencast", "file:///tmp/mock.html"
    )
    self.assertFalse(res_file["ok"])
    self.assertIn("Rejected synthetic URL", str(res_file["server_start_hint"]))

    res_data = check_recording_prerequisites(
        "screenshot", "data:text/html,<h1>Mock</h1>"
    )
    self.assertFalse(res_data["ok"])

    res_upper = check_recording_prerequisites(
        "screencast", "FILE:///tmp/mock.html"
    )
    self.assertFalse(res_upper["ok"])

    res_about = check_recording_prerequisites("screencast", "about:blank")
    self.assertFalse(res_about["ok"])

    self.assertIsNotNone(resolve_chrome_binary())

  def test_live_server_trusted_types_timelapse_masking_and_stitching(self):
    """Verifies live-server CDP recording, masking, timelapse, and stitching."""
    server = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_port
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
      prereq = check_recording_prerequisites(
          "screencast", f"http://127.0.0.1:{port}/index.html"
      )
      self.assertTrue(prereq["server_reachable"])

      with tempfile.TemporaryDirectory() as tmp_dir:
        rec = CDPRecorder(
            name="scenario_1",
            out_dir=tmp_dir,
            width=800,
            height=600,
            fps=10,
            min_hold_sec=0.2,
        )
        try:
          with self.assertRaises(ValueError):
            rec.navigate("file:///tmp/fake.html")
          with self.assertRaises(ValueError):
            rec.navigate("FILE:///tmp/fake.html")
          with self.assertRaises(ValueError):
            rec.navigate("about:blank")

          rec.navigate(
              f"http://127.0.0.1:{port}/index.html?token=secret123&auth_token=jwt999&view=main#access_token=hashsecret",
              wait_sec=0.3,
          )
          has_overlay = rec.eval_js(
              "Boolean(document.getElementById('cdp-demo-overlay-root') &&"
              " document.getElementById('cdp-demo-cursor') &&"
              " document.getElementById('cdp-demo-caption-hud'))"
          )
          self.assertTrue(has_overlay)

          href = rec.eval_js("window.location.href")
          self.assertIn("token=REDACTED", href)
          self.assertIn("auth_token=REDACTED", href)
          self.assertIn("access_token=REDACTED", href)
          has_masked_class = rec.eval_js(
              "document.getElementById('api-token').classList.contains('cdp-demo-masked-secret')"
          )
          self.assertTrue(has_masked_class)

          with self.assertRaises(RuntimeError):
            rec.eval_js("throw new Error('synthetic js error')")

          rec.explain_and_hold(
              badge="STEP 1",
              title="Trigger Async Job",
              subtitle="Click Start Job and compress the async wait.",
              seconds=0.2,
              highlight_selector="#start-btn",
          )
          rec.click_selector("#start-btn", steps=2, hold_after=0.1)
          wait_res = rec.wait_for_js(
              predicate_js="window.__done === true;",
              timeout_s=10.0,
              capture_interval_s=0.5,
              badge="TIMELAPSE",
              title="Generating CAD Geometry",
              phase_expr_js="window.__phase",
              fatal_error_selector="#fatal-banner",
          )
          self.assertTrue(wait_res["completed"])
          self.assertEqual(wait_res["last_phase"], "COMPLETED")
          self.assertGreaterEqual(int(wait_res["frames_captured"]), 2)

          clip1 = rec.encode_mp4(os.path.join(tmp_dir, "scenario_1.mp4"))
          self.assertTrue(os.path.exists(clip1))

          # Trigger fatal error selector and verify diagnostic frame capture
          rec.eval_js(
              "document.getElementById('fatal-banner').style.display = 'block';"
              " window.__done = false;"
          )
          with self.assertRaises(RuntimeError):
            rec.wait_for_js(
                predicate_js="window.__done === true",
                timeout_s=3.0,
                capture_interval_s=0.5,
                fatal_error_selector="#fatal-banner",
            )
          self.assertTrue(
              os.path.exists(os.path.join(tmp_dir, "scenario_1_diagnostic.png"))
          )
        finally:
          rec.close()

        stitched = stitch_scenario_clips(
            [clip1],
            out_mp4=os.path.join(tmp_dir, "final_reel.mp4"),
            out_gif=os.path.join(tmp_dir, "final_reel.gif"),
            gif_width=480,
            fps=10,
        )
        self.assertTrue(os.path.exists(stitched["mp4"]))
        self.assertTrue(os.path.exists(stitched["gif"]))
        self.assertFalse(
            os.path.exists(os.path.join(tmp_dir, "concat_list.txt"))
        )

        spec_file = os.path.join(tmp_dir, "stitch_spec.json")
        with open(spec_file, "w", encoding="utf-8") as f:
          json.dump(
              {
                  "name": "spec_stitched",
                  "out_dir": tmp_dir,
                  "gif_width": 320,
                  "fps": 10,
                  "scenario_clips": [clip1],
              },
              f,
          )
        spec_res = run_spec_file(spec_file)
        self.assertTrue(os.path.exists(str(spec_res["mp4"])))
        self.assertTrue(os.path.exists(str(spec_res["webm"])))
        self.assertTrue(os.path.exists(str(spec_res["gif"])))

        pub = publish_oss_media(
            [stitched["mp4"], stitched["gif"]],
            track_recordings_dir=os.path.join(tmp_dir, "recordings"),
            git_host_mode="local",
        )
        self.assertEqual(len(pub["local_paths"]), 2)
        empty_pub = publish_oss_media(
            [],
            track_recordings_dir=os.path.join(tmp_dir, "recordings"),
            git_host_mode="github",
        )
        self.assertEqual(empty_pub["local_paths"], [])
    finally:
      server.shutdown()
      server.server_close()

  def test_overlay_stays_above_cdk_style_popover_backdrop(self):
    """Verifies OVERLAY_INIT_JS stays sharp above a [popover='manual'] scrim."""
    server = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_port
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
      with tempfile.TemporaryDirectory() as tmp_dir:
        rec = CDPRecorder(
            name="popover_top_layer",
            out_dir=tmp_dir,
            width=1280,
            height=720,
            fps=10,
            min_hold_sec=0.1,
        )
        try:
          rec.navigate(f"http://127.0.0.1:{port}/index.html", wait_sec=0.2)

          def _decode_rgb(
              png_bytes: bytes, x: int, y: int
          ) -> tuple[int, int, int]:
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

          def _hud_sample_pt() -> dict[str, int]:
            return rec.eval_js(
                "(() => { const h ="
                " document.getElementById('cdp-demo-caption-hud'); const r ="
                " h.getBoundingClientRect(); return {x: Math.round(r.left +"
                " r.width - 14), y: Math.round(r.top + r.height - 10)}; })()"
            )

          def _sample_hud_bg() -> tuple[int, int, int]:
            rect = _hud_sample_pt()
            shot = rec.call("Page.captureScreenshot", {"format": "png"})
            return _decode_rgb(
                base64.b64decode(str(shot["data"])), rect["x"], rect["y"]
            )

          # Show HUD BEFORE a click opens a [popover="manual"] scrim, and check
          # the frame captured immediately after click() (before setCursor).
          rec.set_caption("TOP", "Caption before click", "Pre-popover.")
          rec.eval_js(
              "(() => {"
              " const p = document.createElement('div');"
              " p.id = 'cdk-scrim';"
              " p.setAttribute('popover', 'manual');"
              " p.style.cssText = 'position:fixed;inset:0;width:100vw;"
              "height:100vh;margin:0;padding:0;border:0;"
              "background:rgba(255,0,200,0.85);backdrop-filter:blur(12px);';"
              " document.body.appendChild(p);"
              " const b = document.createElement('button');"
              " b.id = 'open-scrim-btn'; b.textContent = 'Open';"
              " b.addEventListener('click', () => p.showPopover());"
              " document.body.appendChild(b); })()"
          )
          rec.click_selector("#open-scrim-btn", steps=1)
          hud_pt = _hud_sample_pt()
          post_click_frame = os.path.join(
              rec.frame_dir, f"frame_{rec.frame_idx - 4:04d}.png"
          )
          with open(post_click_frame, "rb") as f:
            r, g, b = _decode_rgb(f.read(), hud_pt["x"], hud_pt["y"])
          self.assertLess(
              r, 60, f"Post-click frame obscured by scrim: {(r, g, b)}"
          )
          self.assertLess(
              b, 80, f"Post-click frame obscured by scrim: {(r, g, b)}"
          )

          # Clean screenshot hides HUD (shows magenta scrim), then restores HUD
          # back on top of the open popover without another set_caption() call.
          clean_path = os.path.join(tmp_dir, "clean_over_popover.png")
          rec.save_clean_screenshot(clean_path)
          with open(clean_path, "rb") as f:
            cr, cg, cb = _decode_rgb(f.read(), hud_pt["x"], hud_pt["y"])
          self.assertGreater(
              cr, 180, f"Clean shot should expose scrim, got: {(cr, cg, cb)}"
          )
          r_restored, _, b_restored = _sample_hud_bg()
          self.assertLess(
              r_restored,
              60,
              f"Restored HUD stuck behind scrim: {(r_restored, b_restored)}",
          )
          self.assertLess(
              b_restored,
              80,
              f"Restored HUD stuck behind scrim: {(r_restored, b_restored)}",
          )

          # Re-open the same popover element without calling set_caption again.
          rec.eval_js(
              "(() => { const p = document.getElementById('cdk-scrim');"
              " p.hidePopover(); p.showPopover(); })()"
          )
          r2, _, b2 = _sample_hud_bg()
          self.assertLess(r2, 60, f"Expected dark HUD after reopen: {(r2, b2)}")
          self.assertLess(b2, 80, f"Expected dark HUD after reopen: {(r2, b2)}")

          # Shadow DOM <dialog>.showModal() (e.g. md-dialog) also promotes HUD.
          rec.eval_js(
              "(() => {"
              " const host = document.createElement('div');"
              " document.body.appendChild(host);"
              " const sr = host.attachShadow({mode: 'open'});"
              " const d = document.createElement('dialog');"
              " d.style.cssText = 'position:fixed;inset:0;width:100vw;"
              "height:100vh;max-width:none;max-height:none;margin:0;"
              "background:rgba(255,0,200,0.9);border:0;';"
              " sr.appendChild(d); d.showModal(); })()"
          )
          r3, _, b3 = _sample_hud_bg()
          self.assertLess(
              r3, 60, f"Expected dark HUD above Shadow DOM dialog: {(r3, b3)}"
          )
          self.assertLess(
              b3, 80, f"Expected dark HUD above Shadow DOM dialog: {(r3, b3)}"
          )
        finally:
          rec.close()
    finally:
      server.shutdown()
      server.server_close()


if __name__ == "__main__":
  unittest.main()
