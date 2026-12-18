#!/usr/bin/env python3
"""TrustedTypes-Safe Headless CDP Screencast & Variable-Speed Timelapse Recorder.

Implements the ADR 0019 `AttachedCDPRecorder` / `CDPRecorder` standard for
`/arm-review`:
  1. Live Server Attachment Over CDP (`http://localhost:<PORT>/...` or HTTPS
     local dev server; rejects `file://` and `data:` mocks unless
     `allow_prototype_harness=True`).
  2. 100% TrustedTypes / CSP-Safe DOM & SVG Overlays constructed exclusively via
     `document.createElement` and `document.createElementNS` (zero `.innerHTML`
     or `.outerHTML` sinks).
  3. Dual-Pacing Variable-Speed Timelapse Engine (`fps=10`):
     - `explain_and_hold(seconds >= 1.9)` for `1x` interactive inspection beats.
     - `wait_for_js(..., capture_interval_s=0.9)` for `5x-10x` timelapse async
       waits with live HUD elapsed-time and phase updates and fatal error banner
       fast-fail.
  4. Pre-Capture Secret & Token Masking (`mask_sensitive_dom`), Stalled-Wait
     Diagnostic Frame Capture (`save_diagnostic_frame`), Per-Scenario Clip
     Staging & Stitching (`stitch_scenario_clips`), Prerequisite Pre-Flight
     Checking (`check_recording_prerequisites`), and Git-Host-Agnostic OSS Media
     Publishing (`publish_oss_media`).
"""

import argparse
import base64
from collections.abc import Mapping, Sequence
import hashlib
import json
import math
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import warnings

VALID_OUTPUT_FORMATS: tuple[str, ...] = ("mp4", "webm", "gif")
DEFAULT_OUTPUT_FORMATS: tuple[str, ...] = ("mp4", "webm", "gif")
DEFAULT_GIF_FPS = 10
DEFAULT_CHROME_BIN = "/usr/bin/google-chrome"
_DEFAULT_CHROME_CANDIDATES: tuple[str, ...] = (
    DEFAULT_CHROME_BIN,
    "google-chrome",
    "chromium",
    "chromium-browser",
)
DEFAULT_FFMPEG_STDERR_TAIL_CHARS = 2000

V1_STEP_ACTIONS: tuple[str, ...] = (
    "navigate",
    "mask_secrets",
    "caption",
    "wait_for_js",
    "highlight",
    "eval",
    "hold",
    "move",
    "click",
    "drag",
    "screenshot",
)

TOP_LAYER_PROMOTER_JS = r"""
  const createTopLayerPromoter = (root) => {
    const supportsPopover = typeof root.showPopover === 'function';
    if (supportsPopover) {
      root.setAttribute('popover', 'manual');
    }
    const pendingTargets = new Set();
    let promoteQueued = false;
    const promoteTopLayer = (force = false) => {
      if (!supportsPopover || !root.isConnected || root.style.display === 'none') {
        return;
      }
      try {
        if (!root.matches(':popover-open')) {
          root.showPopover();
        } else if (force) {
          root.hidePopover();
          root.showPopover();
        }
      } catch (_e) {}
    };
    const isOpenTopLayer = (el) => {
      if (!el || !el.isConnected || el === root || root.contains(el)) {
        return false;
      }
      if (el.tagName === 'DIALOG') return Boolean(el.open);
      try {
        return Boolean(el.matches && el.matches(':popover-open'));
      } catch (_e) {
        return false;
      }
    };
    const schedulePromote = (target) => {
      if (!target || target === root || root.contains(target)) return;
      pendingTargets.add(target);
      if (promoteQueued) return;
      promoteQueued = true;
      queueMicrotask(() => {
        promoteQueued = false;
        let hasOpen = false;
        for (const el of pendingTargets) {
          if (isOpenTopLayer(el)) {
            hasOpen = true;
            break;
          }
        }
        pendingTargets.clear();
        if (hasOpen) promoteTopLayer(true);
      });
    };
    document.addEventListener('beforetoggle', (e) => {
      const t = e && e.target;
      if (!t || t.tagName === 'DETAILS' || e.newState !== 'open') return;
      schedulePromote(t);
    }, true);
    const hookKey = '__cdpTopLayerHook';
    const wrapOpenMethod = (proto, method) => {
      if (!proto || typeof proto[method] !== 'function') return;
      const orig = proto[method];
      if (orig[hookKey]) {
        orig[hookKey].fn = schedulePromote;
        return;
      }
      const state = { fn: schedulePromote };
      const wrapped = function(...args) {
        const res = orig.apply(this, args);
        state.fn(this);
        return res;
      };
      wrapped[hookKey] = state;
      proto[method] = wrapped;
    };
    wrapOpenMethod(
      window.HTMLDialogElement && window.HTMLDialogElement.prototype,
      'showModal'
    );
    wrapOpenMethod(
      window.HTMLElement && window.HTMLElement.prototype,
      'showPopover'
    );
    wrapOpenMethod(
      window.HTMLElement && window.HTMLElement.prototype,
      'togglePopover'
    );
    return promoteTopLayer;
  };
"""

_OVERLAY_INIT_JS_TEMPLATE = r"""
(() => {
  if (document.getElementById('cdp-demo-overlay-root')) return true;
  const root = document.createElement('div');
  root.id = 'cdp-demo-overlay-root';
  root.style.cssText = 'position:fixed;inset:0;width:100vw;height:100vh;' +
      'max-width:none;max-height:none;margin:0;padding:0;border:0;' +
      'background:transparent;overflow:visible;pointer-events:none;' +
      'z-index:2147483646;';

  const style = document.createElement('style');
  style.textContent = `
    #cdp-demo-overlay-root::backdrop {
      display: none !important;
      background: transparent !important;
    }
    #cdp-demo-cursor {
      position: fixed;
      left: 720px;
      top: 450px;
      width: 34px;
      height: 34px;
      transform: translate(-4px, -2px);
      pointer-events: none;
      z-index: 1000003;
      filter: drop-shadow(0 4px 10px rgba(0,0,0,0.65));
      transition: transform 80ms ease;
    }
    #cdp-demo-cursor.clicking {
      transform: translate(-4px, -2px) scale(0.85);
    }
    #cdp-demo-cursor-halo {
      position: absolute;
      left: -10px;
      top: -10px;
      width: 30px;
      height: 30px;
      border-radius: 50%;
      background: rgba(250, 204, 21, 0.34);
      border: 2.2px solid rgba(245, 158, 11, 0.92);
      box-shadow: 0 0 14px rgba(250, 204, 21, 0.55);
      transition: all 80ms ease;
    }
    #cdp-demo-cursor.clicking #cdp-demo-cursor-halo {
      background: rgba(56, 189, 248, 0.55);
      border-color: #38bdf8;
      box-shadow: 0 0 20px rgba(56, 189, 248, 0.85);
    }
    .cdp-demo-ripple {
      position: fixed;
      width: 54px;
      height: 54px;
      margin-left: -27px;
      margin-top: -27px;
      border-radius: 50%;
      border: 3px solid #38bdf8;
      background: rgba(56, 189, 248, 0.28);
      box-shadow: 0 0 20px rgba(56, 189, 248, 0.75);
      pointer-events: none;
      z-index: 1000002;
      animation: cdpDemoRippleAnim 480ms cubic-bezier(0.16, 1, 0.3, 1) forwards;
    }
    @keyframes cdpDemoRippleAnim {
      0% { transform: scale(0.28); opacity: 1; }
      100% { transform: scale(1.75); opacity: 0; }
    }
    #cdp-demo-target-box {
      position: fixed;
      left: -200px;
      top: -200px;
      width: 0;
      height: 0;
      border-radius: 8px;
      border: 2.5px solid #38bdf8;
      box-shadow: 0 0 0 5px rgba(56, 189, 248, 0.26), 0 0 18px rgba(56, 189, 248, 0.55);
      pointer-events: none;
      z-index: 1000001;
      opacity: 0;
      transition: opacity 120ms ease;
    }
    #cdp-demo-caption-hud {
      position: fixed;
      left: 50%;
      bottom: 20px;
      transform: translateX(-50%);
      min-width: 540px;
      max-width: 920px;
      padding: 13px 24px 14px;
      border-radius: 16px;
      background: rgba(10, 15, 28, 0.95);
      border: 2px solid rgba(56, 189, 248, 0.72);
      box-shadow: 0 16px 42px rgba(0, 0, 0, 0.78), 0 0 28px rgba(56, 189, 248, 0.26);
      color: #f8fafc;
      font-family: Inter, system-ui, -apple-system, sans-serif;
      pointer-events: none;
      z-index: 1000004;
      display: flex;
      flex-direction: column;
      gap: 6px;
    }
    #cdp-demo-caption-hud.pos-top {
      bottom: auto;
      top: 56px;
    }
    .cdp-demo-hud-top-row {
      display: flex;
      align-items: center;
      gap: 10px;
    }
    .cdp-demo-pill {
      padding: 3px 10px;
      border-radius: 6px;
      background: rgba(56, 189, 248, 0.22);
      border: 1px solid rgba(56, 189, 248, 0.62);
      color: #7dd3fc;
      font: 700 12.5px/1.25 'JetBrains Mono', ui-monospace, monospace;
      letter-spacing: 0.02em;
      flex-shrink: 0;
    }
    .cdp-demo-title {
      font-size: 16.5px;
      font-weight: 700;
      line-height: 1.28;
      color: #ffffff;
      letter-spacing: -0.01em;
    }
    .cdp-demo-subtitle {
      font-size: 14px;
      font-weight: 500;
      line-height: 1.45;
      color: #e2e8f0;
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

  const targetBox = document.createElement('div');
  targetBox.id = 'cdp-demo-target-box';
  root.appendChild(targetBox);

  const cursor = document.createElement('div');
  cursor.id = 'cdp-demo-cursor';
  const halo = document.createElement('div');
  halo.id = 'cdp-demo-cursor-halo';
  cursor.appendChild(halo);

  const svgNs = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(svgNs, 'svg');
  svg.setAttribute('width', '28');
  svg.setAttribute('height', '28');
  svg.setAttribute('viewBox', '0 0 28 28');
  svg.setAttribute('fill', 'none');
  svg.style.position = 'relative';

  const path = document.createElementNS(svgNs, 'path');
  path.setAttribute('d', 'M4 2L4 22L9.5 16.8L13.5 25L17 23.3L13 15.2L20.5 15.2L4 2Z');
  path.setAttribute('fill', '#0f172a');
  path.setAttribute('stroke', '#ffffff');
  path.setAttribute('stroke-width', '2.2');
  path.setAttribute('stroke-linejoin', 'round');
  svg.appendChild(path);

  const circle = document.createElementNS(svgNs, 'circle');
  circle.setAttribute('cx', '4.5');
  circle.setAttribute('cy', '3.2');
  circle.setAttribute('r', '2.2');
  circle.setAttribute('fill', '#38bdf8');
  svg.appendChild(circle);
  cursor.appendChild(svg);
  root.appendChild(cursor);

  const hud = document.createElement('div');
  hud.id = 'cdp-demo-caption-hud';
  const topRow = document.createElement('div');
  topRow.className = 'cdp-demo-hud-top-row';
  const pillSpan = document.createElement('span');
  pillSpan.className = 'cdp-demo-pill';
  pillSpan.id = 'cdp-demo-pill';
  pillSpan.textContent = 'DEMO';
  const titleSpan = document.createElement('span');
  titleSpan.className = 'cdp-demo-title';
  titleSpan.id = 'cdp-demo-title';
  titleSpan.textContent = 'Interactive Feature Walkthrough';
  topRow.appendChild(pillSpan);
  topRow.appendChild(titleSpan);

  const subDiv = document.createElement('div');
  subDiv.className = 'cdp-demo-subtitle';
  subDiv.id = 'cdp-demo-subtitle';
  subDiv.textContent = 'Watch the cursor and highlighted controls to see how each tool works.';
  hud.appendChild(topRow);
  hud.appendChild(subDiv);
  root.appendChild(hud);

  (document.body || document.documentElement).appendChild(root);

__TOP_LAYER_PROMOTER__
  const promoteTopLayer = createTopLayerPromoter(root);
  promoteTopLayer(false);

  window.__cdpDemoState = { x: 720, y: 450 };
  window.__cdpDemoPromoteTopLayer = promoteTopLayer;
  window.__cdpDemoSetCursor = (x, y, clicking) => {
    promoteTopLayer();
    window.__cdpDemoState.x = x;
    window.__cdpDemoState.y = y;
    const c = document.getElementById('cdp-demo-cursor');
    if (c) {
      c.style.left = `${Math.round(x)}px`;
      c.style.top = `${Math.round(y)}px`;
      c.classList.toggle('clicking', Boolean(clicking));
    }
  };
  window.__cdpDemoPulseRipple = (x, y) => {
    promoteTopLayer();
    const r = document.createElement('div');
    r.className = 'cdp-demo-ripple';
    r.style.left = `${Math.round(x)}px`;
    r.style.top = `${Math.round(y)}px`;
    root.appendChild(r);
    setTimeout(() => { r.remove(); }, 520);
  };
  window.__cdpDemoHighlightSelector = (selector) => {
    promoteTopLayer();
    const box = document.getElementById('cdp-demo-target-box');
    if (!box) return;
    if (!selector) {
      box.style.opacity = '0';
      return;
    }
    const el = document.querySelector(selector);
    if (!el) {
      box.style.opacity = '0';
      return;
    }
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) {
      box.style.opacity = '0';
      return;
    }
    const pad = 4;
    box.style.left = `${Math.round(r.left - pad)}px`;
    box.style.top = `${Math.round(r.top - pad)}px`;
    box.style.width = `${Math.round(r.width + pad * 2)}px`;
    box.style.height = `${Math.round(r.height + pad * 2)}px`;
    box.style.opacity = '1';
  };
  window.__cdpDemoSetCaption = (badge, title, subtitle, position) => {
    promoteTopLayer();
    const h = document.getElementById('cdp-demo-caption-hud');
    if (!h) return;
    if (!badge && !title && !subtitle) {
      h.style.display = 'none';
      return;
    }
    h.style.display = 'flex';
    h.classList.toggle('pos-top', position === 'top');
    const pillEl = document.getElementById('cdp-demo-pill');
    const titleEl = document.getElementById('cdp-demo-title');
    const subEl = document.getElementById('cdp-demo-subtitle');
    if (pillEl) pillEl.textContent = badge || 'STEP';
    if (titleEl) titleEl.textContent = title || '';
    if (subEl) {
      subEl.textContent = subtitle || '';
      subEl.style.display = subtitle ? 'block' : 'none';
    }
  };
  return true;
})();
"""

OVERLAY_INIT_JS = _OVERLAY_INIT_JS_TEMPLATE.replace(
    "__TOP_LAYER_PROMOTER__", TOP_LAYER_PROMOTER_JS
)


class MiniCDPWebSocket:
  """Minimal stdlib RFC 6455 WebSocket client for Chrome DevTools Protocol."""

  def __init__(self, sock: socket.socket, timeout: float = 30.0):
    self.sock = sock
    self.sock.settimeout(timeout)
    self._next_id = 1

  def send_text(self, text: str) -> None:
    """Sends a masked UTF-8 text frame over the CDP WebSocket."""
    payload = text.encode("utf-8")
    mask_key = os.urandom(4)
    header = bytearray([0x81])
    length = len(payload)
    if length < 126:
      header.append(0x80 | length)
    elif length < 65536:
      header.append(0x80 | 126)
      header.extend(struct.pack("!H", length))
    else:
      header.append(0x80 | 127)
      header.extend(struct.pack("!Q", length))
    header.extend(mask_key)
    masked = bytearray(payload[i] ^ mask_key[i % 4] for i in range(length))
    self.sock.sendall(header + masked)

  def _recv_exact(self, n: int) -> bytes:
    """Reads `n` bytes from the WebSocket socket."""
    buf = bytearray()
    while len(buf) < n:
      chunk = self.sock.recv(n - len(buf))
      if not chunk:
        raise ConnectionError("CDP WebSocket closed unexpectedly")
      buf.extend(chunk)
    return bytes(buf)

  def recv_text(self) -> str:
    """Receives the next text frame from the CDP WebSocket."""
    while True:
      b1, b2 = self._recv_exact(2)
      opcode = b1 & 0x0F
      masked = bool(b2 & 0x80)
      length = b2 & 0x7F
      if length == 126:
        length = struct.unpack("!H", self._recv_exact(2))[0]
      elif length == 127:
        length = struct.unpack("!Q", self._recv_exact(8))[0]
      mask_key = self._recv_exact(4) if masked else b""
      payload = self._recv_exact(length)
      if masked:
        payload = bytes(payload[i] ^ mask_key[i % 4] for i in range(length))
      if opcode == 0x8:
        raise ConnectionError("CDP WebSocket closed by peer")
      if opcode == 0x9:
        pong_mask = os.urandom(4)
        pong_masked = bytearray(
            payload[i] ^ pong_mask[i % 4] for i in range(len(payload))
        )
        pong = bytearray([0x8A, 0x80 | len(payload)]) + pong_mask + pong_masked
        self.sock.sendall(pong)
        continue
      if opcode in (0x1, 0x2):
        return payload.decode("utf-8", errors="replace")

  def call(
      self, method: str, params: dict[str, object] | None = None
  ) -> dict[str, object]:
    """Invokes a CDP RPC method and returns its result dictionary."""
    msg_id = self._next_id
    self._next_id += 1
    self.send_text(
        json.dumps({"id": msg_id, "method": method, "params": params or {}})
    )
    while True:
      raw = self.recv_text()
      data = json.loads(raw)
      if data.get("id") == msg_id:
        if "error" in data:
          raise RuntimeError(f"CDP {method} error: {data['error']}")
        return data.get("result", {})

  def close(self) -> None:
    """Closes the underlying WebSocket connection."""
    try:
      self.sock.close()
    except OSError:
      pass


def open_cdp_page_ws(
    port: int, target_id: str | None = None
) -> MiniCDPWebSocket:
  """Connects to a `page` target on `127.0.0.1:<port>`.

  Args:
    port: Chrome remote debugging port.
    target_id: Optional page target id; defaults to the first inspectable page.

  Returns:
    A connected `MiniCDPWebSocket` for the selected page.

  Raises:
    RuntimeError: If no matching page target exists or the handshake fails.
  """
  with urllib.request.urlopen(
      f"http://127.0.0.1:{port}/json/list", timeout=5.0
  ) as resp:
    targets = json.loads(resp.read().decode("utf-8"))
  ws_url = None
  for t in targets:
    if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
      if target_id is not None and t.get("id") != target_id:
        continue
      ws_url = t["webSocketDebuggerUrl"]
      break
  if not ws_url:
    raise RuntimeError(f"No inspectable page target on CDP port {port}")
  path = "/" + ws_url.split("/", 3)[-1]
  sock = socket.create_connection(("127.0.0.1", port), timeout=10.0)
  try:
    key = base64.b64encode(os.urandom(16)).decode("ascii")
    req = (
        f"GET {path} HTTP/1.1\r\n"
        f"Host: 127.0.0.1:{port}\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\n"
        "Sec-WebSocket-Version: 13\r\n\r\n"
    )
    sock.sendall(req.encode("ascii"))
    resp_buf = b""
    while b"\r\n\r\n" not in resp_buf:
      chunk = sock.recv(1024)
      if not chunk:
        raise RuntimeError("Handshake EOF from Chrome CDP")
      resp_buf += chunk
    accept_src = (key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")
    digest = hashlib.sha1(accept_src).digest()
    expected_accept = base64.b64encode(digest).decode("ascii")
    if expected_accept.encode("ascii") not in resp_buf:
      raise RuntimeError("Invalid Sec-WebSocket-Accept from Chrome CDP")
    return MiniCDPWebSocket(sock)
  except Exception:
    sock.close()
    raise


def find_free_port() -> int:
  """Returns an ephemeral free TCP port on `127.0.0.1`."""
  with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    return s.getsockname()[1]


def is_live_http_url(url: str) -> bool:
  """Returns True when `url` is a live `http://` or `https://` URL with host."""
  parsed = urllib.parse.urlparse(url.strip())
  scheme = (parsed.scheme or "").lower()
  return scheme in ("http", "https") and bool(parsed.hostname)


def resolve_chrome_binary(preferred: str | None = None) -> str | None:
  """Resolves an executable Chrome or Chromium binary path.

  Args:
    preferred: Optional explicit path or command name. When non-empty, it must
      resolve to an executable binary; no fallback to default system binaries is
      performed. Pass `None` or `""` to probe default system candidates.

  Returns:
    Path to the resolved executable binary, or `None` when `preferred` is
    omitted/empty and no default candidate is installed.

  Raises:
    FileNotFoundError: If `preferred` is explicitly provided and does not
      resolve to an executable file.
  """
  if preferred:
    cand = preferred.strip()
    if cand:
      resolved = shutil.which(cand)
      if resolved:
        return resolved
      if os.path.isfile(cand) and os.access(cand, os.X_OK):
        return cand
    raise FileNotFoundError(
        f"Explicit chrome_bin not found or not executable: {preferred!r}"
    )
  for cand in _DEFAULT_CHROME_CANDIDATES:
    resolved = shutil.which(cand)
    if resolved:
      return resolved
    if os.path.isfile(cand) and os.access(cand, os.X_OK):
      return cand
  return None


def check_recording_prerequisites(
    mode: str, target_url: str, adapter_tier: str = "auto"
) -> dict[str, object]:
  """Verifies live localhost reachability and required browser/encoding binaries."""
  parsed = urllib.parse.urlparse(target_url)
  scheme = (parsed.scheme or "").lower()
  if scheme not in ("http", "https") or not parsed.hostname:
    return {
        "ok": False,
        "server_reachable": False,
        "missing_binaries": [],
        "install_commands": [],
        "server_start_hint": (
            f"Rejected synthetic URL '{target_url}'. Live server (http:// or"
            " https://) required."
        ),
    }
  host = parsed.hostname
  port = parsed.port or (443 if scheme == "https" else 80)
  server_reachable = False
  try:
    with socket.create_connection((host, port), timeout=1.5):
      server_reachable = True
  except OSError:
    server_reachable = False

  missing_binaries: list[str] = []
  install_commands: list[str] = []
  chrome_exists = resolve_chrome_binary() is not None
  if not chrome_exists:
    missing_binaries.append("google-chrome / playwright-chromium")
    install_commands.append("npx playwright install chromium")

  if mode == "screencast":
    if not shutil.which("ffmpeg"):
      missing_binaries.append("ffmpeg")
      install_commands.append(
          "sudo apt-get update && sudo apt-get install -y ffmpeg"
      )
    if adapter_tier == "oss" and not shutil.which("gifsicle"):
      missing_binaries.append("gifsicle")
      install_commands.append("sudo apt-get install -y gifsicle")

  server_hint = ""
  if not server_reachable:
    server_hint = (
        f"Start local application server listening on {host}:{port}"
        " (e.g., ./run.sh or npm run dev)"
    )
  return {
      "ok": server_reachable and not missing_binaries,
      "server_reachable": server_reachable,
      "missing_binaries": missing_binaries,
      "install_commands": install_commands,
      "server_start_hint": server_hint,
  }


def build_chrome_launch_args(
    chrome_bin: str,
    port: int,
    width: int,
    height: int,
    webgl: bool = True,
) -> list[str]:
  """Builds headless Chrome CLI flags for standalone CDP recording.

  Args:
    chrome_bin: Executable path to Chrome or Chromium.
    port: Local remote debugging TCP port.
    width: Initial browser viewport width in pixels.
    height: Initial browser viewport height in pixels.
    webgl: If True (default), enables ANGLE/SwiftShader software WebGL flags so
      3D canvases render without a hardware GPU. If False, falls back to
      `--disable-gpu`.

  Returns:
    Argument vector suitable for `subprocess.Popen`.
  """
  if webgl:
    gpu_flags = [
        "--use-gl=angle",
        "--use-angle=swiftshader",
        "--enable-unsafe-swiftshader",
        "--ignore-gpu-blocklist",
    ]
  else:
    gpu_flags = ["--disable-gpu"]
  return [
      chrome_bin,
      "--headless=new",
      "--no-sandbox",
      *gpu_flags,
      "--disable-dev-shm-usage",
      "--password-store=basic",
      f"--remote-debugging-port={port}",
      f"--window-size={width},{height}",
      "about:blank",
  ]


def _is_finite_number(value: object) -> bool:
  """Returns True for finite int/float values (excluding bool)."""
  return (
      isinstance(value, (int, float))
      and not isinstance(value, bool)
      and math.isfinite(value)
  )


def _is_positive_int(value: object) -> bool:
  """Returns True for positive `int` values (excluding bool)."""
  return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def _validate_recording_name(name: object) -> str:
  """Ensures recording `name` is a single safe filename component."""
  if (
      not isinstance(name, str)
      or not name.strip()
      or name in (".", "..")
      or "/" in name
      or "\\" in name
      or "\x00" in name
  ):
    raise ValueError(
        "Recording name must be a non-empty path component without separators"
        f" (got {name!r})"
    )
  return name


def normalize_formats(raw_formats: object) -> tuple[str, ...]:
  """Validates and normalizes output format names, preserving order.

  Args:
    raw_formats: `None` (returns `DEFAULT_OUTPUT_FORMATS`) or a non-empty list
      or tuple of format names (`mp4`, `webm`, `gif`).

  Returns:
    Deduplicated tuple of lower-cased output format names.

  Raises:
    ValueError: If `raw_formats` is empty, the wrong type, or contains an
      unsupported format name.
  """
  if raw_formats is None:
    return DEFAULT_OUTPUT_FORMATS
  if not isinstance(raw_formats, (list, tuple)):
    raise ValueError(
        "formats must be a list of output formats (subset of "
        f"{list(VALID_OUTPUT_FORMATS)!r}), got {type(raw_formats).__name__}"
    )
  if not raw_formats:
    raise ValueError(
        "formats must be a non-empty list (choose from "
        f"{', '.join(VALID_OUTPUT_FORMATS)})"
    )
  normalized: list[str] = []
  seen: set[str] = set()
  for entry in raw_formats:
    if not isinstance(entry, str) or not entry.strip():
      raise ValueError(
          f"formats entries must be non-empty strings, got {entry!r}"
      )
    fmt = entry.strip().lower()
    if fmt not in VALID_OUTPUT_FORMATS:
      raise ValueError(
          f"Unsupported output format {entry!r}; valid formats are "
          f"{list(VALID_OUTPUT_FORMATS)!r}"
      )
    if fmt not in seen:
      seen.add(fmt)
      normalized.append(fmt)
  return tuple(normalized)


def _split_formats_cli(raw: str) -> list[str]:
  """Splits a comma-separated `--formats` CLI value into format tokens."""
  return [part.strip().lower() for part in raw.split(",") if part.strip()]


def parse_formats_arg(raw: str) -> list[str]:
  """Parses and validates a comma-separated `--formats` CLI string."""
  return list(normalize_formats(_split_formats_cli(raw)))


def _tail_stderr(
    stderr_text: str, max_chars: int = DEFAULT_FFMPEG_STDERR_TAIL_CHARS
) -> str:
  """Normalizes `ffmpeg` progress/error lines and returns the capped tail."""
  if not stderr_text:
    return ""
  lines: list[str] = []
  for raw_line in stderr_text.replace("\r\n", "\n").split("\n"):
    if "\r" in raw_line:
      parts = [part for part in raw_line.split("\r") if part.strip()]
      raw_line = parts[-1] if parts else ""
    stripped = raw_line.rstrip()
    if stripped:
      lines.append(stripped)
  joined = "\n".join(lines)
  if max_chars <= 0 or len(joined) <= max_chars:
    return joined
  prefix = "... [truncated] ...\n"
  if max_chars <= len(prefix):
    return joined[-max_chars:]
  return prefix + joined[-(max_chars - len(prefix)) :]


def run_ffmpeg(
    cmd: Sequence[str],
    context: str = "encode",
    stderr_tail_chars: int = DEFAULT_FFMPEG_STDERR_TAIL_CHARS,
) -> None:
  """Runs an `ffmpeg` subprocess, raising `RuntimeError` with stderr on error.

  Args:
    cmd: Command vector starting with `ffmpeg`.
    context: Short stage label included in failure messages.
    stderr_tail_chars: Maximum trailing stderr characters kept on failure.

  Raises:
    RuntimeError: If `ffmpeg` exits with a non-zero return code.
  """
  args = list(cmd)
  if (
      args
      and os.path.basename(args[0]) == "ffmpeg"
      and "-hide_banner" not in args
  ):
    args.insert(1, "-hide_banner")
  proc = subprocess.run(
      args,
      check=False,
      stdin=subprocess.DEVNULL,
      stdout=subprocess.DEVNULL,
      stderr=subprocess.PIPE,
      text=True,
      errors="replace",
  )
  if proc.returncode != 0:
    raw_err: object = proc.stderr
    if isinstance(raw_err, bytes):
      stderr_text = raw_err.decode("utf-8", errors="replace")
    else:
      stderr_text = str(raw_err or "")
    tail = _tail_stderr(stderr_text, max_chars=stderr_tail_chars)
    if tail:
      raise RuntimeError(
          f"ffmpeg {context} failed (exit code {proc.returncode}):\n{tail}"
      )
    raise RuntimeError(
        f"ffmpeg {context} failed (exit code {proc.returncode}; no stderr"
        " captured)"
    )


def validate_common_spec_options(
    spec: Mapping[str, object], errors: list[str]
) -> None:
  """Validates top-level recording options shared by v1 and v2 specs."""
  if spec.get("name") is not None:
    try:
      _validate_recording_name(spec["name"])
    except ValueError as exc:
      errors.append(f"name: {exc}")
  if spec.get("formats") is not None:
    try:
      normalize_formats(spec["formats"])
    except ValueError as exc:
      errors.append(f"formats: {exc}")
  for path_key in ("out_dir", "scratch_dir", "chrome_bin"):
    val = spec.get(path_key)
    if val is not None and (not isinstance(val, str) or not val.strip()):
      errors.append(f"{path_key} must be a non-empty string")
  for int_key in ("width", "height", "fps", "gif_width", "gif_fps"):
    val = spec.get(int_key)
    if val is not None and not _is_positive_int(val):
      errors.append(f"{int_key} must be a positive integer")
  attach_port = spec.get("attach_port")
  if attach_port is not None:
    if (
        not isinstance(attach_port, int)
        or isinstance(attach_port, bool)
        or not (1 <= attach_port <= 65535)
    ):
      errors.append("attach_port must be an integer in [1, 65535]")
  for bool_key in ("webgl", "allow_prototype_harness", "cleanup_scratch"):
    val = spec.get(bool_key)
    if val is not None and not isinstance(val, bool):
      errors.append(f"{bool_key} must be a boolean")
  min_hold = spec.get("min_hold_sec")
  if min_hold is not None and (
      not _is_finite_number(min_hold) or float(min_hold) < 0.0
  ):
    errors.append("min_hold_sec must be a non-negative number")


def add_common_cli_args(parser: argparse.ArgumentParser) -> None:
  """Adds shared `--spec`, `--validate_only`, and recording option CLI flags."""
  parser.add_argument(
      "--spec", required=True, help="Path to JSON recording spec file."
  )
  parser.add_argument(
      "--validate_only",
      action="store_true",
      help="Validate the recipe and exit without launching Chrome or ffmpeg.",
  )
  parser.add_argument(
      "--formats",
      default=None,
      help=(
          "Comma-separated output formats to encode (subset of mp4,webm,gif)."
          " Overrides spec['formats'] (default: mp4,webm,gif)."
      ),
  )
  parser.add_argument(
      "--gif_fps",
      type=int,
      default=None,
      help=(
          "GIF output frame rate. Overrides spec['gif_fps']"
          f" (default: {DEFAULT_GIF_FPS})."
      ),
  )
  parser.add_argument(
      "--cleanup_scratch",
      action=argparse.BooleanOptionalAction,
      default=None,
      help=(
          "Remove intermediate scratch PNG frame directories after successful"
          " encode (use --no-cleanup_scratch to override spec)."
      ),
  )
  parser.add_argument(
      "--webgl",
      action=argparse.BooleanOptionalAction,
      default=None,
      help=(
          "Enable SwiftShader software WebGL flags for headless Chrome"
          " (use --no-webgl to pass --disable-gpu)."
      ),
  )


def apply_cli_overrides(
    spec: Mapping[str, object], args: argparse.Namespace
) -> dict[str, object]:
  """Returns a shallow copy of `spec` with explicit CLI flag overrides."""
  updated = dict(spec)
  if getattr(args, "formats", None) is not None:
    updated["formats"] = _split_formats_cli(str(args.formats))
  if getattr(args, "gif_fps", None) is not None:
    updated["gif_fps"] = args.gif_fps
  if getattr(args, "cleanup_scratch", None) is not None:
    updated["cleanup_scratch"] = args.cleanup_scratch
  if getattr(args, "webgl", None) is not None:
    updated["webgl"] = args.webgl
  return updated


class CDPRecorder:
  """Records live application interactions over CDP with TrustedTypes-safe overlays and variable-speed timelapse."""

  def __init__(
      self,
      name: str,
      out_dir: str,
      scratch_dir: str | None = None,
      width: int = 1440,
      height: int = 900,
      fps: int = 10,
      min_hold_sec: float = 1.9,
      allow_prototype_harness: bool = False,
      chrome_bin: str | None = None,
      attach_port: int | None = None,
      webgl: bool = True,
  ):
    self.name = _validate_recording_name(name)
    self.out_dir = os.path.abspath(out_dir)
    os.makedirs(self.out_dir, exist_ok=True)
    base_scratch = scratch_dir or os.path.join(
        self.out_dir, "scratch", "frames"
    )
    self.frame_dir = os.path.join(base_scratch, self.name)
    self._initial_frame_dir = self.frame_dir
    if os.path.exists(self.frame_dir):
      shutil.rmtree(self.frame_dir)
    os.makedirs(self.frame_dir, exist_ok=True)
    self.width = width
    self.height = height
    self.fps = fps
    self.min_hold_sec = min_hold_sec
    self.allow_prototype_harness = allow_prototype_harness
    self.webgl = webgl
    self.frame_idx = 0
    self.attach_port = attach_port
    self.proc: subprocess.Popen[bytes] | None = None
    self.ws: MiniCDPWebSocket | None = None
    self.cur_x = width / 2.0
    self.cur_y = height / 2.0
    if attach_port is not None:
      self.port = attach_port
    else:
      resolved_chrome = resolve_chrome_binary(chrome_bin)
      if not resolved_chrome:
        raise FileNotFoundError(
            "No Chrome or Chromium binary found (checked"
            f" {_DEFAULT_CHROME_CANDIDATES!r} and PATH)"
        )
      self.port = find_free_port()
      launch_args = build_chrome_launch_args(
          resolved_chrome, self.port, width, height, webgl=webgl
      )
      self.proc = subprocess.Popen(
          launch_args,
          stdout=subprocess.DEVNULL,
          stderr=subprocess.DEVNULL,
      )
    try:
      self._connect()
    except Exception:
      self.close()
      raise

  def _connect(self) -> None:
    """Connects the WebSocket to the Chrome CDP page target and enables domains."""
    last_err = None
    for _ in range(60):
      try:
        self.ws = open_cdp_page_ws(self.port)
        break
      except Exception as e:  # pylint: disable=broad-except
        last_err = e
        time.sleep(0.1)
    if self.ws is None:
      raise RuntimeError(f"Failed to connect to headless Chrome: {last_err}")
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

  def call(
      self, method: str, params: dict[str, object] | None = None
  ) -> dict[str, object]:
    """Invokes a CDP command on the active page session."""
    assert self.ws is not None
    return self.ws.call(method, params or {})

  def eval_js(self, expr: str):
    """Evaluates a JavaScript expression in the page and returns its value."""
    res = self.call(
        "Runtime.evaluate",
        {"expression": expr, "returnByValue": True, "awaitPromise": True},
    )
    result_dict = res.get("result")
    exc = res.get("exceptionDetails") or (
        result_dict.get("exceptionDetails")
        if isinstance(result_dict, dict)
        else None
    )
    if isinstance(exc, dict) and exc:
      exc_obj = exc.get("exception")
      desc = (
          exc_obj.get("description")
          if isinstance(exc_obj, dict)
          else exc.get("text") or str(exc)
      )
      raise RuntimeError(f"JavaScript evaluation failed: {desc}")
    return result_dict.get("value") if isinstance(result_dict, dict) else None

  def ensure_overlay(self) -> None:
    """Initializes the TrustedTypes-safe DOM overlay if not already mounted."""
    self.eval_js(OVERLAY_INIT_JS)
    self.eval_js(
        f"window.__cdpDemoSetCursor({self.cur_x:.1f}, {self.cur_y:.1f}, false);"
    )

  def mask_sensitive_dom(self, extra_selectors: list[str] | None = None) -> int:
    """Masks password/token DOM inputs and scrubs sensitive URL query parameters before capture."""
    self.ensure_overlay()
    selectors = [
        'input[type="password"]',
        "[data-secret]",
        '[name*="token" i]',
        '[name*="secret" i]',
        '[name*="key" i]',
        '[name*="password" i]',
    ]
    if extra_selectors:
      selectors.extend(extra_selectors)
    combined = ", ".join(selectors)
    count = self.eval_js(f"""
      (() => {{
        let masked = 0;
        const nodes = document.querySelectorAll({json.dumps(combined)});
        for (const el of nodes) {{
          el.classList.add('cdp-demo-masked-secret');
          if ((el.tagName === 'INPUT' && el.type !== 'password') || el.tagName === 'TEXTAREA') {{
            el.setAttribute('data-masked-by-cdp', 'true');
          }}
          masked++;
        }}
        try {{
          const url = new URL(window.location.href);
          let mutated = false;
          for (const k of Array.from(url.searchParams.keys())) {{
            if (/(token|key|secret|password|auth|session)/i.test(k)) {{
              url.searchParams.set(k, 'REDACTED');
              mutated = true;
            }}
          }}
          if (url.hash && /(token|key|secret|password|auth|session)=/i.test(url.hash)) {{
            url.hash = url.hash.replace(
                /((?:token|key|secret|password|auth|session)[^=&]*)=([^&]*)/gi,
                '$1=REDACTED'
            );
            mutated = true;
          }}
          if (mutated && window.history && window.history.replaceState) {{
            window.history.replaceState(null, '', url.toString());
          }}
        }} catch (_e) {{}}
        return masked;
      }})()
    """)
    return int(count or 0)

  def set_caption(
      self,
      badge: str,
      title: str,
      subtitle: str = "",
      position: str = "bottom",
  ) -> None:
    """Sets the two-line explanatory overlay card (`badge` + `title` + `subtitle`)."""
    self.ensure_overlay()
    self.eval_js(
        f"window.__cdpDemoSetCaption({json.dumps(badge)}, {json.dumps(title)},"
        f" {json.dumps(subtitle)}, {json.dumps(position)});"
    )

  def highlight(self, selector: str | None = None) -> None:
    """Draws or clears a glowing spotlight ring around a target CSS selector."""
    self.ensure_overlay()
    self.eval_js(
        f"window.__cdpDemoHighlightSelector({json.dumps(selector or '')});"
    )

  def explain_and_hold(
      self,
      badge: str,
      title: str,
      subtitle: str,
      seconds: float = 1.9,
      highlight_selector: str | None = None,
      position: str = "bottom",
  ) -> None:
    """DEPRECATED: Use instructional_reel.py (ADR 0020) for UI screencasts."""
    warnings.warn(
        "CDPRecorder.explain_and_hold() renders deprecated v1 dark-blue"
        " overlays; use instructional_reel.py (ADR 0020) instead.",
        DeprecationWarning,
        stacklevel=2,
    )
    self.set_caption(badge, title, subtitle, position=position)
    if highlight_selector is not None:
      self.highlight(highlight_selector)
    self.hold(max(self.min_hold_sec, seconds))

  def save_diagnostic_frame(
      self, reason: str, out_path: str | None = None
  ) -> str:
    """Captures a diagnostic PNG frame with an ERROR / TIMEOUT HUD banner on failure."""
    target = out_path or os.path.join(
        self.out_dir, f"{self.name}_diagnostic.png"
    )
    self.set_caption("ERROR / TIMEOUT", f"Recording Halted: {reason}", target)
    shot = self.call("Page.captureScreenshot", {"format": "png"})
    with open(target, "wb") as f:
      f.write(base64.b64decode(shot["data"]))
    return target

  def wait_for_js(
      self,
      predicate_js: str,
      timeout_s: float = 300.0,
      capture_interval_s: float = 0.9,
      badge: str = "TIMELAPSE",
      title: str = "Waiting for async operation",
      phase_expr_js: str | None = None,
      fatal_error_selector: str | None = None,
      position: str = "bottom",
  ) -> dict[str, object]:
    """Polls `predicate_js` at `capture_interval_s` (`0.5s-1.0s`), snapping 1 frame per interval for 4x-10x timelapse."""
    interval = max(0.5, min(1.0, float(capture_interval_s)))
    speedup = round(interval * self.fps, 1)
    start_ts = time.monotonic()
    frames_captured = 0
    last_phase = "RUNNING"
    while True:
      elapsed = time.monotonic() - start_ts
      if fatal_error_selector:
        err_text = self.eval_js(f"""
          (() => {{
            const el = document.querySelector({json.dumps(fatal_error_selector)});
            if (!el) return null;
            const r = el.getBoundingClientRect();
            if (r.width === 0 && r.height === 0) return null;
            return (el.textContent || 'Fatal error banner detected').trim();
          }})()
        """)
        if err_text:
          diag_path = self.save_diagnostic_frame(f"Fatal UI error: {err_text}")
          raise RuntimeError(
              f"Fatal error selector '{fatal_error_selector}' matched"
              f" ('{err_text}'); diagnostic saved to {diag_path}"
          )
      if phase_expr_js:
        phase_val = self.eval_js(phase_expr_js)
        if phase_val:
          last_phase = str(phase_val)
      subtitle = (
          f"Elapsed: {elapsed:.1f}s · Phase: {last_phase} (~{speedup:g}x"
          " timelapse)"
      )
      self.set_caption(badge, title, subtitle, position=position)
      self.snap_frame(repeat=1)
      frames_captured += 1
      clean_pred = predicate_js.strip().rstrip(";").strip()
      done = self.eval_js(f"Boolean(({clean_pred}))")
      if done:
        return {
            "completed": True,
            "elapsed_s": round(elapsed, 2),
            "frames_captured": frames_captured,
            "last_phase": last_phase,
        }
      if elapsed >= timeout_s:
        diag_path = self.save_diagnostic_frame(
            f"Timed out after {timeout_s:.0f}s ({last_phase})"
        )
        raise RuntimeError(
            f"wait_for_js timed out after {timeout_s:.1f}s; diagnostic saved"
            f" to {diag_path}"
        )
      time.sleep(interval)

  def snap_frame(self, repeat: int = 1) -> str:
    """Captures a PNG frame and writes it `repeat` times to the frame sequence."""
    shot = self.call("Page.captureScreenshot", {"format": "png"})
    png_bytes = base64.b64decode(str(shot["data"]))
    last_path = ""
    for _ in range(max(1, repeat)):
      last_path = os.path.join(
          self.frame_dir, f"frame_{self.frame_idx:04d}.png"
      )
      with open(last_path, "wb") as f:
        f.write(png_bytes)
      self.frame_idx += 1
    return last_path

  def save_clean_screenshot(self, out_path: str) -> str:
    """Captures a clean PNG screenshot with the cursor/HUD overlay temporarily hidden."""
    self.mask_sensitive_dom()
    self.eval_js(
        "(() => { const el = document.getElementById('cdp-demo-overlay-root');"
        " if (!el) return;"
        " el.style.display = 'none';"
        " try { if (el.matches(':popover-open')) el.hidePopover(); }"
        " catch (_e) {} })()"
    )
    shot = self.call("Page.captureScreenshot", {"format": "png"})
    with open(out_path, "wb") as f:
      f.write(base64.b64decode(str(shot["data"])))
    self.eval_js(
        "(() => { const el = document.getElementById('cdp-demo-overlay-root');"
        " if (!el) return;"
        " el.style.display = '';"
        " if (window.__cdpDemoPromoteTopLayer)"
        " window.__cdpDemoPromoteTopLayer(true); })()"
    )
    return out_path

  def hold(self, seconds: float) -> None:
    """Holds the current frame for `seconds` at `self.fps`."""
    count = max(1, int(round(seconds * self.fps)))
    self.snap_frame(repeat=count)

  def move_to(self, x: float, y: float, steps: int = 5) -> None:
    """Smoothly interpolates the overlay cursor to `(x, y)` over `steps` frames."""
    self.ensure_overlay()
    x0, y0 = self.cur_x, self.cur_y
    for i in range(1, max(1, steps) + 1):
      t = i / max(1, steps)
      ease = 4 * t * t * t if t < 0.5 else 1 - pow(-2 * t + 2, 3) / 2
      cx = x0 + (x - x0) * ease
      cy = y0 + (y - y0) * ease
      self.cur_x, self.cur_y = cx, cy
      self.eval_js(f"window.__cdpDemoSetCursor({cx:.1f}, {cy:.1f}, false);")
      self.snap_frame(repeat=1)

  def get_center(self, selector: str) -> dict[str, float] | None:
    """Returns the viewport center `{x, y}` of `selector`, or `None` if hidden."""
    return self.eval_js(f"""
      (() => {{
        const el = document.querySelector({json.dumps(selector)});
        if (!el) return null;
        const r = el.getBoundingClientRect();
        if (r.width === 0 && r.height === 0) return null;
        return {{ x: r.left + r.width / 2, y: r.top + r.height / 2 }};
      }})()
    """)

  def move_to_selector(
      self, selector: str, steps: int = 5, highlight_target: bool = True
  ) -> dict[str, float] | None:
    """Moves the cursor to the center of `selector` and optionally highlights it."""
    if highlight_target:
      self.highlight(selector)
    pt = self.get_center(selector)
    if pt:
      self.move_to(pt["x"], pt["y"], steps=steps)
    return pt

  def click_at(
      self,
      x: float,
      y: float,
      real_click_selector: str | None = None,
      steps: int = 5,
      hold_after: float = 0.0,
  ) -> None:
    """Moves to `(x, y)`, renders a click ripple, and dispatches a click."""
    if real_click_selector:
      self.highlight(real_click_selector)
    self.move_to(x, y, steps=steps)
    self.eval_js(
        f"window.__cdpDemoSetCursor({x:.1f}, {y:.1f}, true);"
        f" window.__cdpDemoPulseRipple({x:.1f}, {y:.1f});"
    )
    if real_click_selector:
      self.eval_js(f"""
        (() => {{
          const el = document.querySelector({json.dumps(real_click_selector)});
          if (el) el.click();
        }})()
      """)
    else:
      self.call(
          "Input.dispatchMouseEvent",
          {
              "type": "mousePressed",
              "x": x,
              "y": y,
              "button": "left",
              "clickCount": 1,
          },
      )
      self.call(
          "Input.dispatchMouseEvent",
          {
              "type": "mouseReleased",
              "x": x,
              "y": y,
              "button": "left",
              "clickCount": 1,
          },
      )
    self.snap_frame(repeat=2)
    self.eval_js(f"window.__cdpDemoSetCursor({x:.1f}, {y:.1f}, false);")
    self.snap_frame(repeat=2)
    if hold_after > 0:
      self.hold(hold_after)

  def click_selector(
      self, selector: str, steps: int = 5, hold_after: float = 0.0
  ) -> dict[str, float] | None:
    """Moves to `selector`, highlights it, and clicks it."""
    pt = self.get_center(selector)
    if pt:
      self.click_at(
          pt["x"],
          pt["y"],
          real_click_selector=selector,
          steps=steps,
          hold_after=hold_after,
      )
    return pt

  def drag(
      self,
      x0: float,
      y0: float,
      x1: float,
      y1: float,
      steps: int = 7,
      modifiers: int = 0,
      hold_after: float = 0.0,
  ) -> None:
    """Performs a visible mouse drag from (x0, y0) to (x1, y1) via CDP mouse events."""
    self.move_to(x0, y0, steps=4)
    self.eval_js(
        f"window.__cdpDemoSetCursor({x0:.1f}, {y0:.1f}, true);"
        f" window.__cdpDemoPulseRipple({x0:.1f}, {y0:.1f});"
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
            "modifiers": modifiers,
        },
    )
    self.snap_frame(repeat=1)
    for i in range(1, max(1, steps) + 1):
      t = i / max(1, steps)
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
              "modifiers": modifiers,
          },
      )
      self.eval_js(f"window.__cdpDemoSetCursor({cx:.1f}, {cy:.1f}, true);")
      self.snap_frame(repeat=1)
    self.call(
        "Input.dispatchMouseEvent",
        {
            "type": "mouseReleased",
            "x": x1,
            "y": y1,
            "button": "left",
            "buttons": 0,
            "clickCount": 1,
            "modifiers": modifiers,
        },
    )
    self.eval_js(f"window.__cdpDemoSetCursor({x1:.1f}, {y1:.1f}, false);")
    self.snap_frame(repeat=2)
    if hold_after > 0:
      self.hold(hold_after)

  def navigate(self, url: str, wait_sec: float = 1.1) -> None:
    """Navigates to a live `http://` or `https://` URL, mounts overlays, and masks secrets."""
    parsed = urllib.parse.urlparse(url)
    scheme = (parsed.scheme or "").lower()
    if scheme not in ("http", "https") and not self.allow_prototype_harness:
      raise ValueError(
          f"Refusing to record simulated/static URL '{url}'. Screen recordings "
          "of implemented functionality MUST load the live running application "
          "server (http:// or https://) in a real headless browser."
      )
    if scheme == "https" and (parsed.hostname or "").lower() in (
        "localhost",
        "127.0.0.1",
    ):
      self.call("Security.enable")
      self.call("Security.setIgnoreCertificateErrors", {"ignore": True})
    self.call("Page.navigate", {"url": url})
    time.sleep(wait_sec)
    self.ensure_overlay()
    self.mask_sensitive_dom()

  def encode_mp4(self, out_mp4: str | None = None) -> str:
    """Encodes the captured PNG frame sequence into an H.264 `.mp4` video."""
    target = out_mp4 or os.path.join(self.out_dir, f"{self.name}.mp4")
    run_ffmpeg(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-y",
            "-framerate",
            str(self.fps),
            "-i",
            os.path.join(self.frame_dir, "frame_%04d.png"),
            "-an",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "fast",
            "-crf",
            "20",
            "-movflags",
            "+faststart",
            target,
        ],
        context=f"mp4 encode ({os.path.basename(target)})",
    )
    return target

  def encode_webm(self, out_webm: str | None = None) -> str:
    """Encodes the captured PNG frame sequence into a VP9 `.webm` video."""
    target = out_webm or os.path.join(self.out_dir, f"{self.name}.webm")
    run_ffmpeg(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-y",
            "-framerate",
            str(self.fps),
            "-i",
            os.path.join(self.frame_dir, "frame_%04d.png"),
            "-an",
            "-c:v",
            "libvpx-vp9",
            "-deadline",
            "realtime",
            "-cpu-used",
            "6",
            "-row-mt",
            "1",
            "-b:v",
            "2M",
            "-pix_fmt",
            "yuv420p",
            target,
        ],
        context=f"webm encode ({os.path.basename(target)})",
    )
    return target

  def encode_gif(
      self,
      out_gif: str | None = None,
      width: int = 1080,
      fps: int = DEFAULT_GIF_FPS,
  ) -> str:
    """Encodes the captured PNG frame sequence into a 2-pass Lanczos `.gif`."""
    target = out_gif or os.path.join(self.out_dir, f"{self.name}.gif")
    vf = (
        f"fps={fps},scale={width}:-1:flags=lanczos,split[s0][s1];"
        "[s0]palettegen=max_colors=128:stats_mode=diff[p];"
        "[s1][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle"
    )
    run_ffmpeg(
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
            "-loop",
            "0",
            target,
        ],
        context=f"gif encode ({os.path.basename(target)})",
    )
    return target

  def cleanup_scratch_frames(self) -> list[str]:
    """Removes intermediate scratch PNG frame directories for this recording.

    Invoke only after all requested encodings finish cleanly so failed encodes
    leave intermediate PNGs available for debugging or re-encoding.

    Returns:
      List of deleted directory paths.
    """
    removed: list[str] = []
    candidates = [self.frame_dir]
    if self._initial_frame_dir and self._initial_frame_dir not in candidates:
      candidates.append(self._initial_frame_dir)
    for frame_dir in candidates:
      if frame_dir and os.path.isdir(frame_dir):
        shutil.rmtree(frame_dir)
        removed.append(frame_dir)
    return removed

  def close(self) -> None:
    """Closes the CDP WebSocket and terminates any spawned Chrome process."""
    if self.ws:
      self.ws.close()
      self.ws = None
    if self.proc is not None:
      try:
        self.proc.kill()
      except OSError:
        pass
      try:
        self.proc.wait(timeout=5.0)
      except (OSError, subprocess.TimeoutExpired):
        pass
      self.proc = None


AttachedCDPRecorder = CDPRecorder


def stitch_scenario_clips(
    clip_paths: list[str],
    out_mp4: str,
    out_webm: str | None = None,
    out_gif: str | None = None,
    gif_width: int = 1080,
    fps: int = DEFAULT_GIF_FPS,
) -> dict[str, str]:
  """Concatenates per-scenario `.mp4` clips into `.mp4` and optional `.webm`/`.gif`."""
  if not clip_paths:
    raise ValueError("clip_paths must contain at least one scenario clip")
  out_dir = os.path.dirname(os.path.abspath(out_mp4))
  os.makedirs(out_dir, exist_ok=True)
  manifest_fd, manifest_path = tempfile.mkstemp(
      prefix=".concat_list_", suffix=".txt", dir=out_dir
  )
  try:
    with os.fdopen(manifest_fd, "w", encoding="utf-8") as f:
      for p in clip_paths:
        escaped = os.path.abspath(p).replace("'", "'\\''")
        f.write(f"file '{escaped}'\n")
    run_ffmpeg(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            manifest_path,
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-preset",
            "fast",
            "-crf",
            "20",
            "-movflags",
            "+faststart",
            out_mp4,
        ],
        context=f"concat mp4 ({os.path.basename(out_mp4)})",
    )
  finally:
    if os.path.exists(manifest_path):
      try:
        os.remove(manifest_path)
      except OSError:
        pass
  result = {"mp4": out_mp4}
  if out_webm:
    run_ffmpeg(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-y",
            "-i",
            out_mp4,
            "-c:v",
            "libvpx-vp9",
            "-deadline",
            "realtime",
            "-cpu-used",
            "6",
            "-row-mt",
            "1",
            "-b:v",
            "2M",
            "-pix_fmt",
            "yuv420p",
            out_webm,
        ],
        context=f"webm transcode ({os.path.basename(out_webm)})",
    )
    result["webm"] = out_webm
  if out_gif:
    vf = (
        f"fps={fps},scale={gif_width}:-1:flags=lanczos,split[s0][s1];"
        "[s0]palettegen=max_colors=128:stats_mode=diff[p];"
        "[s1][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle"
    )
    run_ffmpeg(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-y",
            "-i",
            out_mp4,
            "-vf",
            vf,
            "-loop",
            "0",
            out_gif,
        ],
        context=f"gif transcode ({os.path.basename(out_gif)})",
    )
    result["gif"] = out_gif
  return result


def stitch_for_formats(
    clip_paths: Sequence[str],
    out_dir: str,
    name: str,
    formats: Sequence[str] | None = None,
    gif_width: int = 1080,
    gif_fps: int = DEFAULT_GIF_FPS,
) -> dict[str, str | None]:
  """Stitches `clip_paths` and keeps only the requested output `formats`."""
  safe_name = _validate_recording_name(name)
  selected = normalize_formats(formats)
  fmt_set = set(selected)
  want_mp4 = "mp4" in fmt_set
  out_webm = (
      os.path.join(out_dir, f"{safe_name}.webm") if "webm" in fmt_set else None
  )
  out_gif = (
      os.path.join(out_dir, f"{safe_name}.gif") if "gif" in fmt_set else None
  )
  os.makedirs(out_dir, exist_ok=True)
  tmp_mp4_path: str | None = None
  if want_mp4:
    out_mp4 = os.path.join(out_dir, f"{safe_name}.mp4")
  else:
    fd, tmp_mp4_path = tempfile.mkstemp(
        prefix=f".{safe_name}_stitch_", suffix=".mp4", dir=out_dir
    )
    os.close(fd)
    out_mp4 = tmp_mp4_path
  try:
    stitched = stitch_scenario_clips(
        clip_paths=list(clip_paths),
        out_mp4=out_mp4,
        out_webm=out_webm,
        out_gif=out_gif,
        gif_width=gif_width,
        fps=gif_fps,
    )
    return {
        "mp4": stitched["mp4"] if want_mp4 else None,
        "webm": stitched.get("webm"),
        "gif": stitched.get("gif"),
    }
  finally:
    if tmp_mp4_path and os.path.exists(tmp_mp4_path):
      try:
        os.remove(tmp_mp4_path)
      except OSError:
        pass


def publish_oss_media(
    file_paths: list[str],
    track_recordings_dir: str,
    git_host_mode: str = "local",
    release_tag: str = "armature-media",
) -> dict[str, object]:
  """Copies media into `<track_dir>/recordings/` and optionally uploads via Git-host CLI (`gh`, `tea`, `glab`)."""
  os.makedirs(track_recordings_dir, exist_ok=True)
  staged_paths: list[str] = []
  for src in file_paths:
    if os.path.exists(src):
      dst = os.path.join(track_recordings_dir, os.path.basename(src))
      if os.path.abspath(src) != os.path.abspath(dst):
        shutil.copy2(src, dst)
      if dst.endswith(".gif") and shutil.which("gifsicle"):
        subprocess.run(
            ["gifsicle", "-O3", "--lossy=80", "-b", dst],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
      staged_paths.append(dst)

  uploaded_urls: list[str] = []
  if not staged_paths:
    return {
        "local_paths": staged_paths,
        "git_host_mode": git_host_mode,
        "uploaded": uploaded_urls,
    }
  if git_host_mode == "github" and shutil.which("gh"):
    subprocess.run(
        [
            "gh",
            "release",
            "create",
            release_tag,
            "--prerelease",
            "--title",
            "Armature Review Media",
            "--notes",
            "Automated review recordings",
        ],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    res = subprocess.run(
        ["gh", "release", "upload", release_tag, "--clobber"] + staged_paths,
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode == 0:
      uploaded_urls.extend(staged_paths)
  elif git_host_mode == "gitea" and shutil.which("tea"):
    for p in staged_paths:
      res = subprocess.run(
          ["tea", "release", "asset", "create", release_tag, p],
          capture_output=True,
          text=True,
          check=False,
      )
      if res.returncode == 0:
        uploaded_urls.append(p)
  elif git_host_mode == "gitlab" and shutil.which("glab"):
    res = subprocess.run(
        ["glab", "release", "upload", release_tag] + staged_paths,
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode == 0:
      uploaded_urls.extend(staged_paths)

  return {
      "local_paths": staged_paths,
      "git_host_mode": git_host_mode,
      "uploaded": uploaded_urls,
  }


def _import_instructional_reel():
  """Lazily imports the sibling `instructional_reel` module."""
  script_dir = os.path.dirname(os.path.abspath(__file__))
  if script_dir not in sys.path:
    sys.path.insert(0, script_dir)
  import instructional_reel  # pylint: disable=g-import-not-at-top

  return instructional_reel


def validate_spec(spec: object) -> tuple[list[str], list[str]]:
  """Validates a v1 or v2 (`reel`) JSON recording spec.

  Args:
    spec: Parsed JSON object describing a v1 recording, stitch job, or v2 reel.

  Returns:
    Tuple `(errors, warnings)` where `errors` lists fatal schema problems and
    `warnings` lists non-fatal advisory checks.
  """
  if not isinstance(spec, dict):
    return (["spec must be a JSON object"], [])
  if "reel" in spec:
    # v2 instructional reels (ADR 0020) live in a sibling module; imported
    # lazily to avoid a circular import.
    return _import_instructional_reel().validate_reel_spec(spec)
  errors: list[str] = []
  warnings_list: list[str] = []
  if spec.get("name") is None:
    errors.append("name is required")
  validate_common_spec_options(spec, errors)
  raw_allow_proto = spec.get("allow_prototype_harness")
  allow_proto = isinstance(raw_allow_proto, bool) and raw_allow_proto
  scenario_clips = spec.get("scenario_clips")
  steps = spec.get("steps")
  has_clips = False
  has_steps = False
  if scenario_clips is not None:
    if not isinstance(scenario_clips, list):
      errors.append("scenario_clips must be a list of file paths")
    else:
      for i, clip in enumerate(scenario_clips):
        if not isinstance(clip, str) or not clip.strip():
          errors.append(
              f"scenario_clips[{i}] must be a non-empty file path string"
          )
      has_clips = bool(scenario_clips)
  if steps is not None:
    if not isinstance(steps, list):
      errors.append("steps must be a list of step objects")
    else:
      has_steps = bool(steps)
      for i, step in enumerate(steps):
        loc = f"steps[{i}]"
        if not isinstance(step, dict):
          errors.append(f"{loc} must be an object")
          continue
        action = step.get("action")
        if action not in V1_STEP_ACTIONS:
          errors.append(f"{loc}: unknown or missing action {action!r}")
          continue
        if action == "navigate":
          url = step.get("url")
          if not isinstance(url, str) or not url.strip():
            errors.append(f"{loc}: navigate requires a non-empty url")
          elif not allow_proto and not is_live_http_url(url):
            errors.append(
                f"{loc}: rejected synthetic URL {url!r} (set"
                " allow_prototype_harness=true to allow non-http(s) URLs)"
            )
        elif action == "wait_for_js":
          pred = step.get("predicate_js")
          if not isinstance(pred, str) or not pred.strip():
            errors.append(f"{loc}: wait_for_js requires predicate_js")
        elif action == "eval":
          expr = step.get("expression")
          if not isinstance(expr, str) or not expr.strip():
            errors.append(f"{loc}: eval requires expression")
        elif action == "screenshot":
          path = step.get("path")
          if not isinstance(path, str) or not path.strip():
            errors.append(f"{loc}: screenshot requires path")
        elif action in ("move", "click"):
          if "selector" in step:
            sel = step.get("selector")
            if not isinstance(sel, str) or not sel.strip():
              errors.append(f"{loc}: {action} selector must be non-empty")
          elif not (
              _is_finite_number(step.get("x"))
              and _is_finite_number(step.get("y"))
          ):
            errors.append(
                f"{loc}: {action} requires selector or numeric x and y"
            )
        elif action == "drag":
          for coord in ("x0", "y0", "x1", "y1"):
            if not _is_finite_number(step.get(coord)):
              errors.append(f"{loc}: drag requires numeric {coord}")
  if not has_clips and not has_steps:
    errors.append("v1 spec requires a non-empty 'steps' or 'scenario_clips'")
  elif has_clips and has_steps:
    warnings_list.append(
        "both 'steps' and 'scenario_clips' are set; 'steps' will be recorded"
        " and 'scenario_clips' will be ignored"
    )
  return (errors, warnings_list)


def run_spec(spec: dict[str, object]) -> dict[str, object]:
  """Executes a declarative JSON recording recipe dict and returns outputs."""
  if not isinstance(spec, dict):
    raise ValueError("Invalid recording spec: top-level JSON must be an object")
  if "reel" in spec:
    # v2 instructional reels (ADR 0020) live in a sibling module; imported
    # lazily to avoid a circular import.
    return _import_instructional_reel().run_reel(spec)
  errors, _ = validate_spec(spec)
  if errors:
    raise ValueError("Invalid recording spec:\n  " + "\n  ".join(errors))
  raw_out_dir = spec.get("out_dir")
  out_dir = os.path.abspath(
      str(raw_out_dir) if raw_out_dir is not None else "/tmp/cdp_screencasts"
  )
  os.makedirs(out_dir, exist_ok=True)
  name = str(spec["name"])
  raw_fps = spec.get("fps")
  fps = 10 if raw_fps is None else int(raw_fps)
  raw_gif_width = spec.get("gif_width")
  gif_width = 1080 if raw_gif_width is None else int(raw_gif_width)
  raw_gif_fps = spec.get("gif_fps")
  gif_fps = DEFAULT_GIF_FPS if raw_gif_fps is None else int(raw_gif_fps)
  formats = normalize_formats(spec.get("formats"))
  scenario_clips = list(spec.get("scenario_clips") or [])
  steps = list(spec.get("steps") or [])
  if scenario_clips and not steps:
    outputs = stitch_for_formats(
        clip_paths=scenario_clips,
        out_dir=out_dir,
        name=name,
        formats=formats,
        gif_width=gif_width,
        gif_fps=gif_fps,
    )
    return {
        "name": name,
        "mp4": outputs["mp4"],
        "webm": outputs["webm"],
        "gif": outputs["gif"],
        "formats": list(formats),
        "scratch_cleaned": False,
    }
  raw_width = spec.get("width")
  width = 1440 if raw_width is None else int(raw_width)
  raw_height = spec.get("height")
  height = 900 if raw_height is None else int(raw_height)
  raw_min_hold = spec.get("min_hold_sec")
  min_hold_sec = 1.9 if raw_min_hold is None else float(raw_min_hold)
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
  rec = CDPRecorder(
      name=name,
      out_dir=out_dir,
      scratch_dir=spec.get("scratch_dir"),
      width=width,
      height=height,
      fps=fps,
      min_hold_sec=min_hold_sec,
      allow_prototype_harness=allow_prototype_harness,
      chrome_bin=chrome_bin,
      attach_port=spec.get("attach_port"),
      webgl=webgl,
  )
  try:
    for step in steps:
      action = step.get("action")
      if action == "navigate":
        rec.navigate(step["url"], wait_sec=float(step.get("wait_sec", 1.1)))
      elif action == "mask_secrets":
        rec.mask_sensitive_dom(step.get("extra_selectors"))
      elif action == "caption":
        rec.explain_and_hold(
            badge=step.get("badge", "STEP"),
            title=step.get("title", step.get("text", "")),
            subtitle=step.get("subtitle", ""),
            seconds=float(step.get("hold_seconds", 1.9)),
            highlight_selector=step.get("highlight_selector"),
            position=step.get("position", "bottom"),
        )
      elif action == "wait_for_js":
        rec.wait_for_js(
            predicate_js=step["predicate_js"],
            timeout_s=float(step.get("timeout_s", 300.0)),
            capture_interval_s=float(step.get("capture_interval_s", 0.9)),
            badge=step.get("badge", "TIMELAPSE"),
            title=step.get("title", "Waiting for async operation"),
            phase_expr_js=step.get("phase_expr_js"),
            fatal_error_selector=step.get("fatal_error_selector"),
            position=step.get("position", "bottom"),
        )
      elif action == "highlight":
        rec.highlight(step.get("selector"))
      elif action == "eval":
        rec.eval_js(step["expression"])
      elif action == "hold":
        rec.hold(float(step.get("seconds", 1.9)))
      elif action == "move":
        if "selector" in step:
          rec.move_to_selector(
              step["selector"],
              steps=int(step.get("steps", 5)),
              highlight_target=bool(step.get("highlight", True)),
          )
        else:
          rec.move_to(
              float(step["x"]),
              float(step["y"]),
              steps=int(step.get("steps", 5)),
          )
      elif action == "click":
        if "selector" in step:
          rec.click_selector(
              step["selector"],
              steps=int(step.get("steps", 5)),
              hold_after=float(step.get("hold_after", 1.9)),
          )
        else:
          rec.click_at(
              float(step["x"]),
              float(step["y"]),
              real_click_selector=step.get("real_click_selector"),
              steps=int(step.get("steps", 5)),
              hold_after=float(step.get("hold_after", 1.9)),
          )
      elif action == "drag":
        rec.drag(
            float(step["x0"]),
            float(step["y0"]),
            float(step["x1"]),
            float(step["y1"]),
            steps=int(step.get("steps", 7)),
            modifiers=int(step.get("modifiers", 0)),
            hold_after=float(step.get("hold_after", 1.9)),
        )
      elif action == "screenshot":
        rec.save_clean_screenshot(step["path"])
    fmt_set = set(formats)
    mp4_path = rec.encode_mp4() if "mp4" in fmt_set else None
    webm_path = rec.encode_webm() if "webm" in fmt_set else None
    gif_path = (
        rec.encode_gif(width=gif_width, fps=gif_fps)
        if "gif" in fmt_set
        else None
    )
    scratch_cleaned = False
    if cleanup_scratch:
      rec.cleanup_scratch_frames()
      scratch_cleaned = True
    return {
        "name": name,
        "mp4": mp4_path,
        "webm": webm_path,
        "gif": gif_path,
        "formats": list(formats),
        "scratch_cleaned": scratch_cleaned,
    }
  finally:
    rec.close()


def run_spec_file(spec_path: str) -> dict[str, object]:
  """Executes a declarative JSON recording recipe file and returns outputs."""
  with open(spec_path, "r", encoding="utf-8") as f:
    spec = json.load(f)
  return run_spec(spec)


def main(argv: Sequence[str] | None = None) -> None:
  """CLI entry point for declarative JSON screencast recording."""
  parser = argparse.ArgumentParser(
      description=(
          "Record headless Chrome UI screencasts with TrustedTypes-safe"
          " overlays and variable-speed timelapse."
      )
  )
  add_common_cli_args(parser)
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
    raise ValueError("Invalid recording spec: top-level JSON must be an object")
  spec = apply_cli_overrides(raw_spec, args)
  if args.validate_only:
    errors, warn_list = validate_spec(spec)
    print(json.dumps({"errors": errors, "warnings": warn_list}, indent=2))
    raise SystemExit(1 if errors else 0)
  res = run_spec(spec)
  print(json.dumps(res, indent=2))


if __name__ == "__main__":
  main()
