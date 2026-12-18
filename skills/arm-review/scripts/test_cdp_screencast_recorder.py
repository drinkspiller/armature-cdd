#!/usr/bin/env python3
"""Unit and integration tests for `cdp_screencast_recorder.py` (ADR 0019)."""

import base64
import contextlib
import http.server
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
  sys.path.insert(0, _SCRIPT_DIR)

import cdp_screencast_recorder  # pylint: disable=g-import-not-at-top

AttachedCDPRecorder = cdp_screencast_recorder.AttachedCDPRecorder
CDPRecorder = cdp_screencast_recorder.CDPRecorder
OVERLAY_INIT_JS = cdp_screencast_recorder.OVERLAY_INIT_JS
build_chrome_launch_args = cdp_screencast_recorder.build_chrome_launch_args
check_recording_prerequisites = (
    cdp_screencast_recorder.check_recording_prerequisites
)
normalize_formats = cdp_screencast_recorder.normalize_formats
parse_formats_arg = cdp_screencast_recorder.parse_formats_arg
publish_oss_media = cdp_screencast_recorder.publish_oss_media
resolve_chrome_binary = cdp_screencast_recorder.resolve_chrome_binary
run_ffmpeg = cdp_screencast_recorder.run_ffmpeg
run_spec = cdp_screencast_recorder.run_spec
run_spec_file = cdp_screencast_recorder.run_spec_file
stitch_for_formats = cdp_screencast_recorder.stitch_for_formats
stitch_scenario_clips = cdp_screencast_recorder.stitch_scenario_clips
validate_spec = cdp_screencast_recorder.validate_spec

_HAS_CHROME_AND_FFMPEG = bool(
    resolve_chrome_binary() and shutil.which("ffmpeg")
)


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

  def test_resolve_chrome_binary_prefers_explicit_executable(self):
    """Verifies preferred Chrome path resolution without requiring host Chrome."""
    with tempfile.TemporaryDirectory() as tmp_dir:
      fake_bin = os.path.join(tmp_dir, "fake-chrome")
      with open(fake_bin, "w", encoding="utf-8") as f:
        f.write("#!/bin/sh\nexit 0\n")
      os.chmod(fake_bin, stat.S_IRWXU)
      self.assertEqual(resolve_chrome_binary(fake_bin), fake_bin)

      # Explicit non-executable file and directory must raise FileNotFoundError.
      non_exec = os.path.join(tmp_dir, "not-exec-chrome")
      with open(non_exec, "w", encoding="utf-8") as f:
        f.write("#!/bin/sh\nexit 0\n")
      os.chmod(non_exec, 0o644)
      with self.assertRaisesRegex(FileNotFoundError, "not-exec-chrome"):
        resolve_chrome_binary(non_exec)
      with self.assertRaises(FileNotFoundError):
        resolve_chrome_binary(tmp_dir)

      # Explicit nonexistent chrome_bin must NOT fall back even when a valid
      # system Chrome candidate exists on disk/PATH.
      missing_bin = "/nonexistent/fake-chrome-binary-99999"

      def _which_with_system_chrome(cand: str) -> str | None:
        if cand in ("/usr/bin/google-chrome", "google-chrome"):
          return fake_bin
        return None

      with mock.patch.object(
          shutil, "which", side_effect=_which_with_system_chrome
      ):
        self.assertEqual(resolve_chrome_binary(), fake_bin)
        self.assertEqual(resolve_chrome_binary(""), fake_bin)
        with self.assertRaisesRegex(
            FileNotFoundError, "fake-chrome-binary-99999"
        ):
          resolve_chrome_binary(missing_bin)
        with self.assertRaisesRegex(
            FileNotFoundError, "fake-chrome-binary-99999"
        ):
          CDPRecorder(
              name="bad_chrome", out_dir=tmp_dir, chrome_bin=missing_bin
          )

      # When omitted and no system candidate is installed, return None.
      with (
          mock.patch.object(shutil, "which", return_value=None),
          mock.patch.object(os.path, "isfile", return_value=False),
      ):
        self.assertIsNone(resolve_chrome_binary())

  def test_build_chrome_launch_args_webgl_toggle(self):
    """SwiftShader WebGL flags default on and --disable-gpu is opt-out."""
    default_args = build_chrome_launch_args(
        "/usr/bin/google-chrome", 9222, 1440, 900
    )
    for flag in (
        "--use-gl=angle",
        "--use-angle=swiftshader",
        "--enable-unsafe-swiftshader",
        "--ignore-gpu-blocklist",
    ):
      self.assertIn(flag, default_args)
    self.assertNotIn("--disable-gpu", default_args)
    self.assertIn("--remote-debugging-port=9222", default_args)
    self.assertIn("--window-size=1440,900", default_args)

    no_webgl_args = build_chrome_launch_args(
        "/usr/bin/google-chrome", 9222, 1440, 900, webgl=False
    )
    self.assertIn("--disable-gpu", no_webgl_args)
    for flag in (
        "--use-gl=angle",
        "--use-angle=swiftshader",
        "--enable-unsafe-swiftshader",
        "--ignore-gpu-blocklist",
    ):
      self.assertNotIn(flag, no_webgl_args)

  def test_cdp_recorder_spawn_passes_webgl_and_chrome_bin(self):
    """CDPRecorder passes SwiftShader WebGL flags or --disable-gpu to Popen."""
    with tempfile.TemporaryDirectory() as tmp_dir:
      with (
          mock.patch.object(
              cdp_screencast_recorder,
              "resolve_chrome_binary",
              return_value="/opt/custom/chrome",
          ) as mock_resolve,
          mock.patch.object(
              cdp_screencast_recorder, "find_free_port", return_value=9333
          ),
          mock.patch.object(
              cdp_screencast_recorder.subprocess, "Popen"
          ) as mock_popen,
          mock.patch.object(CDPRecorder, "_connect", return_value=None),
      ):
        rec_on = CDPRecorder(
            name="gl_on",
            out_dir=tmp_dir,
            chrome_bin="/opt/custom/chrome",
        )
        try:
          mock_resolve.assert_called_with("/opt/custom/chrome")
          spawn_cmd = mock_popen.call_args.args[0]
          self.assertEqual(spawn_cmd[0], "/opt/custom/chrome")
          self.assertIn("--use-angle=swiftshader", spawn_cmd)
          self.assertIn("--enable-unsafe-swiftshader", spawn_cmd)
          self.assertNotIn("--disable-gpu", spawn_cmd)
          self.assertTrue(rec_on.webgl)
        finally:
          rec_on.proc = None

        rec_off = CDPRecorder(
            name="gl_off",
            out_dir=tmp_dir,
            chrome_bin="/opt/custom/chrome",
            webgl=False,
        )
        try:
          spawn_cmd_off = mock_popen.call_args.args[0]
          self.assertIn("--disable-gpu", spawn_cmd_off)
          self.assertNotIn("--use-angle=swiftshader", spawn_cmd_off)
          self.assertFalse(rec_off.webgl)
        finally:
          rec_off.proc = None

  def test_recording_name_rejects_path_traversal(self):
    """Recording names with path separators or dots are rejected before rmtree."""
    with tempfile.TemporaryDirectory() as tmp_dir:
      for bad_name in ("", "   ", ".", "..", "../escape", "a/b", "a\\b"):
        with self.assertRaisesRegex(ValueError, "path component"):
          CDPRecorder(name=bad_name, out_dir=tmp_dir, attach_port=9222)

  def test_normalize_formats_and_parse_cli(self):
    """normalize_formats enforces supported formats and preserves order."""
    self.assertEqual(normalize_formats(None), ("mp4", "webm", "gif"))
    self.assertEqual(normalize_formats(["mp4", "gif"]), ("mp4", "gif"))
    self.assertEqual(normalize_formats(["MP4", " gif ", "mp4"]), ("mp4", "gif"))
    self.assertEqual(parse_formats_arg("mp4, gif"), ["mp4", "gif"])
    for bad in ([], "mp4", 42, [""], ["avi"], ["mp4", 123]):
      with self.assertRaises(ValueError, msg=f"expected error for {bad!r}"):
        normalize_formats(bad)
    with self.assertRaises(ValueError):
      parse_formats_arg(" , ")

  def test_run_ffmpeg_surfaces_stderr_tail_on_failure(self):
    """run_ffmpeg captures stderr (not DEVNULL) and includes tail in RuntimeError."""
    fake_fail = subprocess.CompletedProcess(
        args=["ffmpeg", "-i", "missing.png"],
        returncode=1,
        stdout=None,
        stderr=(
            "ffmpeg version 6.0\n"
            "frame=1 fps=0\rframe=2 fps=10\rActual error line\r\n"
            "Unknown encoder 'libvpx-vp9'\n"
        ),
    )
    with mock.patch.object(
        cdp_screencast_recorder.subprocess, "run", return_value=fake_fail
    ) as mock_run:
      with self.assertRaises(RuntimeError) as ctx:
        run_ffmpeg(["ffmpeg", "-i", "missing.png"], context="webm encode")
      msg = str(ctx.exception)
      self.assertIn("webm encode", msg)
      self.assertIn("exit code 1", msg)
      self.assertIn("Unknown encoder 'libvpx-vp9'", msg)
      self.assertIn("Actual error line", msg)
      self.assertNotIn("frame=1", msg)
      cmd_passed = mock_run.call_args.args[0]
      self.assertIn("-hide_banner", cmd_passed)
      kwargs = mock_run.call_args.kwargs
      self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
      self.assertEqual(kwargs["stdout"], subprocess.DEVNULL)
      self.assertEqual(kwargs["stderr"], subprocess.PIPE)

    # Empty stderr still produces an actionable error.
    empty_fail = subprocess.CompletedProcess(
        args=["ffmpeg"], returncode=2, stdout=None, stderr=""
    )
    with mock.patch.object(
        cdp_screencast_recorder.subprocess, "run", return_value=empty_fail
    ):
      with self.assertRaisesRegex(
          RuntimeError, r"exit code 2; no stderr captured"
      ):
        run_ffmpeg(["ffmpeg"], context="mp4 encode")

    # Long stderr is truncated to the tail.
    long_stderr = ("banner line\n" * 400) + "FATAL_TAIL_MARKER: disk full\n"
    long_fail = subprocess.CompletedProcess(
        args=["ffmpeg"], returncode=1, stdout=None, stderr=long_stderr
    )
    with mock.patch.object(
        cdp_screencast_recorder.subprocess, "run", return_value=long_fail
    ):
      with self.assertRaises(RuntimeError) as ctx:
        run_ffmpeg(["ffmpeg"], context="gif encode", stderr_tail_chars=120)
      self.assertIn("FATAL_TAIL_MARKER: disk full", str(ctx.exception))
      self.assertIn("[truncated]", str(ctx.exception))

  def test_ffmpeg_real_failure_surfaces_error(self):
    """When ffmpeg is installed, a real failing invocation surfaces stderr."""
    if not shutil.which("ffmpeg"):
      self.skipTest("ffmpeg not installed")
    with tempfile.TemporaryDirectory() as tmp_dir:
      missing = os.path.join(tmp_dir, "does_not_exist.png")
      with self.assertRaises(RuntimeError) as ctx:
        run_ffmpeg(
            ["ffmpeg", "-nostdin", "-y", "-i", missing, f"{tmp_dir}/out.mp4"],
            context="missing input",
        )
      self.assertIn("No such file or directory", str(ctx.exception))
      self.assertNotIn("ffmpeg version", str(ctx.exception))

  def test_encode_methods_and_stitch_surface_ffmpeg_stderr(self):
    """Every encode/stitch helper propagates ffmpeg stderr tail via RuntimeError."""
    with tempfile.TemporaryDirectory() as tmp_dir:
      with (
          mock.patch.object(
              cdp_screencast_recorder,
              "resolve_chrome_binary",
              return_value="/usr/bin/google-chrome",
          ),
          mock.patch.object(
              cdp_screencast_recorder, "find_free_port", return_value=9446
          ),
          mock.patch.object(cdp_screencast_recorder.subprocess, "Popen"),
          mock.patch.object(CDPRecorder, "_connect", return_value=None),
      ):
        rec = CDPRecorder(name="err_check", out_dir=tmp_dir)
      rec.proc = None
      for method_name, err_marker in (
          ("encode_mp4", "x264_fail_marker"),
          ("encode_webm", "vp9_fail_marker"),
          ("encode_gif", "gif_fail_marker"),
      ):
        fail_proc = subprocess.CompletedProcess(
            args=["ffmpeg"], returncode=1, stdout=None, stderr=f"{err_marker}\n"
        )
        with mock.patch.object(
            cdp_screencast_recorder.subprocess, "run", return_value=fail_proc
        ):
          with self.assertRaisesRegex(RuntimeError, err_marker):
            getattr(rec, method_name)()

      # Check stitch_scenario_clips concat, webm, and gif failure branches.
      def _ok_then_fail(fail_on_call: int, marker: str):
        state = {"count": 0}

        def _side_effect(cmd, **_kwargs):
          state["count"] += 1
          if state["count"] == fail_on_call:
            return subprocess.CompletedProcess(
                args=cmd, returncode=1, stdout=None, stderr=f"{marker}\n"
            )
          return subprocess.CompletedProcess(
              args=cmd, returncode=0, stdout=None, stderr=""
          )

        return _side_effect

      for step_idx, marker in (
          (1, "stitch_mp4_err"),
          (2, "stitch_webm_err"),
          (3, "stitch_gif_err"),
      ):
        with mock.patch.object(
            cdp_screencast_recorder.subprocess,
            "run",
            side_effect=_ok_then_fail(step_idx, marker),
        ):
          with self.assertRaisesRegex(RuntimeError, marker):
            stitch_scenario_clips(
                [os.path.join(tmp_dir, "clip.mp4")],
                out_mp4=os.path.join(tmp_dir, "out.mp4"),
                out_webm=os.path.join(tmp_dir, "out.webm"),
                out_gif=os.path.join(tmp_dir, "out.gif"),
            )

  def test_stitch_for_formats_skips_unrequested_outputs(self):
    """stitch_for_formats skips webm when excluded and cleans temp mp4."""
    with tempfile.TemporaryDirectory() as tmp_dir:
      recorded_calls: list[dict[str, object]] = []

      def _fake_stitch(
          clip_paths,
          out_mp4,
          out_webm=None,
          out_gif=None,
          gif_width=1080,
          fps=10,
      ):
        recorded_calls.append({
            "clip_paths": clip_paths,
            "out_mp4": out_mp4,
            "out_webm": out_webm,
            "out_gif": out_gif,
            "gif_width": gif_width,
            "fps": fps,
        })
        result = {"mp4": out_mp4}
        with open(out_mp4, "wb") as f:
          f.write(b"mp4")
        if out_webm:
          with open(out_webm, "wb") as f:
            f.write(b"webm")
          result["webm"] = out_webm
        if out_gif:
          with open(out_gif, "wb") as f:
            f.write(b"gif")
          result["gif"] = out_gif
        return result

      with mock.patch.object(
          cdp_screencast_recorder,
          "stitch_scenario_clips",
          side_effect=_fake_stitch,
      ):
        res = stitch_for_formats(
            ["clip1.mp4"],
            out_dir=tmp_dir,
            name="demo",
            formats=["mp4", "gif"],
            gif_width=640,
            gif_fps=10,
        )
        self.assertEqual(res["mp4"], os.path.join(tmp_dir, "demo.mp4"))
        self.assertIsNone(res["webm"])
        self.assertEqual(res["gif"], os.path.join(tmp_dir, "demo.gif"))
        self.assertIsNone(recorded_calls[-1]["out_webm"])
        self.assertEqual(recorded_calls[-1]["fps"], 10)

        gif_only = stitch_for_formats(
            ["clip1.mp4"],
            out_dir=tmp_dir,
            name="only_gif",
            formats=["gif"],
            gif_fps=8,
        )
        self.assertIsNone(gif_only["mp4"])
        self.assertIsNone(gif_only["webm"])
        self.assertEqual(gif_only["gif"], os.path.join(tmp_dir, "only_gif.gif"))
        temp_mp4 = str(recorded_calls[-1]["out_mp4"])
        self.assertFalse(os.path.exists(temp_mp4))
        self.assertFalse(os.path.exists(os.path.join(tmp_dir, "only_gif.mp4")))

  def test_run_spec_file_forwards_options_formats_and_cleanup(self):
    """run_spec_file forwards chrome_bin/allow_prototype_harness/webgl and cleans up only on success."""
    with tempfile.TemporaryDirectory() as tmp_dir:
      spec_path = os.path.join(tmp_dir, "spec.json")
      scratch_dir = os.path.join(tmp_dir, "scratch")
      spec_data = {
          "name": "proto_demo",
          "out_dir": tmp_dir,
          "scratch_dir": scratch_dir,
          "chrome_bin": "/opt/custom/chrome",
          "allow_prototype_harness": True,
          "webgl": False,
          "formats": ["mp4", "gif"],
          "cleanup_scratch": True,
          "steps": [{"action": "navigate", "url": "file:///tmp/proto.html"}],
      }
      with open(spec_path, "w", encoding="utf-8") as f:
        json.dump(spec_data, f)

      created_kwargs: dict[str, object] = {}
      frame_dir = os.path.join(scratch_dir, "proto_demo")

      class _FakeRecorder:
        """Minimal in-memory double for `CDPRecorder`."""

        def __init__(self, **kwargs):
          created_kwargs.update(kwargs)
          os.makedirs(frame_dir, exist_ok=True)
          with open(os.path.join(frame_dir, "frame_0000.png"), "wb") as frame_f:
            frame_f.write(b"png")
          self.frame_dir = frame_dir
          self.webm_called = False
          self.gif_fps_seen = None
          self.closed = False

        def navigate(self, url, wait_sec=1.1):
          self.nav_url = (url, wait_sec)

        def encode_mp4(self):
          return os.path.join(tmp_dir, "proto_demo.mp4")

        def encode_webm(self):
          self.webm_called = True
          return os.path.join(tmp_dir, "proto_demo.webm")

        def encode_gif(self, width=1080, fps=10):
          self.gif_fps_seen = (width, fps)
          return os.path.join(tmp_dir, "proto_demo.gif")

        def cleanup_scratch_frames(self):
          shutil.rmtree(frame_dir)
          return [frame_dir]

        def close(self):
          self.closed = True

      fake_holder: list[_FakeRecorder] = []

      def _make_fake(**kwargs):
        inst = _FakeRecorder(**kwargs)
        fake_holder.append(inst)
        return inst

      with mock.patch.object(
          cdp_screencast_recorder, "CDPRecorder", side_effect=_make_fake
      ):
        res = run_spec_file(spec_path)
      self.assertEqual(created_kwargs["chrome_bin"], "/opt/custom/chrome")
      self.assertTrue(created_kwargs["allow_prototype_harness"])
      self.assertFalse(created_kwargs["webgl"])
      self.assertFalse(fake_holder[0].webm_called)
      self.assertEqual(fake_holder[0].gif_fps_seen, (1080, 10))
      self.assertIsNone(res["webm"])
      self.assertEqual(res["formats"], ["mp4", "gif"])
      self.assertTrue(res["scratch_cleaned"])
      self.assertFalse(os.path.exists(frame_dir))
      self.assertTrue(fake_holder[0].closed)

      # When encode fails, intermediate scratch PNGs MUST be preserved.
      def _make_failing(**kwargs):
        inst = _FakeRecorder(**kwargs)
        inst.encode_gif = mock.MagicMock(
            side_effect=RuntimeError("ffmpeg failed: bad palette")
        )
        return inst

      with mock.patch.object(
          cdp_screencast_recorder, "CDPRecorder", side_effect=_make_failing
      ):
        with self.assertRaisesRegex(RuntimeError, "bad palette"):
          run_spec_file(spec_path)
      self.assertTrue(os.path.exists(os.path.join(frame_dir, "frame_0000.png")))

  def test_cdp_recorder_cleanup_scratch_frames_removes_real_frame_dir(self):
    """CDPRecorder.cleanup_scratch_frames deletes its frame PNG directory."""
    with tempfile.TemporaryDirectory() as tmp_dir:
      with (
          mock.patch.object(
              cdp_screencast_recorder,
              "resolve_chrome_binary",
              return_value="/usr/bin/google-chrome",
          ),
          mock.patch.object(
              cdp_screencast_recorder, "find_free_port", return_value=9445
          ),
          mock.patch.object(cdp_screencast_recorder.subprocess, "Popen"),
          mock.patch.object(CDPRecorder, "_connect", return_value=None),
      ):
        rec = CDPRecorder(name="real_clean", out_dir=tmp_dir)
      try:
        frame_file = os.path.join(rec.frame_dir, "frame_0000.png")
        with open(frame_file, "wb") as f:
          f.write(b"png")
        removed = rec.cleanup_scratch_frames()
        self.assertEqual(removed, [rec.frame_dir])
        self.assertFalse(os.path.exists(rec.frame_dir))
        # Idempotent if called a second time.
        self.assertEqual(rec.cleanup_scratch_frames(), [])
      finally:
        rec.proc = None

  def test_validate_spec_and_cli_validate_only_v1_and_v2(self):
    """--validate_only validates both v1 specs and delegated v2 reel specs."""
    with tempfile.TemporaryDirectory() as tmp_dir:
      valid_v1 = os.path.join(tmp_dir, "valid_v1.json")
      with open(valid_v1, "w", encoding="utf-8") as f:
        json.dump(
            {
                "name": "ok_demo",
                "formats": ["mp4", "gif"],
                "gif_fps": 10,
                "webgl": True,
                "cleanup_scratch": True,
                "steps": [
                    {"action": "navigate", "url": "http://127.0.0.1:8080/"}
                ],
            },
            f,
        )
      buf = io.StringIO()
      with contextlib.redirect_stdout(buf):
        with self.assertRaises(SystemExit) as exit_ctx:
          cdp_screencast_recorder.main(["--spec", valid_v1, "--validate_only"])
      self.assertEqual(exit_ctx.exception.code, 0)
      payload = json.loads(buf.getvalue())
      self.assertEqual(payload["errors"], [])

      # CLI --formats invalid format fails --validate_only.
      buf_bad_fmt = io.StringIO()
      with contextlib.redirect_stdout(buf_bad_fmt):
        with self.assertRaises(SystemExit) as bad_fmt_ctx:
          cdp_screencast_recorder.main(
              ["--spec", valid_v1, "--validate_only", "--formats", "mp4,avi"]
          )
      self.assertEqual(bad_fmt_ctx.exception.code, 1)
      self.assertTrue(
          any(
              "Unsupported output format" in e
              for e in json.loads(buf_bad_fmt.getvalue())["errors"]
          )
      )

      # Invalid v1 spec catches bad name, synthetic URL, missing action field.
      errors, _ = validate_spec({
          "name": "../escape",
          "formats": [],
          "webgl": "false",
          "cleanup_scratch": "yes",
          "gif_fps": 0,
          "steps": [
              {"action": "navigate", "url": "file:///tmp/mock.html"},
              {"action": "drag", "x0": 0},
          ],
      })
      joined = "\n".join(errors)
      self.assertIn("name:", joined)
      self.assertIn("formats:", joined)
      self.assertIn("webgl must be a boolean", joined)
      self.assertIn("cleanup_scratch must be a boolean", joined)
      self.assertIn("gif_fps must be a positive integer", joined)
      self.assertIn("rejected synthetic URL", joined)
      self.assertIn("drag requires numeric y0", joined)

      # Valid v2 reel delegates through instructional_reel.validate_reel_spec.
      valid_v2 = os.path.join(tmp_dir, "valid_v2.json")
      with open(valid_v2, "w", encoding="utf-8") as f:
        json.dump(
            {
                "name": "v2_demo",
                "formats": ["mp4", "gif"],
                "reel": {
                    "title": "Check dialog",
                    "summary": "Walk through saving settings.",
                    "scenarios": [{
                        "id": "save",
                        "title": "Save settings",
                        "goal": "Confirm changes save.",
                        "watch_for": "confirmation toast.",
                        "url": "http://127.0.0.1:8080/",
                        "steps": [
                            {"action": "narrate", "text": "Open dialog."}
                        ],
                    }],
                    "outro": {"items": ["Settings saved"]},
                },
            },
            f,
        )
      buf_v2 = io.StringIO()
      with contextlib.redirect_stdout(buf_v2):
        with self.assertRaises(SystemExit) as v2_ctx:
          cdp_screencast_recorder.main(["--spec", valid_v2, "--validate_only"])
      self.assertEqual(v2_ctx.exception.code, 0)
      self.assertEqual(json.loads(buf_v2.getvalue())["errors"], [])

      # Non-object JSON prints an error payload and exits 1.
      bad_json = os.path.join(tmp_dir, "list.json")
      with open(bad_json, "w", encoding="utf-8") as f:
        json.dump(["not", "an", "object"], f)
      buf_list = io.StringIO()
      with contextlib.redirect_stdout(buf_list):
        with self.assertRaises(SystemExit) as list_ctx:
          cdp_screencast_recorder.main(["--spec", bad_json, "--validate_only"])
      self.assertEqual(list_ctx.exception.code, 1)
      self.assertEqual(
          json.loads(buf_list.getvalue())["errors"],
          ["spec must be a JSON object"],
      )

  @unittest.skipUnless(_HAS_CHROME_AND_FFMPEG, "requires Chrome and ffmpeg")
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

          has_webgl = rec.eval_js(
              "(() => { const c = document.createElement('canvas');"
              " return Boolean(c.getContext('webgl2') ||"
              " c.getContext('webgl')); })()"
          )
          self.assertTrue(has_webgl)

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

        # Verify optional `formats` skips .webm when unrequested.
        mp4_gif_spec = os.path.join(tmp_dir, "stitch_mp4_gif_spec.json")
        with open(mp4_gif_spec, "w", encoding="utf-8") as f:
          json.dump(
              {
                  "name": "spec_mp4_gif",
                  "out_dir": tmp_dir,
                  "gif_width": 320,
                  "formats": ["mp4", "gif"],
                  "scenario_clips": [clip1],
              },
              f,
          )
        mp4_gif_res = run_spec_file(mp4_gif_spec)
        self.assertTrue(os.path.exists(str(mp4_gif_res["mp4"])))
        self.assertIsNone(mp4_gif_res["webm"])
        self.assertFalse(
            os.path.exists(os.path.join(tmp_dir, "spec_mp4_gif.webm"))
        )
        self.assertTrue(os.path.exists(str(mp4_gif_res["gif"])))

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

  @unittest.skipUnless(_HAS_CHROME_AND_FFMPEG, "requires Chrome and ffmpeg")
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
