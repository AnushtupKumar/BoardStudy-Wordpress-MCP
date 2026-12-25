#!/usr/bin/env python3
"""
BoardStudy Promo Video Generator (v4 - Motivational Anthem Music, Feature Trust Badges, Zero Page Numbers)
Creates engaging, high-CTR scrolling-PDF promotional videos:
1. 'ads'     (9:16 Vertical, 1080x1920, ~21s) - Reels/Shorts/Meta Ad with urgent hook,
   smooth vertical PDF scroll, rotating trust/feature badges, animated CTA button, and motivational music.
2. 'youtube' (16:9 Horizontal, 1920x1080, ~26s) - Short YouTube showcase scrolling briskly
   through all content pages with rotating feature highlights, formula sidebar, and animated CTA.
"""

import os
import math
import time
import wave
import shutil
import asyncio
import argparse
import subprocess
import tempfile
from typing import List, Dict, Any, Tuple

import numpy as np
import pymupdf
from PIL import Image, ImageDraw, ImageFont

# -------------------------------------------------------------
# 1. TYPOGRAPHY & COLOR PALETTES
# -------------------------------------------------------------
FONT_BLACK = "/usr/share/fonts/noto/NotoSans-Black.ttf"
FONT_BOLD = "/usr/share/fonts/noto/NotoSans-Bold.ttf"
FONT_MEDIUM = "/usr/share/fonts/noto/NotoSans-Medium.ttf"

SUBJECT_PALETTES = {
    "physics": ((14, 165, 233), (59, 130, 246)),       # Sky Cyan + Royal Blue
    "chemistry": ((168, 85, 247), (99, 102, 241)),     # Royal Violet + Indigo
    "maths": ((239, 68, 68), (249, 115, 22)),          # Coral Red + Orange
    "mathematics": ((239, 68, 68), (249, 115, 22)),
    "biology": ((16, 185, 129), (13, 148, 136)),       # Emerald + Teal
    "default": ((99, 102, 241), (59, 130, 246)),       # Indigo + Blue
}

def get_palette(subject: str) -> Tuple[Tuple[int, int, int], Tuple[int, int, int]]:
    s = subject.lower()
    for k, v in SUBJECT_PALETTES.items():
        if k in s:
            return v
    return SUBJECT_PALETTES["default"]

def get_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()

# -------------------------------------------------------------
# 2. MOTIVATIONAL ANTHEM MUSIC + TRANSITION WHOOSH/CHIME SFX
# -------------------------------------------------------------
def synthesize_motivational_music(
    output_wav: str,
    duration_sec: float,
    intro_end: float = 2.6,
    cta_start: float = 17.5,
    transition_times: List[float] = None
):
    """
    Synthesizes an uplifting, motivational 112 BPM cinematic-study anthem:
    - Intro (0 -> intro_end): Warm synth pad + noise riser sweep into beat drop
    - Main Scroll: Uplifting C -> G -> Am -> F / F -> G -> Em -> Am progressions,
      driving 8th-note piano/synth pulse, bright melody arp, punchy kick + clap + hats
    - Transitions: Soft whoosh + bell chime at every section/feature change
    - CTA / Outro: Resolving anthem chord + clean fade
    """
    sr = 44100
    n_samples = int(sr * duration_sec)
    audio_l = np.zeros(n_samples, dtype=np.float64)
    audio_r = np.zeros(n_samples, dtype=np.float64)

    bpm = 112
    beat_dur = 60.0 / bpm
    bar_dur = beat_dur * 4.0

    # Uplifting motivational progressions (C major / A minor anthem)
    prog_a = [
        [261.63, 329.63, 392.00, 523.25],  # C
        [196.00, 246.94, 293.66, 392.00],  # G
        [220.00, 261.63, 329.63, 440.00],  # Am
        [174.61, 220.00, 261.63, 349.23],  # F
    ]
    prog_b = [
        [174.61, 220.00, 261.63, 349.23],  # F
        [196.00, 246.94, 293.66, 392.00],  # G
        [164.81, 196.00, 246.94, 329.63],  # Em
        [220.00, 261.63, 329.63, 440.00],  # Am
    ]

    # 1. Intro Pad & Riser Sweep
    intro_n = min(int(intro_end * sr), n_samples)
    if intro_n > 0:
        it = np.linspace(0, intro_end, intro_n, endpoint=False)
        rng_i = np.random.default_rng(11)
        riser = np.diff(rng_i.normal(0, 1, intro_n), prepend=0) * ((it / intro_end) ** 2.4) * 0.06
        pad = (np.sin(2 * np.pi * 261.63 * it) + 0.6 * np.sin(2 * np.pi * 392.00 * it)) * (0.25 + 0.75 * (it / intro_end)) * 0.14
        audio_l[:intro_n] += pad + riser
        audio_r[:intro_n] += pad - riser * 0.7

    # 2. Driving Motivational Chords, 8th-Note Pulse & Arp
    total_bars = int(math.ceil(duration_sec / bar_dur))
    for bar_idx in range(total_bars):
        start_t = bar_idx * bar_dur
        end_t = min((bar_idx + 1) * bar_dur, duration_sec)
        if end_t <= intro_end * 0.85:
            continue
        s_idx = int(max(start_t, intro_end * 0.85) * sr)
        e_idx = int(end_t * sr)
        if e_idx <= s_idx:
            continue

        prog = prog_a if ((bar_idx // 4) % 2 == 0) else prog_b
        chord = prog[bar_idx % 4]
        in_cta = start_t >= cta_start

        seg_len = e_idx - s_idx
        seg_t = np.linspace(0, seg_len / sr, seg_len, endpoint=False)
        env = np.minimum(seg_t / 0.04, 1.0) * np.exp(-seg_t * (0.35 if in_cta else 0.45))

        # Lush supersaw-style warm pad (odd+even gentle harmonics)
        pad_sig = np.zeros(seg_len)
        for freq in chord[:3]:
            pad_sig += (np.sin(2 * np.pi * freq * seg_t) + 0.22 * np.sin(2 * np.pi * freq * 2 * seg_t)) * 0.11

        audio_l[s_idx:e_idx] += pad_sig * env * (1.0 + 0.07 * np.sin(2 * np.pi * 0.8 * seg_t))
        audio_r[s_idx:e_idx] += pad_sig * env * (1.0 - 0.07 * np.sin(2 * np.pi * 0.8 * seg_t))

        # Driving Bass + 8th-note Motivational Piano/Pluck Pulse
        if not in_cta:
            root = chord[0] / 2.0
            bass = np.sin(2 * np.pi * root * seg_t) * np.exp(-seg_t * 0.7) * np.minimum(seg_t / 0.02, 1.0) * 0.24
            audio_l[s_idx:e_idx] += bass
            audio_r[s_idx:e_idx] += bass

            eighth = beat_dur * 0.5
            n_eighths = int(seg_len / (eighth * sr))
            for ei in range(n_eighths):
                p_start = int(ei * eighth * sr)
                p_len = min(int(0.24 * sr), seg_len - p_start)
                if p_len <= 0:
                    continue
                pt = np.linspace(0, p_len / sr, p_len, endpoint=False)
                # Energetic upward arpeggio pattern
                arp_f = chord[(ei % 4)] * (2.0 if ei % 2 == 1 else 1.0)
                pluck = (np.sin(2 * np.pi * arp_f * pt) + 0.25 * np.sin(2 * np.pi * arp_f * 2 * pt)) * np.exp(-pt * 11.0) * np.minimum(pt / 0.005, 1.0) * 0.09
                pan = 0.65 if ei % 2 == 0 else 0.35
                audio_l[s_idx + p_start:s_idx + p_start + p_len] += pluck * pan
                audio_r[s_idx + p_start:s_idx + p_start + p_len] += pluck * (1.0 - pan)

    # 3. Energetic Kick, Clap & Hi-Hats
    rng = np.random.default_rng(202)
    total_beats = int(math.ceil(duration_sec / beat_dur))
    for b in range(total_beats):
        bt = b * beat_dur
        if bt < intro_end or bt >= cta_start:
            continue
        s_idx = int(bt * sr)
        if s_idx >= n_samples:
            break

        # Four-on-the-floor motivational kick
        k_len = min(int(0.16 * sr), n_samples - s_idx)
        kt = np.linspace(0, k_len / sr, k_len, endpoint=False)
        freq_sw = 125.0 * np.exp(-kt * 30.0) + 50.0
        kick = np.sin(2 * np.pi * np.cumsum(freq_sw) / sr) * np.exp(-kt * 16.0) * 0.26
        audio_l[s_idx:s_idx + k_len] += kick
        audio_r[s_idx:s_idx + k_len] += kick

        # Crisp clap on beats 1 and 3
        if b % 2 == 1:
            c_len = min(int(0.10 * sr), n_samples - s_idx)
            ct = np.linspace(0, c_len / sr, c_len, endpoint=False)
            clap = np.diff(rng.normal(0, 1, c_len), prepend=0) * np.exp(-ct * 28.0) * 0.065
            audio_l[s_idx:s_idx + c_len] += clap
            audio_r[s_idx:s_idx + c_len] += clap

        # Crisp off-beat hi-hat
        h_idx = int((bt + beat_dur * 0.5) * sr)
        if h_idx < n_samples:
            h_len = min(int(0.04 * sr), n_samples - h_idx)
            ht = np.linspace(0, h_len / sr, h_len, endpoint=False)
            hat = np.diff(rng.normal(0, 1, h_len), prepend=0) * np.exp(-ht * 65.0) * 0.035
            audio_l[h_idx:h_idx + h_len] += hat
            audio_r[h_idx:h_idx + h_len] += hat

    # 4. Transition Whoosh + Uplifting Chimes at Section & Feature Changes
    cues = [intro_end, cta_start] + (transition_times or [])
    for ci, cue_t in enumerate(cues):
        c_idx = int(cue_t * sr)
        if 0 <= c_idx < n_samples:
            # Bright bell chime
            c_len = min(int(0.65 * sr), n_samples - c_idx)
            ct = np.linspace(0, c_len / sr, c_len, endpoint=False)
            freq = 659.25 if ci % 2 == 0 else 783.99
            chime = (np.sin(2 * np.pi * freq * ct) + 0.35 * np.sin(2 * np.pi * freq * 1.5 * ct)) * np.exp(-ct * 5.5) * 0.11
            audio_l[c_idx:c_idx + c_len] += chime
            audio_r[c_idx:c_idx + c_len] += chime

            # Soft air whoosh just before cue
            w_start = max(0, c_idx - int(0.25 * sr))
            w_len = min(int(0.35 * sr), n_samples - w_start)
            if w_len > 10:
                wt = np.linspace(-1, 1, w_len)
                whoosh = np.diff(rng.normal(0, 1, w_len), prepend=0) * np.exp(-wt**2 * 4.0) * 0.035
                audio_l[w_start:w_start + w_len] += whoosh
                audio_r[w_start:w_start + w_len] += whoosh

    fi = min(int(0.3 * sr), n_samples)
    fo = min(int(1.2 * sr), n_samples)
    audio_l[:fi] *= np.linspace(0, 1, fi)
    audio_r[:fi] *= np.linspace(0, 1, fi)
    audio_l[-fo:] *= np.linspace(1, 0, fo)
    audio_r[-fo:] *= np.linspace(1, 0, fo)

    peak = max(np.max(np.abs(audio_l)), np.max(np.abs(audio_r)), 1e-6)
    scale = 0.80 / peak
    stereo = np.stack([audio_l * scale, audio_r * scale], axis=1)
    pcm = (np.clip(stereo, -1.0, 1.0) * 32767).astype(np.int16)

    with wave.open(output_wav, "w") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())

# -------------------------------------------------------------
# 3. ZERO-OVERLAP SEQUENTIAL TTS WITH PHONETIC PRONUNCIATION
# -------------------------------------------------------------
async def _tts_segment_async(spoken_text: str, voice: str, out_mp3: str) -> float:
    import edge_tts
    comm = edge_tts.Communicate(spoken_text, voice, rate="+2%")
    await comm.save(out_mp3)
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", out_mp3],
        capture_output=True, text=True
    )
    return float(res.stdout.strip() or 3.0)

def generate_sequential_voiceover(
    cues: List[Dict[str, Any]],
    work_dir: str,
    voice: str = "en-US-AvaMultilingualNeural"
) -> Tuple[List[Dict[str, Any]], float]:
    """
    Generates TTS clips and schedules them strictly sequentially so they NEVER overlap.
    """
    results = []
    cursor_t = 0.15
    for i, cue in enumerate(cues):
        mp3_path = os.path.join(work_dir, f"cue_{i+1}.mp3")
        dur = None
        for attempt in range(4):
            try:
                dur = asyncio.run(_tts_segment_async(cue["spoken"], voice, mp3_path))
                break
            except Exception as e:
                if attempt < 3:
                    time.sleep(1.5 * (attempt + 1))
                else:
                    print(f"⚠ TTS failed for cue {i+1}: {e}")
        if dur is not None:
            start_t = max(cue.get("min_start", 0.0), cursor_t)
            end_t = start_t + dur
            results.append({
                "mp3": mp3_path,
                "start": round(start_t, 3),
                "end": round(end_t, 3),
                "duration": round(dur, 3),
                "caption": cue["caption"]
            })
            cursor_t = end_t + cue.get("gap_after", 0.35)
        time.sleep(0.35)

    return results, cursor_t

# -------------------------------------------------------------
# 4. PDF EXTRACTION (NO PAGE NUMBERS EXPOSED)
# -------------------------------------------------------------
def extract_pdf_pages(pdf_path: str, target_width: int, all_pages: bool = True, max_pages: int = 8) -> List[Image.Image]:
    doc = pymupdf.open(pdf_path)
    total = len(doc)

    start_idx = 0
    end_idx = total - 1
    if total > 3:
        first_txt = doc[0].get_text().lower()
        if "topper" in first_txt or "trusted by" in first_txt or "exam ki tayari" in first_txt:
            start_idx = 1
        last_txt = doc[-1].get_text().lower()
        if "topper" in last_txt or "trusted by" in last_txt or "exam ki tayari" in last_txt:
            end_idx = total - 2

    indices = list(range(start_idx, end_idx + 1))
    if not all_pages and len(indices) > max_pages:
        step = (len(indices) - 1) / (max_pages - 1)
        indices = [indices[int(round(i * step))] for i in range(max_pages)]

    pages = []
    for idx in indices:
        pix = doc[idx].get_pixmap(matrix=pymupdf.Matrix(1.4, 1.4), alpha=False)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        new_h = int(target_width * (img.height / img.width))
        img = img.resize((target_width, new_h), Image.Resampling.LANCZOS)

        rounded = Image.new("RGBA", (target_width, new_h), (0, 0, 0, 0))
        mask = Image.new("L", (target_width, new_h), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, target_width, new_h), radius=18, fill=255)
        rounded.paste(img.convert("RGBA"), (0, 0), mask)
        pages.append(rounded)

    return pages

# -------------------------------------------------------------
# 5. STUDIO BACKDROP, FEATURE BADGES & SCROLL COMPOSITOR
# -------------------------------------------------------------
def create_studio_backdrop(w: int, h: int, c1: Tuple[int, int, int], c2: Tuple[int, int, int]) -> Image.Image:
    y_grid, x_grid = np.mgrid[0:h, 0:w].astype(np.float32)
    base = np.zeros((h, w, 3), dtype=np.float32)
    base[:, :, 0] = 10
    base[:, :, 1] = 14
    base[:, :, 2] = 22

    dx1 = (x_grid - w * 0.22) / (w * 0.55)
    dy1 = (y_grid - h * 0.20) / (h * 0.40)
    g1 = np.exp(-(dx1**2 + dy1**2) * 1.8) * 0.28

    dx2 = (x_grid - w * 0.80) / (w * 0.55)
    dy2 = (y_grid - h * 0.78) / (h * 0.40)
    g2 = np.exp(-(dx2**2 + dy2**2) * 1.8) * 0.24

    for ch in range(3):
        base[:, :, ch] += g1 * c1[ch] + g2 * c2[ch]

    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")

def draw_caption_pill(canvas: Image.Image, text: str, w: int, y_center: int, c1: Tuple[int, int, int], font_size: int = 34):
    if not text:
        return
    draw = ImageDraw.Draw(canvas)
    fnt = get_font(FONT_BOLD, font_size)
    words = text.split()
    lines = []
    curr = ""
    max_w = int(w * 0.84)
    for word in words:
        test = (curr + " " + word).strip()
        if draw.textbbox((0, 0), test, font=fnt)[2] <= max_w:
            curr = test
        else:
            if curr:
                lines.append(curr)
            curr = word
    if curr:
        lines.append(curr)

    line_h = font_size + 12
    total_h = len(lines) * line_h + 24
    max_lw = max(draw.textbbox((0, 0), ln, font=fnt)[2] for ln in lines)
    box_w = max_lw + 60
    x1 = (w - box_w) // 2
    y1 = y_center - total_h // 2

    draw.rounded_rectangle((x1, y1, x1 + box_w, y1 + total_h), radius=22, fill=(10, 14, 22, 232), outline=(*c1, 220), width=2)
    cy = y1 + 12
    for ln in lines:
        lw = draw.textbbox((0, 0), ln, font=fnt)[2]
        draw.text((w // 2 - lw // 2, cy), ln, font=fnt, fill=(255, 255, 255, 255))
        cy += line_h

def build_scrolling_video(
    pdf_path: str,
    output_mp4: str,
    mode: str = "ads",
    creative: str = "default",
    grade: str = "Class 11",
    subject: str = "Chemistry",
    chapter: str = "Thermodynamics",
    voice: str = "en-US-AvaMultilingualNeural"
) -> Dict[str, Any]:
    """
    Renders short, high-converting scrolling PDF videos without exposing page numbers:
    - 'ads'     (9:16 Vertical, ~24s) with creative options:
                'default', 'tablet-mockup', 'exam-alert', 'kinetic-split'
    - 'youtube' (16:9 Horizontal, ~27s, scrolls all content pages briskly)
    """
    is_yt = (mode == "youtube")
    w, h = (1920, 1080) if is_yt else (1080, 1920)
    fps = 30
    c1, c2 = get_palette(subject)
    if creative == "exam-alert" and not is_yt:
        c1, c2 = ((239, 68, 68), (245, 158, 11))  # Urgent Crimson + Gold

    work_dir = tempfile.mkdtemp(prefix=f"bs_{mode}_{creative}_")
    os.makedirs(os.path.dirname(os.path.abspath(output_mp4)), exist_ok=True)

    # 1. Extract PDF pages
    page_w = 880 if is_yt else (780 if creative == "tablet-mockup" else (800 if creative == "kinetic-split" else 860))
    pages = extract_pdf_pages(
        pdf_path,
        target_width=page_w,
        all_pages=is_yt,
        max_pages=8
    )
    gap = 32
    page_offsets = []
    curr_y = 0
    for p in pages:
        page_offsets.append((curr_y, curr_y + p.height))
        curr_y += p.height + gap
    total_strip_h = curr_y - gap

    # 2. High-Trust Feature Script (NO page counts, phonetic-safe acronyms)
    if not is_yt:
        if creative == "tablet-mockup":
            cues_spec = [
                {
                    "min_start": 0.10,
                    "gap_after": 0.30,
                    "spoken": f"Point of view: you found the topper's iPad notes for {chapter} right before exams!",
                    "caption": f"POV: Topper's iPad Notes for {chapter}"
                },
                {
                    "min_start": 4.4,
                    "gap_after": 0.35,
                    "spoken": "Clean handwriting, color-coded formulas, and every N C E R T diagram ready to revise.",
                    "caption": "Color-Coded Formulas & Neat NCERT Diagrams"
                },
                {
                    "min_start": 10.0,
                    "gap_after": 0.35,
                    "spoken": "No more messy notebooks! Revise the entire chapter in just ten minutes.",
                    "caption": "No Messy Notebooks • 10-Min Quick Revision"
                },
                {
                    "min_start": 15.6,
                    "gap_after": 0.30,
                    "spoken": "Download these exact notes free right now! Tap the link on Board Study dot in.",
                    "caption": "Download These Notes FREE -> BoardStudy.in"
                }
            ]
        elif creative == "exam-alert":
            cues_spec = [
                {
                    "min_start": 0.10,
                    "gap_after": 0.30,
                    "spoken": f"Warning! Ninety percent of students lose four marks in {chapter} because of weak revision.",
                    "caption": f"90% Students Lose 4 Marks in {chapter}!"
                },
                {
                    "min_start": 4.6,
                    "gap_after": 0.35,
                    "spoken": "These topper handwritten notes highlight every exam trap, derivation, and shortcut.",
                    "caption": "Every Exam Trap, Derivation & Shortcut Solved"
                },
                {
                    "min_start": 10.2,
                    "gap_after": 0.35,
                    "spoken": "Built for Board exams, J E E, and Neet! Used by ten thousand toppers.",
                    "caption": "Boards, JEE & NEET Ready • 10,000+ Toppers"
                },
                {
                    "min_start": 15.6,
                    "gap_after": 0.30,
                    "spoken": "Grab your free copy before exam week! Tap the link below on Board Study dot in.",
                    "caption": "Grab FREE Copy Before Exam Week -> BoardStudy.in"
                }
            ]
        elif creative == "kinetic-split":
            cues_spec = [
                {
                    "min_start": 0.10,
                    "gap_after": 0.30,
                    "spoken": f"Why read bulky textbooks when you can master {chapter} in ten minutes?",
                    "caption": f"Master {chapter} in 10 Mins (Skip Bulky Books!)"
                },
                {
                    "min_start": 4.4,
                    "gap_after": 0.35,
                    "spoken": "Scroll through verified topper notes with every four-mark formula ready on your phone.",
                    "caption": "Verified Topper Notes • 4-Mark Formulas Ready"
                },
                {
                    "min_start": 10.0,
                    "gap_after": 0.35,
                    "spoken": "Print-ready H D quality, covering N C E R T line by line for maximum marks.",
                    "caption": "Print-Ready HD PDF • 100% NCERT Line-by-Line"
                },
                {
                    "min_start": 15.6,
                    "gap_after": 0.30,
                    "spoken": "Unlock your free download today! Tap the link below on Board Study dot in.",
                    "caption": "Unlock FREE Download -> BoardStudy.in"
                }
            ]
        else:
            cues_spec = [
                {
                    "min_start": 0.10,
                    "gap_after": 0.30,
                    "spoken": f"Stop wasting hours on textbooks! Master {chapter} in ten minutes.",
                    "caption": f"Stop wasting hours! Master {chapter} in 10 mins"
                },
                {
                    "min_start": 4.2,
                    "gap_after": 0.35,
                    "spoken": "Get crystal clear topper handwritten notes with neat diagrams and shortcuts.",
                    "caption": "Topper Handwritten Notes • Diagrams & Shortcuts"
                },
                {
                    "min_start": 9.8,
                    "gap_after": 0.35,
                    "spoken": "Every N C E R T concept and four-mark exam formula is highlighted for you.",
                    "caption": "100% NCERT Covered • 4-Mark Formulas Highlighted"
                },
                {
                    "min_start": 15.6,
                    "gap_after": 0.30,
                    "spoken": "Trusted by ten thousand toppers! Tap the link below to download free on Board Study dot in.",
                    "caption": "Trusted by 10,000+ Toppers • Download Free -> BoardStudy.in"
                }
            ]
    else:
        cues_spec = [
            {
                "min_start": 0.15,
                "gap_after": 0.35,
                "spoken": f"Stop making messy notes! Master {grade} {subject} {chapter} with topper handwritten notes.",
                "caption": f"Master {grade} {subject}: {chapter} Topper Notes!"
            },
            {
                "min_start": 6.2,
                "gap_after": 0.40,
                "spoken": "Every N C E R T derivation, graph, and high-weightage exam formula is covered step by step.",
                "caption": "100% NCERT Derivations, Graphs & Exam Formulas"
            },
            {
                "min_start": 13.0,
                "gap_after": 0.40,
                "spoken": "Built for fast revision before Board exams, J E E, and competitive tests.",
                "caption": "Fast Last-Minute Revision • Boards & Entrance Ready"
            },
            {
                "min_start": 19.5,
                "gap_after": 0.30,
                "spoken": "Grab your free printable PDF now! Click the link in the description on Board Study dot in.",
                "caption": "Grab Your FREE Printable PDF -> Link in Description (BoardStudy.in)"
            }
        ]

    # 3. Sequential Voiceover (Zero Overlap)
    voice_cues, voice_end_t = generate_sequential_voiceover(cues_spec, work_dir, voice=voice)

    intro_dur = 2.6
    cta_dur = 4.2
    total_dur = max(21.5 if not is_yt else 25.5, voice_end_t + 1.0)
    scroll_dur = total_dur - intro_dur - cta_dur
    cta_start = intro_dur + scroll_dur

    # Feature badges that rotate during scroll (with synced transition chimes!)
    feature_badges = [
        ("100% NCERT LINE-BY-LINE COVERED", (16, 185, 129)),
        ("NEAT HANDWRITTEN DIAGRAMS & GRAPHS", (14, 165, 233)),
        ("4-MARK EXAM FORMULAS HIGHLIGHTED", (251, 191, 36)),
        ("TRUSTED BY 10,000+ TOPPER STUDENTS", (168, 85, 247)),
    ]
    feat_interval = scroll_dur / len(feature_badges)
    trans_times = [intro_dur + i * feat_interval for i in range(1, len(feature_badges))]

    # 4. Motivational Music + Transition Chimes/Whooshes
    bgm_wav = os.path.join(work_dir, "bgm.wav")
    synthesize_motivational_music(
        bgm_wav,
        duration_sec=total_dur + 0.5,
        intro_end=intro_dur,
        cta_start=cta_start,
        transition_times=trans_times
    )

    mixed_audio = os.path.join(work_dir, "mixed_audio.m4a")
    a_cmd = ["ffmpeg", "-y", "-i", bgm_wav]
    for vc in voice_cues:
        a_cmd.extend(["-i", vc["mp3"]])

    if voice_cues:
        a_filters = ["[0:a]volume=0.30[bgm]"]
        mix_inputs = ["[bgm]"]
        for idx, vc in enumerate(voice_cues, 1):
            delay_ms = int(vc["start"] * 1000)
            a_filters.append(f"[{idx}:a]adelay={delay_ms}|{delay_ms},volume=1.20[v{idx}]")
            mix_inputs.append(f"[v{idx}]")
        a_filters.append(f"{''.join(mix_inputs)}amix=inputs={len(mix_inputs)}:duration=first:normalize=0[aout]")
        a_cmd.extend(["-filter_complex", ";".join(a_filters), "-map", "[aout]", "-c:a", "aac", "-b:a", "192k", "-t", f"{total_dur:.2f}", mixed_audio])
    else:
        a_cmd.extend(["-c:a", "aac", "-b:a", "192k", "-t", f"{total_dur:.2f}", mixed_audio])

    subprocess.run(a_cmd, check=True, capture_output=True)

    # 5. Pre-render UI Layers
    base_bg = create_studio_backdrop(w, h, c1, c2)

    # Intro Hook Frame
    intro_frame = base_bg.copy()
    idraw = ImageDraw.Draw(intro_frame)
    if not is_yt:
        idraw.rounded_rectangle((85, 480, 995, 1340), radius=36, fill=(18, 25, 40, 240), outline=(*c1, 220), width=3)
        if creative == "tablet-mockup":
            pill_col, htxt, mid_h, sub_h = ((14, 165, 233, 255), "POV: TOPPER'S iPAD NOTES", "Color-Coded & Clean", "GoodNotes HD • 10-Min Revision")
        elif creative == "exam-alert":
            pill_col, htxt, mid_h, sub_h = ((239, 68, 68, 255), "90% LOSE 4 MARKS HERE!", "Avoid Common Exam Traps", "Solved Shortcuts & Derivations")
        elif creative == "kinetic-split":
            pill_col, htxt, mid_h, sub_h = ((245, 158, 11, 255), "SKIP BULKY TEXTBOOKS!", "Verified Topper Notes", "4-Mark Formulas & NCERT Line-by-Line")
        else:
            pill_col, htxt, mid_h, sub_h = ((239, 68, 68, 255), "STOP WASTING HOURS ON TEXTBOOKS!", "Master Everything in 10 Mins", "Topper Handwritten Notes • FREE PDF")

        idraw.rounded_rectangle((155, 540, 925, 615), radius=999, fill=pill_col)
        hf = get_font(FONT_BLACK, 31)
        idraw.text((w // 2 - idraw.textbbox((0, 0), htxt, font=hf)[2] // 2, 558), htxt, font=hf, fill=(255, 255, 255, 255))

        for txt, fnt, col, yy in [
            (f"{grade.upper()} {subject.upper()}", get_font(FONT_BOLD, 34), (*c1, 255), 665),
            (chapter, get_font(FONT_BLACK, 74), (255, 255, 255, 255), 735),
            (mid_h, get_font(FONT_BOLD, 44), (251, 191, 36, 255), 860),
            (sub_h, get_font(FONT_MEDIUM, 32), (203, 213, 225, 240), 955),
            ("Trusted by 10,000+ Toppers", get_font(FONT_BOLD, 32), (16, 185, 129, 255), 1140),
        ]:
            tw = idraw.textbbox((0, 0), txt, font=fnt)[2]
            idraw.text((w // 2 - tw // 2, yy), txt, font=fnt, fill=col)
    else:
        idraw.rounded_rectangle((240, 190, 1680, 860), radius=36, fill=(18, 25, 40, 240), outline=(*c1, 220), width=3)
        idraw.rounded_rectangle((610, 245, 1310, 320), radius=999, fill=(239, 68, 68, 255))
        htxt = "STOP MAKING MESSY NOTES!"
        hf = get_font(FONT_BLACK, 36)
        idraw.text((w // 2 - idraw.textbbox((0, 0), htxt, font=hf)[2] // 2, 262), htxt, font=hf, fill=(255, 255, 255, 255))
        for txt, fnt, col, yy in [
            (f"{grade.upper()} {subject.upper()} • {chapter.upper()}", get_font(FONT_BOLD, 34), (*c1, 255), 375),
            ("Topper Handwritten Notes Walkthrough", get_font(FONT_BLACK, 62), (255, 255, 255, 255), 450),
            ("100% NCERT + 4-Mark Formulas + Diagrams", get_font(FONT_BOLD, 38), (251, 191, 36, 255), 575),
            ("Free Printable PDF in Description • BoardStudy.in", get_font(FONT_MEDIUM, 32), (16, 185, 129, 255), 690),
        ]:
            tw = idraw.textbbox((0, 0), txt, font=fnt)[2]
            idraw.text((w // 2 - tw // 2, yy), txt, font=fnt, fill=col)

    # Base CTA Card (without pulsing button, which is drawn dynamically per frame!)
    cta_base = base_bg.copy()
    cdraw = ImageDraw.Draw(cta_base)
    bx1, by1, bx2, by2 = (85, 430, 995, 1410) if not is_yt else (280, 170, 1640, 890)
    cdraw.rounded_rectangle((bx1, by1, bx2, by2), radius=36, fill=(18, 25, 40, 245), outline=(*c1, 230), width=3)

    fx1, fy1, fx2, fy2 = (bx1 + 65, by1 + 85, bx2 - 65, by1 + 275)
    cdraw.rounded_rectangle((fx1, fy1, fx2, fy2), radius=20, fill=(10, 14, 22, 230), outline=(255, 255, 255, 60), width=2)
    cdraw.rounded_rectangle((fx1 + 28, fy1 + 42, fx1 + 118, fy1 + 148), radius=12, fill=(239, 68, 68, 255))
    cdraw.text((fx1 + 43, fy1 + 78), "PDF", font=get_font(FONT_BLACK, 30), fill=(255, 255, 255, 255))
    cdraw.text((fx1 + 145, fy1 + 48), f"{chapter}_Topper_Notes.pdf", font=get_font(FONT_BOLD, 32 if not is_yt else 36), fill=(255, 255, 255, 255))
    cdraw.text((fx1 + 145, fy1 + 102), f"{grade} {subject} • HD Printable • FREE", font=get_font(FONT_MEDIUM, 25 if not is_yt else 28), fill=(16, 185, 129, 255))

    cta_mid_y = fy2 + 65
    for txt, fnt, col, yy in [
        ("GRAB YOUR FREE COPY NOW!", get_font(FONT_BLACK, 44 if not is_yt else 50), (251, 191, 36, 255), cta_mid_y),
        ("Tap Link in Bio / Description" if not is_yt else "Click Link in Description Below", get_font(FONT_BOLD, 34), (226, 232, 240, 245), cta_mid_y + 78),
        ("Trusted by 10,000+ Students • BoardStudy.in", get_font(FONT_MEDIUM, 28), (148, 163, 184, 230), cta_mid_y + 142),
    ]:
        tw = cdraw.textbbox((0, 0), txt, font=fnt)[2]
        cdraw.text((w // 2 - tw // 2, yy), txt, font=fnt, fill=col)

    # Scroll Backdrop
    scroll_bg = base_bg.copy()
    sdraw = ImageDraw.Draw(scroll_bg)
    if not is_yt:
        if creative == "tablet-mockup":
            # Realistic iPad Pro Dark Bezel Frame
            sdraw.rounded_rectangle((100, 175, 980, 1615), radius=46, fill=(15, 18, 24, 255), outline=(90, 100, 120, 220), width=4)
            # Tablet Top Status Bar
            sdraw.rounded_rectangle((130, 195, 950, 248), radius=16, fill=(24, 30, 44, 245))
            sdraw.text((155, 208), "9:41 AM", font=get_font(FONT_BOLD, 22), fill=(226, 232, 240, 240))
            sdraw.text((340, 208), f"GoodNotes • {chapter}", font=get_font(FONT_BOLD, 22), fill=(*c1, 255))
            sdraw.rounded_rectangle((875, 211, 928, 233), radius=6, outline=(16, 185, 129, 255), width=2)
            sdraw.rectangle((879, 215, 920, 229), fill=(16, 185, 129, 255))
            # Top floating header
            sdraw.rounded_rectangle((100, 50, 980, 152), radius=24, fill=(18, 25, 40, 235), outline=(*c1, 180), width=2)
            sdraw.text((135, 66), f"TOPPER'S iPAD NOTES • {grade.upper()} {subject.upper()}", font=get_font(FONT_BOLD, 22), fill=(16, 185, 129, 255))
            sdraw.text((135, 98), f"{chapter} (Free HD PDF)", font=get_font(FONT_BLACK, 38), fill=(255, 255, 255, 255))
            vp_x, vp_y, vp_w, vp_h = 150, 260, 780, 1320
        elif creative == "exam-alert":
            sdraw.rounded_rectangle((90, 54, 990, 208), radius=24, fill=(45, 14, 22, 240), outline=(239, 68, 68, 230), width=3)
            sdraw.text((130, 74), f"EXAM ALERT • {grade.upper()} {subject.upper()}", font=get_font(FONT_BLACK, 24), fill=(251, 191, 36, 255))
            sdraw.text((130, 114), f"{chapter} • High-Weightage Notes", font=get_font(FONT_BLACK, 40), fill=(255, 255, 255, 255))
            vp_x, vp_y, vp_w, vp_h = 110, 236, 860, 1364
        elif creative == "kinetic-split":
            sdraw.rounded_rectangle((90, 54, 990, 208), radius=24, fill=(18, 25, 40, 235), outline=(*c1, 180), width=2)
            sdraw.text((130, 74), f"3D NOTES PREVIEW • {grade.upper()} {subject.upper()}", font=get_font(FONT_BOLD, 24), fill=(251, 191, 36, 255))
            sdraw.text((130, 114), f"{chapter} Topper Notes", font=get_font(FONT_BLACK, 42), fill=(255, 255, 255, 255))
            vp_x, vp_y, vp_w, vp_h = 140, 260, 800, 1320
        else:
            sdraw.rounded_rectangle((90, 58, 990, 212), radius=24, fill=(18, 25, 40, 235), outline=(*c1, 180), width=2)
            sdraw.text((130, 80), f"FREE PDF • {grade.upper()} {subject.upper()}", font=get_font(FONT_BOLD, 24), fill=(16, 185, 129, 255))
            sdraw.text((130, 118), f"{chapter} Topper Notes", font=get_font(FONT_BLACK, 44), fill=(255, 255, 255, 255))
            vp_x, vp_y, vp_w, vp_h = 110, 236, 860, 1364
    else:
        rx = 1040
        sdraw.rounded_rectangle((rx, 65, 1840, 935), radius=28, fill=(18, 25, 40, 235), outline=(*c1, 180), width=2)
        sdraw.text((rx + 45, 105), f"FREE PDF  •  {grade.upper()} {subject.upper()}", font=get_font(FONT_BOLD, 26), fill=(16, 185, 129, 255))
        sdraw.text((rx + 45, 150), chapter, font=get_font(FONT_BLACK, 62), fill=(255, 255, 255, 255))
        sdraw.text((rx + 45, 232), "Topper Handwritten Notes", font=get_font(FONT_BOLD, 30), fill=(251, 191, 36, 255))

        sdraw.rounded_rectangle((rx + 45, 315, 1795, 635), radius=20, fill=(10, 14, 22, 215), outline=(255, 255, 255, 45), width=1)
        sdraw.text((rx + 75, 340), "WHY STUDENTS LOVE THESE NOTES:", font=get_font(FONT_BOLD, 24), fill=(*c1, 255))
        feats = [
            "✓ 100% NCERT Line-by-Line Coverage",
            "✓ Crystal-Clear Diagrams & Derivations",
            "✓ 4-Mark Exam Formulas Highlighted",
            "✓ Print-Ready HD PDF • Fast Revision"
        ]
        for fi, ftxt in enumerate(feats):
            sdraw.text((rx + 75, 390 + fi * 54), ftxt, font=get_font(FONT_MEDIUM, 28), fill=(226, 232, 240, 245))

        sdraw.rounded_rectangle((rx + 45, 775, 1795, 890), radius=18, fill=(16, 185, 129, 240))
        sdraw.text((rx + 75, 810), "FREE PDF in Description: BoardStudy.in", font=get_font(FONT_BLACK, 30), fill=(255, 255, 255, 255))
        vp_x, vp_y, vp_w, vp_h = 80, 38, 880, 990

    # 6. Stream Frames to FFmpeg Pipe
    total_frames = int(round(total_dur * fps))
    ff_cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-pix_fmt", "rgb24",
        "-s", f"{w}x{h}",
        "-r", str(fps),
        "-i", "-",
        "-i", mixed_audio,
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "21",
        "-pix_fmt", "yuv420p",
        "-c:a", "copy",
        "-shortest",
        "-movflags", "+faststart",
        output_mp4
    ]

    print(f"[*] Streaming {total_frames} frames ({w}x{h} @ {fps}fps, {total_dur:.1f}s) for '{mode}' -> {output_mp4} ...")
    proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    max_scroll_y = max(0, total_strip_h - vp_h)
    f_badge = get_font(FONT_BLACK, 24)

    def render_cta_at(t_sec: float) -> Image.Image:
        """Draws pulsing interactive download button on CTA card so it stays alive."""
        cf = cta_base.copy()
        cd = ImageDraw.Draw(cf)
        pulse = 0.5 + 0.5 * math.sin((t_sec - cta_start) * 6.0)
        pad_px = int(pulse * 12)
        btn_w, btn_h = 640 + pad_px, 102 + int(pulse * 6)
        btn_y = by2 - 165 - int(pulse * 3)
        cd.rounded_rectangle(
            (w // 2 - btn_w // 2, btn_y, w // 2 + btn_w // 2, btn_y + btn_h),
            radius=999,
            fill=(16, 185, 129, 255),
            outline=(255, 255, 255, int(120 + 135 * pulse)),
            width=3
        )
        btxt = "DOWNLOAD FREE -> BoardStudy.in"
        bfnt = get_font(FONT_BLACK, 32)
        btw = cd.textbbox((0, 0), btxt, font=bfnt)[2]
        cd.text((w // 2 - btw // 2, btn_y + (btn_h - 36) // 2), btxt, font=bfnt, fill=(255, 255, 255, 255))
        return cf

    for f_idx in range(total_frames):
        t = f_idx / fps

        active_cap = ""
        for vc in voice_cues:
            if vc["start"] <= t <= vc["end"] + 0.25:
                active_cap = vc["caption"]
                break

        if t < intro_dur:
            frame = intro_frame.copy()
            if t < 0.35:
                frame = Image.blend(base_bg, frame, t / 0.35)
        elif t < cta_start:
            frame = scroll_bg.copy()
            p = (t - intro_dur) / scroll_dur
            eased = p * p * (3 - 2 * p) if not is_yt else p
            scroll_y = eased * max_scroll_y

            if creative == "kinetic-split" and not is_yt:
                # Render viewport onto temp buffer and tilt -3.2 deg for sleek 3D perspective
                vp_buf = Image.new("RGBA", (vp_w, vp_h), (0, 0, 0, 0))
                for pi, (py1, py2) in enumerate(page_offsets):
                    if py2 < scroll_y:
                        continue
                    if py1 > scroll_y + vp_h:
                        break
                    p_img = pages[pi]
                    src_top = max(0, int(scroll_y - py1))
                    src_bot = min(p_img.height, int(scroll_y + vp_h - py1))
                    if src_bot > src_top:
                        crop = p_img.crop((0, src_top, p_img.width, src_bot))
                        dest_y = max(0, int(py1 - scroll_y))
                        vp_buf.alpha_composite(crop, (0, dest_y))
                tilted = vp_buf.rotate(-3.2, expand=True, resample=Image.Resampling.BICUBIC)
                frame.alpha_composite(tilted, (w // 2 - tilted.width // 2, vp_y - 30))

                # Floating glassmorphic Formula Card at bottom of viewport
                fdraw_k = ImageDraw.Draw(frame)
                fdraw_k.rounded_rectangle((115, 1385, 965, 1555), radius=22, fill=(14, 20, 34, 235), outline=(*c1, 220), width=2)
                fdraw_k.text((150, 1408), "KEY EXAM FORMULAS INCLUDED:", font=get_font(FONT_BOLD, 22), fill=(251, 191, 36, 255))
                fdraw_k.text((150, 1446), "ΔU = q + w   •   ΔH = ΔU + Δn_g RT", font=get_font(FONT_BLACK, 30), fill=(255, 255, 255, 255))
                fdraw_k.text((150, 1496), "ΔG = ΔH - TΔS   •   Cp - Cv = R", font=get_font(FONT_BOLD, 28), fill=(16, 185, 129, 255))
            else:
                for pi, (py1, py2) in enumerate(page_offsets):
                    if py2 < scroll_y:
                        continue
                    if py1 > scroll_y + vp_h:
                        break
                    p_img = pages[pi]
                    src_top = max(0, int(scroll_y - py1))
                    src_bot = min(p_img.height, int(scroll_y + vp_h - py1))
                    if src_bot > src_top:
                        crop = p_img.crop((0, src_top, p_img.width, src_bot))
                        dest_y = vp_y + max(0, int(py1 - scroll_y))
                        frame.alpha_composite(crop, (vp_x, dest_y))

                if creative == "tablet-mockup" and not is_yt:
                    # Subtle glowing highlighter scan bar across tablet viewport
                    scan_y = vp_y + int((0.25 + 0.55 * (0.5 + 0.5 * math.sin(t * 2.2))) * vp_h)
                    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
                    od = ImageDraw.Draw(overlay)
                    od.rounded_rectangle((vp_x + 15, scan_y, vp_x + vp_w - 15, scan_y + 18), radius=9, fill=(251, 191, 36, 55))
                    frame = Image.alpha_composite(frame, overlay)
                elif creative == "exam-alert" and not is_yt:
                    # Floating Exam Trap Solved callout mid-scroll
                    if 7.5 <= t <= 14.5:
                        fdraw_e = ImageDraw.Draw(frame)
                        fdraw_e.rounded_rectangle((110, 1390, 970, 1545), radius=20, fill=(35, 12, 20, 240), outline=(239, 68, 68, 240), width=3)
                        fdraw_e.text((145, 1412), "EXAM TRAP SOLVED:", font=get_font(FONT_BLACK, 24), fill=(251, 191, 36, 255))
                        fdraw_e.text((145, 1452), "Sign Convention & Reversible Work Formula", font=get_font(FONT_BOLD, 30), fill=(255, 255, 255, 255))
                        fdraw_e.text((145, 1495), "Full Derivation Inside Free PDF!", font=get_font(FONT_MEDIUM, 24), fill=(16, 185, 129, 255))

            # Rotating Feature Trust Badge (Zero Page Numbers!)
            f_idx_badge = min(len(feature_badges) - 1, int((t - intro_dur) / feat_interval))
            b_txt, b_col = feature_badges[f_idx_badge]
            fdraw = ImageDraw.Draw(frame)
            if is_yt:
                fdraw.rounded_rectangle((1085, 670, 1795, 745), radius=14, fill=(*b_col, 235))
                tw = fdraw.textbbox((0, 0), b_txt, font=get_font(FONT_BLACK, 26))[2]
                fdraw.text((1440 - tw // 2, 692), b_txt, font=get_font(FONT_BLACK, 26), fill=(10, 14, 22, 255))
            else:
                btw = fdraw.textbbox((0, 0), b_txt, font=f_badge)[2]
                bw = btw + 56
                fdraw.rounded_rectangle((w // 2 - bw // 2, 250, w // 2 + bw // 2, 304), radius=999, fill=(*b_col, 240))
                fdraw.text((w // 2 - btw // 2, 262), b_txt, font=f_badge, fill=(10, 14, 22, 255))

            if t > cta_start - 0.35:
                alpha = (t - (cta_start - 0.35)) / 0.35
                frame = Image.blend(frame, render_cta_at(t), min(1.0, alpha))
        else:
            frame = render_cta_at(t)

        # Top Progress Bar
        fdraw = ImageDraw.Draw(frame)
        prog_w = int(w * (t / total_dur))
        if prog_w > 0:
            fdraw.rectangle((0, 0, prog_w, 10), fill=(16, 185, 129, 255))

        # Synced Caption Pill
        if active_cap:
            cap_y = 1715 if not is_yt else 995
            draw_caption_pill(frame, active_cap, w, cap_y, c1, font_size=34 if not is_yt else 30)

        proc.stdin.write(frame.convert("RGB").tobytes())

    proc.stdin.close()
    _, stderr = proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg pipe error:\n{stderr.decode('utf-8', errors='ignore')}")

    size_mb = os.path.getsize(output_mp4) / (1024 * 1024)
    print(f"✓ Created {mode} video: {output_mp4} ({size_mb:.2f} MB, {total_dur:.1f}s)")
    shutil.rmtree(work_dir, ignore_errors=True)

    return {
        "output": output_mp4,
        "mode": mode,
        "duration_sec": round(total_dur, 2),
        "size_mb": round(size_mb, 2)
    }

def main():
    parser = argparse.ArgumentParser(description="BoardStudy Scrolling PDF Promo Video Generator")
    parser.add_argument("pdf", help="Path to source PDF")
    parser.add_argument("--mode", choices=["ads", "youtube"], default="ads", help="ads (9:16 short) or youtube (16:9 short all pages)")
    parser.add_argument("--creative", choices=["default", "tablet-mockup", "exam-alert", "kinetic-split"], default="default", help="Creative visual style for ads")
    parser.add_argument("--grade", default="Class 11", help="Grade/Class")
    parser.add_argument("--subject", default="Chemistry", help="Subject")
    parser.add_argument("--chapter", default="Thermodynamics", help="Chapter name")
    parser.add_argument("--voice", default="en-US-AvaMultilingualNeural", help="edge-tts neural voice")
    parser.add_argument("--output", required=True, help="Output MP4 path")
    args = parser.parse_args()

    build_scrolling_video(
        pdf_path=args.pdf,
        output_mp4=args.output,
        mode=args.mode,
        creative=args.creative,
        grade=args.grade,
        subject=args.subject,
        chapter=args.chapter,
        voice=args.voice
    )

if __name__ == "__main__":
    main()
