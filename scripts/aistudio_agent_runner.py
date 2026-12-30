#!/usr/bin/env python3
"""
BoardStudy Automated Google AI Studio YouTube Extractor via `agent-browser`.

Connects to an already-running `agent-browser` session (attached to the user's
logged-in Google Chrome window) and extracts exhaustive Markdown + LaTeX notes
for each pending video in a playlist JSON, one video at a time.

Zero LLM/subagent quota burn. Zero API rate limits.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

_ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT_DIR)

from scripts.aistudio_bridge import build_youtube_markdown_prompt

DEFAULT_PLAYLIST = os.path.join(_ROOT_DIR, "scratch", "aistudio", "playlist_udaan_maths_10.json")
DEFAULT_OUTDIR = os.path.join(_ROOT_DIR, "scratch", "aistudio", "markdown")
DEFAULT_AUTOMATION_PROFILE_DIR = os.path.expanduser("~/.config/boardstudy-chrome")
DEFAULT_DEBUG_PORT = 9222
DEFAULT_DEVTOOLS_PORT_FILE = os.path.expanduser("~/.config/google-chrome/DevToolsActivePort")
AI_STUDIO_NEW_CHAT_URL = "https://aistudio.google.com/prompts/new_chat"

CHAPTER_HINTS: Dict[str, Tuple[str, str, str]] = {
    "o99ipp9OJ7o": ("Class 10", "Mathematics", "12: Surface Areas and Volumes"),
    "6ISZUJ169vc": ("Class 10", "Mathematics", "11: Areas Related to Circles"),
    "CzNYB4J7FKo": ("Class 10", "Mathematics", "10: Circles"),
    "bgxacN97zkI": ("Class 10", "Mathematics", "9: Some Applications of Trigonometry"),
    "CV0355P_7gw": ("Class 10", "Mathematics", "8: Introduction to Trigonometry"),
    "XUx87Bbn-v0": ("Class 10", "Mathematics", "7: Coordinate Geometry"),
    "G4Bs2Em_HjE": ("Class 10", "Mathematics", "6: Triangles"),
}


def _slugify(text: str) -> str:
    head = text.split("|")[0].strip()
    return re.sub(r"[^a-zA-Z0-9]+", "_", head.lower()).strip("_")[:48]


def _ab(session: str, *args: str, timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["agent-browser", "--session", session, *args],
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _snapshot(session: str) -> str:
    p = _ab(session, "snapshot", timeout=60)
    if p.returncode != 0:
        raise RuntimeError(f"snapshot failed: {p.stderr.strip() or p.stdout.strip()}")
    return p.stdout


def _find_ref(snap: str, pattern: str) -> Optional[str]:
    m = re.search(pattern, snap)
    return f"@{m.group(1)}" if m else None


def _read_clipboard() -> str:
    for cmd in (
        ["xclip", "-o", "-selection", "clipboard"],
        ["xsel", "-ob"],
        ["wl-paste", "-n"],
    ):
        if shutil.which(cmd[0]):
            try:
                p = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
                if p.returncode == 0 and p.stdout:
                    return p.stdout
            except Exception:
                continue
    return ""


def _read_clipboard_via_browser(session: str) -> str:
    """Fallback: read clipboard via browser navigator.clipboard.readText()."""
    js = "navigator.clipboard.readText().then(t => t).catch(() => '')"
    p = _ab(session, "eval", js, timeout=30)
    if p.returncode == 0 and p.stdout.strip():
        out = p.stdout.strip()
        try:
            decoded = json.loads(out)
            if isinstance(decoded, str):
                return decoded
        except Exception:
            return out
    return ""


def _wait_for_generation(session: str, max_wait: int = 420) -> Dict[str, Any]:
    """Polls until AI Studio's Stop button disappears AND the last model turn finishes rendering."""
    start = time.time()
    last_log = 0.0
    empty_polls = 0
    while time.time() - start < max_wait:
        snap = _snapshot(session)
        elapsed = int(time.time() - start)
        if re.search(r'- button "Stop" \[ref=e\d+\]', snap):
            # Auto-abort if AI Studio displays its stalled thinking banner ("No new activity for ...")
            if "Still waiting for response" in snap or "No new activity for" in snap:
                print(f"  ! Detected stalled thinking banner at {elapsed}s — clicking Stop & retrying...")
                _ab(
                    session,
                    "eval",
                    '(() => { const b = Array.from(document.querySelectorAll("button")).find(e => /^Stop$/i.test((e.innerText || "").trim())); if (b) b.click(); return !!b; })()',
                    timeout=15,
                )
                time.sleep(1.5)
                return {"ok": False, "error": "stalled_thinking", "elapsed": elapsed}
            if elapsed - last_log >= 15:
                print(f"  ... still generating ({elapsed}s)")
                last_log = elapsed
            time.sleep(5)
            continue

        # Check for errors on page
        txt_p = _ab(session, "get", "text", "body", timeout=30)
        body_text = txt_p.stdout if txt_p.returncode == 0 else ""
        if "Failed to generate content" in body_text or "Permission denied" in body_text:
            return {"ok": False, "error": "permission_denied_or_generate_failed", "elapsed": elapsed}
        if "recitation" in body_text.lower() and "block" in body_text.lower():
            return {"ok": False, "error": "recitation_block", "elapsed": elapsed}

        # Ensure the last model turn has actually rendered (> 500 chars)
        len_p = _ab(
            session,
            "eval",
            "(() => { const t = document.querySelectorAll('ms-chat-turn'); return t.length ? t[t.length-1].innerText.length : 0; })()",
            timeout=15,
        )
        try:
            turn_len = int(len_p.stdout.strip())
        except Exception:
            turn_len = 0

        if turn_len < 500 and empty_polls < 10:
            empty_polls += 1
            time.sleep(3)
            continue

        time.sleep(1.5)
        snap = _snapshot(session)
        return {"ok": True, "elapsed": elapsed, "snapshot": snap}
    return {"ok": False, "error": f"timeout_after_{max_wait}s", "elapsed": int(time.time() - start)}


def _install_clipboard_hook(session: str) -> None:
    """Intercepts AI Studio's Copy-as-markdown write (Clipboard.prototype, writeText, write, execCommand)."""
    js = """(() => {
      window.__bs_last_md = '';
      if (!window.__bs_hooked) {
        // 1. Hook Clipboard.prototype.writeText (covers cached navigator.clipboard refs)
        if (typeof Clipboard !== 'undefined' && Clipboard.prototype && Clipboard.prototype.writeText) {
          const origProtoWriteText = Clipboard.prototype.writeText;
          Clipboard.prototype.writeText = async function(text) {
            window.__bs_last_md = String(text || '');
            try { return await origProtoWriteText.call(this, text); } catch (e) {}
          };
        }
        // 2. Hook Clipboard.prototype.write (ClipboardItem)
        if (typeof Clipboard !== 'undefined' && Clipboard.prototype && Clipboard.prototype.write) {
          const origProtoWrite = Clipboard.prototype.write;
          Clipboard.prototype.write = async function(items) {
            try {
              for (const item of (items || [])) {
                if (item.types && item.types.includes('text/plain')) {
                  const blob = await item.getType('text/plain');
                  window.__bs_last_md = await blob.text();
                }
              }
            } catch (e) {}
            try { return await origProtoWrite.call(this, items); } catch (e) {}
          };
        }
        // 3. Hook document.execCommand('copy') fallback (hidden textarea selection)
        const origExec = document.execCommand ? document.execCommand.bind(document) : null;
        if (origExec) {
          document.execCommand = function(cmd, ...args) {
            if (String(cmd).toLowerCase() === 'copy') {
              const el = document.activeElement;
              const val = (el && (el.value || el.innerText)) || (window.getSelection && String(window.getSelection())) || '';
              if (val && val.length > window.__bs_last_md.length) {
                window.__bs_last_md = val;
              }
            }
            return origExec(cmd, ...args);
          };
        }
        window.__bs_hooked = true;
      }
      return true;
    })()"""
    _ab(session, "eval", js, timeout=15)


def is_valid_markdown(md: str, *, require_latex: bool = True) -> Tuple[bool, str]:
    """Strict quality gate so broken plain-text DOM dumps can never be saved as Markdown."""
    text = (md or "").strip()
    if len(text) < 500:
        return False, f"too short ({len(text)} chars)"
    lines = text.splitlines()
    if not any(ln.startswith("# ") for ln in lines[:15]):
        return False, "missing top-level '# ' Markdown heading"
    if require_latex and "$" not in text:
        return False, "missing LaTeX math delimiters ('$')"
    if len(lines) > 3000:
        return False, f"excessive line count ({len(lines)} lines — likely broken DOM innerText)"
    if "\n𝜋\nπ\n" in text or "\nπ\n" in text[:2000]:
        return False, "detected broken rendered KaTeX text instead of LaTeX"
    return True, "ok"


def _copy_markdown_from_last_turn(session: str, snap: str, *, require_latex: bool = True) -> str:
    """Clicks the last model turn's options menu -> 'Copy as markdown' and validates real Markdown."""
    _install_clipboard_hook(session)
    snap = _dismiss_drive_modal(session, snap)

    decoded = ""
    for copy_try in range(4):
        if copy_try > 0:
            time.sleep(2.0)
        # Dismiss Drive modal via JS click if open
        _ab(session, "eval", '(() => { const b = Array.from(document.querySelectorAll("button")).find(e => /Cancel and use Temporary chat/i.test(e.textContent || "")); if (b) b.click(); return !!b; })()', timeout=15)
        time.sleep(0.4)
        # Nudge Angular virtual scroller (ms-autoscroll-container) so offscreen last turn hydrates
        _ab(session, "eval", '(() => { const sc = document.querySelector("ms-autoscroll-container"); if (sc) { const maxTop = Math.max(0, sc.scrollHeight - sc.clientHeight); sc.scrollTop = Math.max(0, maxTop - 120); sc.dispatchEvent(new Event("scroll")); setTimeout(() => { sc.scrollTop = maxTop; sc.dispatchEvent(new Event("scroll")); }, 150); } return !!sc; })()', timeout=15)
        time.sleep(1.0)
        # Scroll last non-thought chat turn into view, JS-click its 'Open options' button, then JS-click 'Copy as markdown'
        _ab(session, "eval", '(() => { const btns = Array.from(document.querySelectorAll(\'button[aria-label="Open options"]\')).filter(b => !b.closest("ms-thought-chunk")); if (btns.length) { const last = btns[btns.length - 1]; last.scrollIntoView({block: "center"}); last.click(); return true; } return false; })()', timeout=15)
        time.sleep(0.9)
        _ab(session, "eval", '(() => { const items = Array.from(document.querySelectorAll("[role=menuitem]")); const md = items.find(e => /Copy (as )?markdown/i.test(e.textContent || "")); if (md) { md.click(); return true; } return false; })()', timeout=15)
        time.sleep(1.5)

        p = _ab(session, "eval", "window.__bs_last_md || ''", timeout=30)
        if p.returncode == 0 and p.stdout.strip():
            out = p.stdout.strip()
            try:
                val = json.loads(out)
            except Exception:
                val = out
            if isinstance(val, str) and len(val.strip()) > 0:
                decoded = val
                break

    if decoded:
        ok, reason = is_valid_markdown(decoded, require_latex=require_latex)
        if ok:
            return decoded.strip() + "\n"
        raise RuntimeError(f"Captured clipboard content failed Markdown validation: {reason}")

    # Fallback: OS clipboard if installed (still strictly validated — NEVER innerText!)
    clip = _read_clipboard()
    if clip:
        ok, reason = is_valid_markdown(clip, require_latex=require_latex)
        if ok:
            return clip.strip() + "\n"

    raise RuntimeError(
        "Failed to capture verbatim Markdown from 'Copy as markdown' button "
        "(refusing to fall back to broken plain-text innerText)."
    )


def _dismiss_drive_modal(session: str, snap: str) -> str:
    """Dismisses AI Studio's 'Save your conversations in Google Drive' modal if open."""
    dismiss_ref = _find_ref(snap, r'- button "Cancel and use Temporary chat" \[ref=(e\d+)\]')
    if dismiss_ref:
        _ab(session, "click", dismiss_ref, timeout=15)
        time.sleep(0.8)
        return _snapshot(session)
    return snap


def _attach_youtube_and_run(session: str, url: str, prompt: str) -> None:
    # 1. Start fresh chat (dismiss Drive modal if present, fallback to direct URL navigation)
    snap = _dismiss_drive_modal(session, _snapshot(session))
    new_chat = _find_ref(snap, r'- button "New chat" \[ref=(e\d+)\]')
    if new_chat:
        _ab(session, "click", new_chat, timeout=30)
        time.sleep(2.0)
        snap = _dismiss_drive_modal(session, _snapshot(session))

    # 1b. Set Thinking Level to Medium (balanced speed & completeness for long videos)
    _ab(
        session,
        "eval",
        '(() => { const sel = document.querySelector(\'mat-select[aria-label="Thinking Level"]\'); if (!sel || /medium/i.test(sel.textContent || "")) return "ok"; sel.click(); return new Promise(r => setTimeout(() => { const opt = Array.from(document.querySelectorAll("mat-option")).find(o => /^\\s*Medium\\s*$/i.test(o.textContent || "")); if (opt) opt.click(); r(opt ? "set_medium" : "no_opt"); }, 350)); })()',
        timeout=15,
    )
    time.sleep(0.3)

    # 2. Insert -> YouTube Video (with reload fallback if Insert button missing)
    ins_ref = _find_ref(snap, r'- button "Insert images, videos, audio, or files" \[expanded=false, ref=(e\d+)\]')
    if not ins_ref:
        _ab(session, "open", AI_STUDIO_NEW_CHAT_URL, timeout=30)
        time.sleep(3.5)
        snap = _dismiss_drive_modal(session, _snapshot(session))
        ins_ref = _find_ref(snap, r'- button "Insert images, videos, audio, or files" \[expanded=false, ref=(e\d+)\]')
    if not ins_ref:
        raise RuntimeError("Could not locate Insert media button.")
    yt_ref = None
    for attempt_m in range(3):
        if attempt_m == 1:
            _ab(session, "open", AI_STUDIO_NEW_CHAT_URL, timeout=30)
            time.sleep(3.5)
            snap = _dismiss_drive_modal(session, _snapshot(session))
            ins_ref = _find_ref(snap, r'- button "Insert images, videos, audio, or files" \[expanded=false, ref=(e\d+)\]') or ins_ref
        # Direct JS click avoids Angular tooltip overlay intercepting agent-browser pointer click
        _ab(session, "eval", '(() => { const b = document.querySelector(\'button[aria-label*="Insert"]\'); if (b) b.click(); return !!b; })()', timeout=15)
        time.sleep(1.0)
        menu_snap = _dismiss_drive_modal(session, _snapshot(session))
        yt_ref = _find_ref(menu_snap, r'- menuitem "YouTube Video" \[ref=(e\d+)\]')
        if yt_ref:
            break
    if not yt_ref:
        raise RuntimeError("Could not locate YouTube Video menu item.")
    _ab(session, "eval", '(() => { const items = Array.from(document.querySelectorAll("[role=menuitem]")); const yt = items.find(e => /YouTube Video/i.test(e.textContent || "")); if (yt) yt.click(); return !!yt; })()', timeout=15)
    time.sleep(1.5)

    # 3. Fill URL & Save (wait up to 5s for dialog)
    url_ref = None
    for _ in range(4):
        dlg_snap = _snapshot(session)
        url_ref = _find_ref(dlg_snap, r'- textbox "YouTube URL" \[ref=(e\d+)\]')
        if url_ref:
            break
        time.sleep(1.0)
    if not url_ref:
        raise RuntimeError("Could not locate YouTube URL input.")
    _ab(session, "fill", url_ref, url, timeout=30)
    time.sleep(2.5)  # allow embed preview & Save button to enable
    dlg_snap = _snapshot(session)
    save_ref = _find_ref(dlg_snap, r'- button "Save" \[ref=(e\d+)\]')
    if not save_ref:
        raise RuntimeError("Could not locate enabled Save button in YouTube dialog.")
    _ab(session, "eval", '(() => { const b = Array.from(document.querySelectorAll("[role=dialog] button, .cdk-overlay-pane button")).find(e => e.textContent.trim() === "Save" && !e.disabled); if (b) b.click(); return !!b; })()', timeout=15)
    time.sleep(2.0)

    # 4. Fresh snapshot, wait for prompt textbox, fill prompt, click Run
    box_ref = None
    snap = ""
    for _ in range(5):
        snap = _dismiss_drive_modal(session, _snapshot(session))
        box_ref = _find_ref(snap, r'- textbox "Enter a prompt" \[ref=(e\d+)\]')
        if box_ref:
            break
        time.sleep(1.0)
    if not box_ref:
        raise RuntimeError("Could not locate prompt textbox.")
    _ab(session, "fill", box_ref, prompt, timeout=30)
    time.sleep(0.6)
    snap = _snapshot(session)
    run_ref = _find_ref(snap, r'- button "Run Ctrl" \[ref=(e\d+)\]')
    if not run_ref:
        raise RuntimeError("Could not locate enabled Run button.")
    _ab(session, "eval", '(() => { const b = Array.from(document.querySelectorAll("button")).find(e => /^Run(\\s|$)/.test((e.innerText || "").trim()) && !e.disabled); if (b) b.click(); return !!b; })()', timeout=15)
    time.sleep(2.5)
    # Fallback: if composer still holds the prompt / Stop hasn't appeared, submit via Control+Enter
    check_snap = _snapshot(session)
    if 'button "Stop' not in check_snap and "Extract the FULL, COMPLETE, EXHAUSTIVE" in check_snap:
        box_ref2 = _find_ref(check_snap, r'- textbox "Enter a prompt" \[ref=(e\d+)\]')
        if box_ref2:
            _ab(session, "click", box_ref2, timeout=15)
            time.sleep(0.3)
        _ab(session, "press", "Control+Enter", timeout=15)
        time.sleep(2.0)


def _read_cdp_version_ws(debug_port: int = DEFAULT_DEBUG_PORT) -> Optional[str]:
    """Queries Chrome's HTTP CDP endpoint (preferred for dedicated --user-data-dir profile)."""
    url = f"http://127.0.0.1:{int(debug_port)}/json/version"
    try:
        with urllib.request.urlopen(url, timeout=1.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        ws = (data.get("webSocketDebuggerUrl") or "").strip()
        return ws if ws.startswith("ws://") else None
    except Exception:
        return None


def _read_live_chrome_ws(
    port_file: str = DEFAULT_DEVTOOLS_PORT_FILE,
    debug_port: int = DEFAULT_DEBUG_PORT,
    profile_dir: str = DEFAULT_AUTOMATION_PROFILE_DIR,
) -> Optional[str]:
    """Returns a live ws:// CDP URL from dedicated port /json/version or DevToolsActivePort."""
    ws_cdp = _read_cdp_version_ws(debug_port)
    if ws_cdp:
        return ws_cdp

    candidates = [os.path.join(profile_dir, "DevToolsActivePort"), port_file]
    for pf in candidates:
        if not pf or not os.path.exists(pf):
            continue
        try:
            with open(pf, "r", encoding="utf-8") as f:
                lines = [ln.strip() for ln in f.read().splitlines() if ln.strip()]
            if len(lines) < 2:
                continue
            port = int(lines[0])
            ws_path = lines[1] if lines[1].startswith("/") else f"/{lines[1]}"
        except Exception:
            continue

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(1.5)
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                return f"ws://127.0.0.1:{port}{ws_path}"
    return None


def _session_has_aistudio_tab(session: str) -> bool:
    p = _ab(session, "tab", "list", timeout=15)
    return p.returncode == 0 and "aistudio.google.com" in (p.stdout or "")


def ensure_chrome_connected(
    session: str,
    *,
    auto_connect: bool = True,
    launch_chrome: bool = False,
    launch_wait: int = 25,
    port_file: str = DEFAULT_DEVTOOLS_PORT_FILE,
    profile_dir: str = DEFAULT_AUTOMATION_PROFILE_DIR,
    debug_port: int = DEFAULT_DEBUG_PORT,
) -> Dict[str, Any]:
    """Verifies agent-browser is attached to live Chrome on AI Studio; launches dedicated profile if requested."""
    if _session_has_aistudio_tab(session):
        return {"ok": True, "mode": "already_connected"}

    ws_url = _read_live_chrome_ws(port_file=port_file, debug_port=debug_port, profile_dir=profile_dir)
    launched = False
    if not ws_url and launch_chrome:
        chrome_bin = shutil.which("google-chrome") or shutil.which("google-chrome-stable")
        if not chrome_bin:
            return {"ok": False, "error": "google-chrome binary not found on PATH."}
        os.makedirs(profile_dir, exist_ok=True)
        subprocess.Popen(
            [
                chrome_bin,
                f"--user-data-dir={profile_dir}",
                f"--remote-debugging-port={int(debug_port)}",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-backgrounding-occluded-windows",
                "--disable-renderer-backgrounding",
                "--disable-background-timer-throttling",
                AI_STUDIO_NEW_CHAT_URL,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        launched = True
        deadline = time.time() + max(5, launch_wait)
        while time.time() < deadline:
            ws_url = _read_live_chrome_ws(port_file=port_file, debug_port=debug_port, profile_dir=profile_dir)
            if ws_url:
                break
            time.sleep(1.0)

    if not ws_url:
        return {
            "ok": False,
            "error": (
                f"No live Chrome CDP endpoint on port {int(debug_port)} or DevToolsActivePort. "
                f"Run with --launch-chrome to start the dedicated automation profile ({profile_dir}) "
                "and sign into Google AI Studio once."
            ),
        }

    if not auto_connect:
        return {
            "ok": True,
            "mode": "ready_to_connect",
            "ws_url": ws_url,
            "profile_dir": profile_dir,
            "debug_port": int(debug_port),
            "launched": launched,
        }

    conn = _ab(session, "connect", ws_url, timeout=20)
    if conn.returncode != 0:
        return {"ok": False, "error": f"agent-browser connect failed: {(conn.stderr or conn.stdout).strip()}"}
    return {
        "ok": True,
        "mode": "connected",
        "ws_url": ws_url,
        "profile_dir": profile_dir,
        "debug_port": int(debug_port),
        "launched": launched,
    }


def _save_playlist(path: str, playlist: Dict[str, Any]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(playlist, f, indent=2, ensure_ascii=False)


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract YouTube playlist via agent-browser + Google AI Studio")
    parser.add_argument("--session", default="aistudio")
    parser.add_argument("--playlist", default=DEFAULT_PLAYLIST)
    parser.add_argument("--outdir", default=DEFAULT_OUTDIR)
    parser.add_argument("--indices", default="", help="Comma-separated indices to run (default: all pending)")
    parser.add_argument("--collect-current", type=int, default=0, help="Collect currently running/finished turn for video index first")
    parser.add_argument("--max-wait", type=int, default=420)
    parser.add_argument("--auto-connect", action=argparse.BooleanOptionalAction, default=True, help="Auto-connect agent-browser to live Chrome CDP endpoint")
    parser.add_argument("--launch-chrome", action="store_true", help="Launch dedicated automation Chrome profile with --remote-debugging-port if not running")
    parser.add_argument("--profile-dir", default=DEFAULT_AUTOMATION_PROFILE_DIR, help="Dedicated Chrome --user-data-dir for automation (default: ~/.config/boardstudy-chrome)")
    parser.add_argument("--debug-port", type=int, default=DEFAULT_DEBUG_PORT, help="CDP remote debugging port for dedicated profile (default: 9222)")
    parser.add_argument("--launch-wait", type=int, default=25, help="Seconds to wait for Chrome CDP endpoint after launching")
    parser.add_argument("--check-chrome", action="store_true", help="Only run Chrome/agent-browser pre-flight check and exit")
    args = parser.parse_args()

    conn = ensure_chrome_connected(
        args.session,
        auto_connect=args.auto_connect and not args.check_chrome,
        launch_chrome=args.launch_chrome,
        launch_wait=args.launch_wait,
        profile_dir=os.path.expanduser(args.profile_dir),
        debug_port=args.debug_port,
    )
    if args.check_chrome:
        print(json.dumps(conn, indent=2))
        sys.exit(0 if conn["ok"] else 1)
    if not conn["ok"]:
        print(f"✗ Chrome pre-flight failed: {conn['error']}", file=sys.stderr)
        sys.exit(2)
    if conn["mode"] == "connected":
        print(f"✓ Connected agent-browser session '{args.session}' -> {conn['ws_url']}")

    os.makedirs(args.outdir, exist_ok=True)
    with open(args.playlist, "r", encoding="utf-8") as f:
        playlist = json.load(f)

    videos: List[Dict[str, Any]] = playlist["videos"]
    wanted_indices = {int(x.strip()) for x in args.indices.split(",") if x.strip()} if args.indices else None

    if args.collect_current:
        target = next((v for v in videos if v["index"] == args.collect_current), None)
        if not target:
            print(f"Video index {args.collect_current} not found.", file=sys.stderr)
            sys.exit(2)
        print(f"▶ Collecting current turn for #{target['index']} ({target['id']}): {target['title']}")
        res = _wait_for_generation(args.session, max_wait=args.max_wait)
        if not res["ok"]:
            print(f"✗ Failed: {res['error']} ({res['elapsed']}s)")
            sys.exit(1)
        md = _copy_markdown_from_last_turn(args.session, res["snapshot"])
        if len(md) < 500:
            print(f"✗ Extracted content too short ({len(md)} chars). Aborting save.")
            sys.exit(1)
        out_path = os.path.join(args.outdir, f"{target['id']}_{_slugify(target['title'])}.md")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(md)
        target["status"] = "done"
        target["markdown"] = os.path.relpath(out_path, _ROOT_DIR)
        _save_playlist(args.playlist, playlist)
        print(f"✓ Saved #{target['index']} ({len(md)} chars, {res['elapsed']}s) -> {target['markdown']}")
        if wanted_indices == {args.collect_current}:
            return

    for v in videos:
        idx = v["index"]
        if v.get("status") == "done":
            continue
        if wanted_indices and idx not in wanted_indices:
            continue

        vid = v["id"]
        url = v["url"]
        default_grade = playlist.get("grade") or (
            "Class 12" if "12" in (v.get("title", "") + " " + playlist.get("playlist_title", "")) else "Class 10"
        )
        default_subj = playlist.get("subject") or "Mathematics"
        grade, subj, ch = CHAPTER_HINTS.get(
            vid,
            (v.get("grade", default_grade), v.get("subject", default_subj), v["title"].split("|")[0].strip()),
        )
        lang = v.get("lang") or playlist.get("lang") or "en"
        prompt = build_youtube_markdown_prompt(url, grade=grade, subject=subj, chapter=ch, lang=lang)

        print(f"\n=== Video #{idx}/{len(videos)} ({vid}): {v['title']} ===")
        md = ""
        elapsed = 0
        for attempt in (1, 2):
            eff_prompt = prompt if attempt == 1 else (
                f"{prompt}\n\nIMPORTANT: Paraphrase all question statements and explanations in crisp original wording "
                "(do NOT quote textbook sentences verbatim) so the full response completes cleanly."
            )
            _attach_youtube_and_run(args.session, url, eff_prompt)
            res = _wait_for_generation(args.session, max_wait=args.max_wait)
            elapsed = res.get("elapsed", 0)
            if not res["ok"]:
                print(f"  ! Attempt {attempt} failed: {res['error']} ({elapsed}s)")
                continue
            try:
                md = _copy_markdown_from_last_turn(args.session, res["snapshot"])
            except RuntimeError as exc:
                print(f"  ! Attempt {attempt} copy/validation failed: {exc} ({elapsed}s)")
                md = ""
                continue
            if len(md) >= 500:
                break
            print(f"  ! Attempt {attempt} returned too little content ({len(md)} chars); retrying...")

        if len(md) < 500:
            print(f"✗ Video #{idx} failed after 2 attempts ({len(md)} chars). Stopping.")
            sys.exit(1)

        out_path = os.path.join(args.outdir, f"{vid}_{_slugify(v['title'])}.md")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(md)
        v["status"] = "done"
        v["markdown"] = os.path.relpath(out_path, _ROOT_DIR)
        _save_playlist(args.playlist, playlist)
        print(f"✓ Saved #{idx} ({len(md)} chars, {elapsed}s) -> {v['markdown']}")
        time.sleep(2.0)

    print("\n🎉 ALL REQUESTED VIDEOS COMPLETED!")


if __name__ == "__main__":
    main()
