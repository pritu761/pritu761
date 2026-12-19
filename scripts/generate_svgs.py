#!/usr/bin/env python3
"""
Generate bespoke Deep Obsidian Terminal animated SVGs for github.com/pritu761.

Zero external Python dependencies (stdlib only).
Fetches real public GitHub profile data and last-12-month contributions,
persisting a fallback snapshot to assets/telemetry-snapshot.json so scheduled
GitHub Actions runs never fail or emit bogus zeros on transient API errors.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import math
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

USERNAME = "pritu761"
ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
SNAPSHOT_PATH = ASSETS / "telemetry-snapshot.json"

FONT_MONO = "'JetBrains Mono','Cascadia Code','Fira Code','SFMono-Regular',ui-monospace,Menlo,Consolas,monospace"
FONT_SANS = "'Inter','Segoe UI',system-ui,-apple-system,BlinkMacSystemFont,Helvetica,Arial,sans-serif"

LANG_COLORS = {
    "TypeScript": "#22d3ee",
    "JavaScript": "#fbbf24",
    "Python": "#8b5cf6",
    "C++": "#34d399",
    "C": "#60a5fa",
    "Prolog": "#f472b6",
    "HTML": "#fb7185",
    "CSS": "#a78bfa",
    "Java": "#f59e0b",
    "Other": "#64748b",
}


def esc(text: str | int | float) -> str:
    return html.escape(str(text), quote=True)


def fetch_json(url: str, headers: dict[str, str] | None = None, timeout: int = 15):
    req_headers = {
        "User-Agent": f"{USERNAME}-profile-telemetry/1.0",
        "Accept": "application/json",
    }
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_live_data(token: str | None = None) -> dict:
    gh_headers: dict[str, str] = {}
    if token:
        gh_headers["Authorization"] = f"Bearer {token}"

    user = fetch_json(f"https://api.github.com/users/{USERNAME}", gh_headers)
    repos = fetch_json(
        f"https://api.github.com/users/{USERNAME}/repos?per_page=100&sort=pushed",
        gh_headers,
    )
    own_repos = [r for r in repos if not r.get("fork")]

    lang_counts: dict[str, int] = {}
    total_stars = 0
    for r in own_repos:
        total_stars += int(r.get("stargazers_count") or 0)
        lang = r.get("language")
        if lang:
            lang_counts[lang] = lang_counts.get(lang, 0) + 1

    sorted_langs = sorted(lang_counts.items(), key=lambda kv: (-kv[1], kv[0]))

    # Contribution calendar (last year)
    contrib_days: list[dict] = []
    total_contribs = 0
    try:
        contrib = fetch_json(
            f"https://github-contributions-api.jogruber.de/v4/{USERNAME}?y=last",
            timeout=20,
        )
        contrib_days = contrib.get("contributions") or []
        total_contribs = int((contrib.get("total") or {}).get("lastYear") or 0)
        if not total_contribs and contrib_days:
            total_contribs = sum(int(d.get("count") or 0) for d in contrib_days)
    except Exception as exc:
        print(f"[warn] contributions API failed: {exc}", file=sys.stderr)
        if SNAPSHOT_PATH.exists():
            prev = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
            return {
                **prev,
                "public_repos": int(user.get("public_repos") or prev["public_repos"]),
                "own_repos": len(own_repos),
                "followers": int(user.get("followers") or prev["followers"]),
                "total_stars": total_stars,
                "languages": sorted_langs or prev["languages"],
                "updated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
            }
        raise

    active_days = sum(1 for d in contrib_days if int(d.get("count") or 0) > 0)

    peak_count = 0
    peak_date = ""
    longest_streak = 0
    run = 0
    monthly_map: dict[str, int] = {}
    weekday_counts = [0] * 7  # 0=Mon .. 6=Sun

    for d in contrib_days:
        cnt = int(d.get("count") or 0)
        date_str = str(d.get("date") or "")
        if len(date_str) == 10:
            ym = date_str[:7]
            monthly_map[ym] = monthly_map.get(ym, 0) + cnt
            try:
                wd = dt.date.fromisoformat(date_str).weekday()
                weekday_counts[wd] += cnt
            except ValueError:
                pass
        if cnt > peak_count:
            peak_count = cnt
            peak_date = date_str
        if cnt > 0:
            run += 1
            if run > longest_streak:
                longest_streak = run
        else:
            run = 0

    # Current streak (allow today to be 0 if user hasn't committed yet today)
    current_streak = 0
    for idx in range(len(contrib_days) - 1, -1, -1):
        cnt = int(contrib_days[idx].get("count") or 0)
        if cnt > 0:
            current_streak += 1
        elif idx == len(contrib_days) - 1:
            continue
        else:
            break

    # Take last 12 months cleanly
    months_sorted = sorted(monthly_map.items())[-12:]
    monthly = []
    for ym, cnt in months_sorted:
        try:
            label = dt.date.fromisoformat(f"{ym}-01").strftime("%b")
        except ValueError:
            label = ym[-2:]
        monthly.append({"ym": ym, "label": label, "count": cnt})

    # Repo-specific star & metadata lookup for featured cards
    repo_meta: dict[str, dict] = {}
    for r in own_repos:
        name = r.get("name", "")
        if name in {"proj_sih", "aicte-security-deposit-portal", "Cartographer", "LMS_SIH", "Alumni", "LeetCode"}:
            repo_meta[name] = {
                "stars": int(r.get("stargazers_count") or 0),
                "language": r.get("language") or "TypeScript",
                "pushed": str(r.get("pushed_at") or "")[:10],
                "homepage": r.get("homepage") or "",
            }

    peak_label = peak_date
    if len(peak_date) == 10:
        try:
            pdt = dt.date.fromisoformat(peak_date)
            peak_label = pdt.strftime("%b %d")
        except ValueError:
            pass

    created_raw = str(user.get("created_at") or "2024-07-16")[:10]
    try:
        since_label = dt.date.fromisoformat(created_raw).strftime("%b %Y").upper()
    except ValueError:
        since_label = "JUL 2024"

    return {
        "username": USERNAME,
        "name": user.get("name") or "Pritam Kumar Nath",
        "bio": user.get("bio") or "Nothing So Serious !!!!",
        "public_repos": int(user.get("public_repos") or 0),
        "own_repos": len(own_repos),
        "followers": int(user.get("followers") or 0),
        "following": int(user.get("following") or 0),
        "total_stars": total_stars,
        "since": since_label,
        "total_contribs": total_contribs,
        "active_days": active_days,
        "window_days": len(contrib_days) or 365,
        "longest_streak": longest_streak,
        "current_streak": current_streak,
        "peak_count": peak_count,
        "peak_date": peak_date,
        "peak_label": peak_label,
        "monthly": monthly,
        "weekday": weekday_counts,
        "languages": [[k, v] for k, v in sorted_langs],
        "featured_meta": repo_meta,
        "updated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
    }


def corner_brackets(x: float, y: float, w: float, h: float, size: float = 12, color: str = "#22d3ee", opacity: float = 0.85, sw: float = 1.6) -> str:
    x2, y2 = x + w, y + h
    return (
        f'<g stroke="{color}" stroke-width="{sw}" fill="none" stroke-linecap="square" opacity="{opacity}">'
        f'<path d="M {x} {y + size} L {x} {y} L {x + size} {y}"/>'
        f'<path d="M {x2 - size} {y} L {x2} {y} L {x2} {y + size}"/>'
        f'<path d="M {x} {y2 - size} L {x} {y2} L {x + size} {y2}"/>'
        f'<path d="M {x2 - size} {y2} L {x2} {y2} L {x2} {y2 - size}"/>'
        f"</g>"
    )


def render_hero_hud(data: dict) -> str:
    total_contribs = data["total_contribs"]
    public_repos = data["public_repos"]
    primary_lang = data["languages"][0][0].upper() if data["languages"] else "TYPESCRIPT"
    since_label = data["since"]
    updated_at = data["updated_at"]

    # Exact monospace typewriter phrases (15px font -> 9.0px/char advance with textLength)
    phrases = [
        ("p1", "> architecting full-stack web apps", 0.00),
        ("p2", "> mapping codebases with ASTs", 0.25),
        ("p3", "> solving DSA problems in C++", 0.50),
        ("p4", '> "Nothing So Serious !!!!"', 0.75),
    ]
    char_w = 9.0
    base_x = 46
    base_y = 203
    type_clip_defs = []
    type_lines = []
    cycle = 16.0

    for pid, text, start_t in phrases:
        w_full = len(text) * char_w
        t_type_end = round(start_t + 0.11, 4)
        t_hold_end = round(start_t + 0.215, 4)
        t_clear = round(start_t + 0.24, 4)
        # Keep keyTimes strictly monotonic inside [0, 1]
        if start_t == 0.0:
            clip_kt = f"0; {t_type_end}; {t_hold_end}; {t_clear}; 1"
            clip_vals = f"0; {w_full}; {w_full}; 0; 0"
            op_kt = f"0; {t_hold_end}; {t_clear}; 1"
            op_vals = "1; 1; 0; 0"
            cur_kt = f"0; {t_type_end}; {t_hold_end}; {t_clear}; 1"
            cur_x_vals = f"{base_x}; {base_x + w_full + 4}; {base_x + w_full + 4}; {base_x}; {base_x}"
            cur_op_kt = f"0; {t_hold_end}; {t_clear}; 1"
            cur_op_vals = "1; 1; 0; 0"
        else:
            clip_kt = f"0; {start_t}; {t_type_end}; {t_hold_end}; {t_clear}; 1"
            clip_vals = f"0; 0; {w_full}; {w_full}; 0; 0"
            op_kt = f"0; {start_t - 0.005:.4f}; {start_t}; {t_hold_end}; {t_clear}; 1"
            op_vals = "0; 0; 1; 1; 0; 0"
            cur_kt = f"0; {start_t}; {t_type_end}; {t_hold_end}; {t_clear}; 1"
            cur_x_vals = f"{base_x}; {base_x}; {base_x + w_full + 4}; {base_x + w_full + 4}; {base_x}; {base_x}"
            cur_op_kt = f"0; {start_t - 0.005:.4f}; {start_t}; {t_hold_end}; {t_clear}; 1"
            cur_op_vals = "0; 0; 1; 1; 0; 0"

        type_clip_defs.append(
            f'<clipPath id="tw-{pid}"><rect x="{base_x}" y="{base_y - 18}" width="0" height="26">'
            f'<animate attributeName="width" dur="{cycle}s" repeatCount="indefinite" '
            f'keyTimes="{clip_kt}" values="{clip_vals}"/></rect></clipPath>'
        )
        type_lines.append(
            f'<g opacity="0">'
            f'<animate attributeName="opacity" dur="{cycle}s" repeatCount="indefinite" '
            f'calcMode="discrete" keyTimes="{op_kt}" values="{op_vals}"/>'
            f'<text x="{base_x}" y="{base_y}" clip-path="url(#tw-{pid})" '
            f'fill="#a5f3fc" font-family="{FONT_MONO}" font-size="15" font-weight="500" '
            f'textLength="{w_full:.1f}" lengthAdjust="spacing">{esc(text)}</text>'
            f'<rect x="{base_x}" y="{base_y - 13}" width="9" height="16" rx="1.5" fill="#22d3ee">'
            f'<animate attributeName="x" dur="{cycle}s" repeatCount="indefinite" '
            f'keyTimes="{cur_kt}" values="{cur_x_vals}"/>'
            f'<animate attributeName="opacity" dur="0.9s" repeatCount="indefinite" '
            f'values="1;1;0;0" keyTimes="0;0.5;0.51;1"/>'
            f"</rect></g>"
        )

    # Equalizer bars along bottom right
    eq_bars = []
    eq_heights = [
        (6, 15, 0.9), (12, 5, 1.15), (8, 17, 0.78), (15, 7, 1.05),
        (5, 14, 0.88), (11, 18, 1.25), (7, 13, 0.95), (14, 6, 1.1),
        (9, 16, 0.82), (6, 12, 1.0),
    ]
    for i, (h1, h2, dur) in enumerate(eq_bars_src := eq_heights):
        bx = 786 + i * 7
        color = "#22d3ee" if i % 3 == 0 else ("#8b5cf6" if i % 3 == 1 else "#34d399")
        eq_bars.append(
            f'<rect x="{bx}" y="{278 - h1}" width="3.5" height="{h1}" rx="1.5" fill="{color}" opacity="0.88">'
            f'<animate attributeName="height" values="{h1};{h2};{h1}" dur="{dur}s" repeatCount="indefinite"/>'
            f'<animate attributeName="y" values="{278 - h1};{278 - h2};{278 - h1}" dur="{dur}s" repeatCount="indefinite"/>'
            f"</rect>"
        )

    # Radar geometry centered at (742, 148)
    rcx, rcy = 742, 148
    radar_ticks = []
    for deg in range(0, 360, 15):
        rad = math.radians(deg)
        r_in = 88 if deg % 45 == 0 else 92
        r_out = 98
        x1 = rcx + r_in * math.cos(rad)
        y1 = rcy + r_in * math.sin(rad)
        x2 = rcx + r_out * math.cos(rad)
        y2 = rcy + r_out * math.sin(rad)
        col = "#22d3ee" if deg % 90 == 0 else "#475569"
        op = "0.75" if deg % 90 == 0 else "0.4"
        radar_ticks.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{col}" stroke-width="1.2" opacity="{op}"/>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="900" height="310" viewBox="0 0 900 310" fill="none" role="img" aria-label="Pritam Kumar Nath — Deep Obsidian Terminal Hero HUD">
  <title>Pritam Kumar Nath (@pritu761) — Orbital Command HUD</title>
  <defs>
    <linearGradient id="hero-bg" x1="0" y1="0" x2="900" y2="310" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#05070e"/>
      <stop offset="52%" stop-color="#0a0f1d"/>
      <stop offset="100%" stop-color="#0e0c21"/>
    </linearGradient>
    <radialGradient id="nebula-cyan" cx="0.22" cy="0.45" r="0.5">
      <stop offset="0%" stop-color="#22d3ee" stop-opacity="0.18"/>
      <stop offset="60%" stop-color="#22d3ee" stop-opacity="0.04"/>
      <stop offset="100%" stop-color="#22d3ee" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="nebula-violet" cx="0.82" cy="0.42" r="0.46">
      <stop offset="0%" stop-color="#8b5cf6" stop-opacity="0.24"/>
      <stop offset="55%" stop-color="#6d28d9" stop-opacity="0.07"/>
      <stop offset="100%" stop-color="#6d28d9" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="name-grad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#f8fafc"/>
      <stop offset="48%" stop-color="#e0f2fe"/>
      <stop offset="76%" stop-color="#67e8f9"/>
      <stop offset="100%" stop-color="#c4b5fd"/>
    </linearGradient>
    <linearGradient id="accent-line" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#22d3ee" stop-opacity="0"/>
      <stop offset="22%" stop-color="#22d3ee"/>
      <stop offset="68%" stop-color="#8b5cf6"/>
      <stop offset="100%" stop-color="#8b5cf6" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="scan-beam" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#22d3ee" stop-opacity="0"/>
      <stop offset="50%" stop-color="#22d3ee" stop-opacity="0.09"/>
      <stop offset="100%" stop-color="#22d3ee" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="radar-sweep" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#22d3ee" stop-opacity="0.48"/>
      <stop offset="65%" stop-color="#8b5cf6" stop-opacity="0.14"/>
      <stop offset="100%" stop-color="#8b5cf6" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="chip-border" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#22d3ee" stop-opacity="0.6"/>
      <stop offset="100%" stop-color="#8b5cf6" stop-opacity="0.6"/>
    </linearGradient>
    <pattern id="hud-grid" width="36" height="36" patternUnits="userSpaceOnUse">
      <path d="M 36 0 L 0 0 0 36" fill="none" stroke="#1e2942" stroke-width="0.65" opacity="0.55"/>
      <circle cx="0" cy="0" r="1" fill="#38bdf8" opacity="0.22"/>
    </pattern>
    <pattern id="crt-lines" width="4" height="4" patternUnits="userSpaceOnUse">
      <line x1="0" y1="0" x2="4" y2="0" stroke="#000000" stroke-width="1" opacity="0.22"/>
    </pattern>
    <filter id="glow-soft" x="-25%" y="-25%" width="150%" height="150%">
      <feGaussianBlur stdDeviation="3.2" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
    <filter id="glow-dot" x="-100%" y="-100%" width="300%" height="300%">
      <feGaussianBlur stdDeviation="2.6" result="b"/>
      <feMerge>
        <feMergeNode in="b"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
    <clipPath id="frame-clip">
      <rect x="2" y="2" width="896" height="306" rx="14"/>
    </clipPath>
    {"".join(type_clip_defs)}
    <style>
      .spin-slow {{ transform-origin: {rcx}px {rcy}px; animation: spinCW 22s linear infinite; }}
      .spin-rev {{ transform-origin: {rcx}px {rcy}px; animation: spinCCW 32s linear infinite; }}
      .spin-sweep {{ transform-origin: {rcx}px {rcy}px; animation: spinCW 5.6s linear infinite; }}
      .pulse-live {{ animation: livePulse 2.1s ease-in-out infinite; }}
      .shimmer-bar {{ stroke-dasharray: 120 340; animation: flowDash 4.4s linear infinite; }}
      .breathe {{ animation: softBreathe 6.5s ease-in-out infinite; }}
      @keyframes spinCW {{ from {{ transform: rotate(0deg); }} to {{ transform: rotate(360deg); }} }}
      @keyframes spinCCW {{ from {{ transform: rotate(360deg); }} to {{ transform: rotate(0deg); }} }}
      @keyframes livePulse {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.35; }} }}
      @keyframes flowDash {{ from {{ stroke-dashoffset: 460; }} to {{ stroke-dashoffset: 0; }} }}
      @keyframes softBreathe {{ 0%, 100% {{ opacity: 0.72; }} 50% {{ opacity: 1; }} }}
    </style>
  </defs>

  <g clip-path="url(#frame-clip)">
    <!-- Base gradient + ambient nebulas -->
    <rect width="900" height="310" fill="url(#hero-bg)"/>
    <ellipse class="breathe" cx="195" cy="142" rx="340" ry="185" fill="url(#nebula-cyan)"/>
    <ellipse class="breathe" cx="735" cy="138" rx="280" ry="185" fill="url(#nebula-violet)"/>

    <!-- Slowly drifting perspective blueprint grid -->
    <g>
      <rect x="-36" y="-36" width="972" height="382" fill="url(#hud-grid)"/>
      <animateTransform attributeName="transform" type="translate" from="0 0" to="36 36" dur="14s" repeatCount="indefinite"/>
    </g>

    <!-- Diagonal decorative HUD hairlines -->
    <line x1="0" y1="252" x2="900" y2="252" stroke="#1e2942" stroke-width="1"/>
    <line x1="0" y1="42" x2="900" y2="42" stroke="#1e2942" stroke-width="1"/>

    <!-- Top scan progress laser -->
    <line x1="40" y1="42" x2="540" y2="42" stroke="url(#accent-line)" stroke-width="1.6" class="shimmer-bar"/>

    <!-- CRT scanline sweep -->
    <rect x="0" y="-60" width="900" height="58" fill="url(#scan-beam)">
      <animate attributeName="y" from="-60" to="320" dur="7.5s" repeatCount="indefinite"/>
    </rect>
    <rect width="900" height="310" fill="url(#crt-lines)"/>

    <!-- Top status chrome -->
    <g font-family="{FONT_MONO}" font-size="10.5" letter-spacing="1.2">
      <circle class="pulse-live" cx="30" cy="22" r="4" fill="#34d399" filter="url(#glow-dot)"/>
      <text x="42" y="26" fill="#34d399" font-weight="600">ONLINE</text>
      <text x="108" y="26" fill="#475569">//</text>
      <text x="128" y="26" fill="#94a3b8">SYS.PROFILE :: <tspan fill="#e2e8f0" font-weight="600">PRITU761</tspan></text>
      <text x="582" y="26" fill="#64748b">NODE: <tspan fill="#22d3ee">IN-IST</tspan></text>
      <text x="698" y="26" fill="#475569">|</text>
      <text x="716" y="26" fill="#64748b">SYNC: <tspan fill="#a78bfa">{esc(updated_at)}</tspan></text>
    </g>

    <!-- Orbital Telemetry Radar (right side) -->
    <g>
      <!-- Outer bezel & ticks -->
      <circle cx="{rcx}" cy="{rcy}" r="100" stroke="#1e2942" stroke-width="1.2" fill="#060a14" fill-opacity="0.55"/>
      {"".join(radar_ticks)}

      <!-- Counter-rotating dashed orbit rings -->
      <circle class="spin-slow" cx="{rcx}" cy="{rcy}" r="78" stroke="#22d3ee" stroke-width="1" stroke-dasharray="10 8 2 8" opacity="0.52"/>
      <circle class="spin-rev" cx="{rcx}" cy="{rcy}" r="54" stroke="#8b5cf6" stroke-width="1" stroke-dasharray="6 10" opacity="0.62"/>
      <circle cx="{rcx}" cy="{rcy}" r="28" stroke="#334155" stroke-width="0.9" opacity="0.7"/>

      <!-- Crosshair axes -->
      <line x1="{rcx - 86}" y1="{rcy}" x2="{rcx + 86}" y2="{rcy}" stroke="#1e2942" stroke-width="0.8"/>
      <line x1="{rcx}" y1="{rcy - 86}" x2="{rcx}" y2="{rcy + 86}" stroke="#1e2942" stroke-width="0.8"/>

      <!-- Sweeping radar wedge -->
      <g class="spin-sweep">
        <path d="M {rcx} {rcy} L {rcx} {rcy - 86} A 86 86 0 0 1 {rcx + 61} {rcy - 61} Z" fill="url(#radar-sweep)"/>
        <line x1="{rcx}" y1="{rcy}" x2="{rcx}" y2="{rcy - 86}" stroke="#22d3ee" stroke-width="1.6" filter="url(#glow-soft)"/>
      </g>

      <!-- Pulsing central core -->
      <circle cx="{rcx}" cy="{rcy}" r="6" fill="#22d3ee" filter="url(#glow-dot)"/>
      <circle cx="{rcx}" cy="{rcy}" r="6" stroke="#22d3ee" stroke-width="1.2" fill="none">
        <animate attributeName="r" values="6;22;30" dur="2.8s" repeatCount="indefinite"/>
        <animate attributeName="opacity" values="0.9;0.25;0" dur="2.8s" repeatCount="indefinite"/>
      </circle>

      <!-- Orbiting tech nodes -->
      <g>
        <animateTransform attributeName="transform" type="rotate" from="0 {rcx} {rcy}" to="360 {rcx} {rcy}" dur="14s" repeatCount="indefinite"/>
        <circle cx="{rcx}" cy="{rcy - 78}" r="12" fill="#0b1120" stroke="#22d3ee" stroke-width="1.4" filter="url(#glow-soft)"/>
        <g transform="translate({rcx}, {rcy - 78})">
          <animateTransform attributeName="transform" type="rotate" from="0" to="-360" dur="14s" repeatCount="indefinite" additive="sum"/>
          <text y="3.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="8.5" font-weight="700" fill="#67e8f9">TS</text>
        </g>
      </g>
      <g>
        <animateTransform attributeName="transform" type="rotate" from="120 {rcx} {rcy}" to="-240 {rcx} {rcy}" dur="18s" repeatCount="indefinite"/>
        <circle cx="{rcx}" cy="{rcy - 54}" r="11.5" fill="#0b1120" stroke="#8b5cf6" stroke-width="1.4" filter="url(#glow-soft)"/>
        <g transform="translate({rcx}, {rcy - 54})">
          <animateTransform attributeName="transform" type="rotate" from="-120" to="240" dur="18s" repeatCount="indefinite" additive="sum"/>
          <text y="3.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="8" font-weight="700" fill="#c4b5fd">NX</text>
        </g>
      </g>
      <g>
        <animateTransform attributeName="transform" type="rotate" from="245 {rcx} {rcy}" to="605 {rcx} {rcy}" dur="22s" repeatCount="indefinite"/>
        <circle cx="{rcx}" cy="{rcy - 78}" r="11.5" fill="#0b1120" stroke="#34d399" stroke-width="1.4" filter="url(#glow-soft)"/>
        <g transform="translate({rcx}, {rcy - 78})">
          <animateTransform attributeName="transform" type="rotate" from="-245" to="-605" dur="22s" repeatCount="indefinite" additive="sum"/>
          <text y="3.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="8" font-weight="700" fill="#6ee7b7">C++</text>
        </g>
      </g>

      <!-- Radar corner callout -->
      <text x="{rcx + 112}" y="70" font-family="{FONT_MONO}" font-size="9" fill="#475569" letter-spacing="1">RADAR</text>
      <text x="{rcx + 112}" y="82" font-family="{FONT_MONO}" font-size="9.5" fill="#22d3ee" font-weight="600">LOCK</text>
      <text x="{rcx - 122}" y="226" text-anchor="end" font-family="{FONT_MONO}" font-size="8.5" fill="#475569" letter-spacing="0.8">AZ 274.2°</text>
      <text x="{rcx - 122}" y="238" text-anchor="end" font-family="{FONT_MONO}" font-size="8.5" fill="#8b5cf6">SIG 99.4%</text>
    </g>

    <!-- Left Hero Identity Block -->
    <g>
      <!-- Overline badge -->
      <rect x="44" y="68" width="234" height="22" rx="4" fill="#0c1528" stroke="#1e2942" stroke-width="1"/>
      <rect x="44" y="68" width="3" height="22" rx="1" fill="#22d3ee"/>
      <text x="58" y="83" font-family="{FONT_MONO}" font-size="10.5" font-weight="600" fill="#67e8f9" letter-spacing="1.4">OPERATOR // @PRITU761</text>

      <!-- Hero display name with subtle cyan/violet glow -->
      <text x="43" y="138" font-family="{FONT_SANS}" font-size="40" font-weight="800" letter-spacing="-0.6" fill="#22d3ee" opacity="0.22" filter="url(#glow-soft)">Pritam Kumar Nath</text>
      <text x="43" y="138" font-family="{FONT_SANS}" font-size="40" font-weight="800" letter-spacing="-0.6" fill="url(#name-grad)">Pritam Kumar Nath</text>

      <!-- Accent rule -->
      <line x1="44" y1="154" x2="480" y2="154" stroke="#1e2942" stroke-width="1.4"/>
      <line x1="44" y1="154" x2="210" y2="154" stroke="#22d3ee" stroke-width="2" filter="url(#glow-soft)">
        <animate attributeName="x2" values="120;360;120" dur="5.5s" repeatCount="indefinite"/>
      </line>

      <!-- Role tagline -->
      <text x="44" y="175" font-family="{FONT_SANS}" font-size="13.5" font-weight="500" fill="#94a3b8" letter-spacing="0.2">Full-Stack Engineer  ·  TypeScript &amp; Next.js  ·  DSA in C++</text>

      <!-- Terminal typewriter box -->
      <rect x="34" y="182" width="466" height="32" rx="6" fill="#060912" fill-opacity="0.88" stroke="#1e2942" stroke-width="1"/>
      {"".join(type_lines)}

      <!-- Subtle floating status tag -->
      <text x="44" y="236" font-family="{FONT_MONO}" font-size="10" fill="#64748b" letter-spacing="0.6">STATUS: <tspan fill="#34d399">BUILDING &amp; SHIPPING</tspan>   ·   INDIA (IST +05:30)</text>
    </g>

    <!-- Bottom Telemetry Readout Strip -->
    <g font-family="{FONT_MONO}">
      <!-- Chip 1 -->
      <rect x="34" y="264" width="142" height="30" rx="5" fill="#0b1120" stroke="#1e2942" stroke-width="1"/>
      <text x="46" y="276" font-size="8.2" fill="#64748b" letter-spacing="1">PUBLIC REPOS</text>
      <text x="46" y="288" font-size="11.5" font-weight="700" fill="#f1f5f9">{public_repos}</text>
      <circle cx="161" cy="279" r="3" fill="#22d3ee" class="pulse-live"/>

      <!-- Chip 2 -->
      <rect x="188" y="264" width="160" height="30" rx="5" fill="#0b1120" stroke="#1e2942" stroke-width="1"/>
      <text x="200" y="276" font-size="8.2" fill="#64748b" letter-spacing="1">CONTRIBS / 12M</text>
      <text x="200" y="288" font-size="11.5" font-weight="700" fill="#34d399">{total_contribs}</text>
      <circle cx="333" cy="279" r="3" fill="#34d399" class="pulse-live"/>

      <!-- Chip 3 -->
      <rect x="360" y="264" width="178" height="30" rx="5" fill="#0b1120" stroke="#1e2942" stroke-width="1"/>
      <text x="372" y="276" font-size="8.2" fill="#64748b" letter-spacing="1">PRIMARY STACK</text>
      <text x="372" y="288" font-size="11.5" font-weight="700" fill="#c4b5fd">{esc(primary_lang)}</text>
      <circle cx="523" cy="279" r="3" fill="#8b5cf6" class="pulse-live"/>

      <!-- Chip 4 -->
      <rect x="550" y="264" width="150" height="30" rx="5" fill="#0b1120" stroke="#1e2942" stroke-width="1"/>
      <text x="562" y="276" font-size="8.2" fill="#64748b" letter-spacing="1">ON GITHUB SINCE</text>
      <text x="562" y="288" font-size="11.5" font-weight="700" fill="#fbbf24">{esc(since_label)}</text>
      <circle cx="685" cy="279" r="3" fill="#fbbf24" class="pulse-live"/>

      <!-- Live signal equalizer -->
      <text x="716" y="283" font-size="8.2" fill="#475569" letter-spacing="1">SIGNAL</text>
      {"".join(eq_bars)}
    </g>

    <!-- Outer border & HUD reticle corners -->
    <rect x="1.5" y="1.5" width="897" height="307" rx="14" stroke="#1e2942" stroke-width="1.2"/>
    {corner_brackets(10, 10, 880, 290, size=14, color="#22d3ee", opacity=0.75, sw=1.6)}
  </g>
</svg>
'''


def render_divider_pulse() -> str:
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="900" height="28" viewBox="0 0 900 28" fill="none" role="img" aria-label="Animated Signal Pulse Divider">
  <defs>
    <linearGradient id="div-base" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#1e2942" stop-opacity="0"/>
      <stop offset="20%" stop-color="#1e2942"/>
      <stop offset="50%" stop-color="#334155"/>
      <stop offset="80%" stop-color="#1e2942"/>
      <stop offset="100%" stop-color="#1e2942" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="div-l" x1="100%" y1="0%" x2="0%" y2="0%">
      <stop offset="0%" stop-color="#22d3ee"/>
      <stop offset="100%" stop-color="#22d3ee" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="div-r" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#8b5cf6"/>
      <stop offset="100%" stop-color="#8b5cf6" stop-opacity="0"/>
    </linearGradient>
    <filter id="div-glow" x="-40%" y="-200%" width="180%" height="500%">
      <feGaussianBlur stdDeviation="2.5" result="b"/>
      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
  </defs>
  <line x1="20" y1="14" x2="880" y2="14" stroke="url(#div-base)" stroke-width="1"/>
  <!-- Outward pulsing beams -->
  <rect x="444" y="12.8" width="0" height="2.4" rx="1.2" fill="url(#div-l)" filter="url(#div-glow)">
    <animate attributeName="x" values="444;160;20" dur="3.6s" repeatCount="indefinite"/>
    <animate attributeName="width" values="0;110;0" dur="3.6s" repeatCount="indefinite"/>
    <animate attributeName="opacity" values="0;1;0" dur="3.6s" repeatCount="indefinite"/>
  </rect>
  <rect x="456" y="12.8" width="0" height="2.4" rx="1.2" fill="url(#div-r)" filter="url(#div-glow)">
    <animate attributeName="x" values="456;630;880" dur="3.6s" repeatCount="indefinite"/>
    <animate attributeName="width" values="0;110;0" dur="3.6s" repeatCount="indefinite"/>
    <animate attributeName="opacity" values="0;1;0" dur="3.6s" repeatCount="indefinite"/>
  </rect>
  <!-- Center diamond reticle -->
  <polygon points="450,6 458,14 450,22 442,14" fill="#0a0f1d" stroke="#22d3ee" stroke-width="1.4" filter="url(#div-glow)"/>
  <circle cx="450" cy="14" r="2.2" fill="#c4b5fd">
    <animate attributeName="opacity" values="1;0.35;1" dur="2.2s" repeatCount="indefinite"/>
  </circle>
  <circle cx="424" cy="14" r="1.5" fill="#22d3ee" opacity="0.5"/>
  <circle cx="476" cy="14" r="1.5" fill="#8b5cf6" opacity="0.5"/>
</svg>
'''


def render_telemetry_terminal(data: dict) -> str:
    monthly = data.get("monthly") or []
    max_m = max((m["count"] for m in monthly), default=1) or 1
    weekday = data.get("weekday") or [0] * 7
    wd_labels = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    max_wd = max(weekday, default=1) or 1

    # Right-pane 12-month bar chart inside x=478..864, baseline y=206, max height 68
    bars_svg = []
    n_months = len(monthly) or 1
    chart_x = 478
    chart_w = 384
    slot_w = chart_w / n_months
    bar_w = min(20.0, slot_w * 0.62)
    base_y = 204
    max_bh = 62

    for idx, m in enumerate(monthly):
        cnt = int(m["count"])
        bh = max(4.0, (cnt / max_m) * max_bh) if cnt > 0 else 2.5
        bx = chart_x + idx * slot_w + (slot_w - bar_w) / 2
        by = base_y - bh
        is_peak = cnt == max_m and cnt > 0
        fill = "url(#bar-peak)" if is_peak else "url(#bar-grad)"
        wave_begin = f"{0.22 * idx:.2f}s"
        label_col = "#22d3ee" if is_peak else "#94a3b8"
        bars_svg.append(
            f'<g>'
            f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="2.5" fill="{fill}" opacity="0.92">'
            f'<animate attributeName="opacity" values="0.72;1;0.72" dur="3.4s" begin="{wave_begin}" repeatCount="indefinite"/>'
            f'</rect>'
            f'<text x="{bx + bar_w / 2:.1f}" y="{by - 4:.1f}" text-anchor="middle" font-family="{FONT_MONO}" font-size="7.6" fill="{label_col}">'
            f'{cnt}'
            f'</text>'
            f'<text x="{bx + bar_w / 2:.1f}" y="{base_y + 12}" text-anchor="middle" font-family="{FONT_MONO}" font-size="7.8" fill="#64748b">{esc(m["label"])}</text>'
            f'</g>'
        )

    # Day-of-week spline sparkline inside x=492..848, y=244..276
    sp_x0, sp_x1 = 492, 848
    sp_top, sp_bot = 244, 276
    pts = []
    for i, val in enumerate(weekday):
        px = sp_x0 + (sp_x1 - sp_x0) * (i / 6.0)
        py = sp_bot - (val / max_wd) * (sp_bot - sp_top)
        pts.append((px, py, wd_labels[i], val))

    # Build smooth cubic Bezier curve
    path_d = f"M {pts[0][0]:.1f} {pts[0][1]:.1f}"
    for i in range(len(pts) - 1):
        x0, y0 = pts[i][0], pts[i][1]
        x1, y1 = pts[i + 1][0], pts[i + 1][1]
        mx = (x0 + x1) / 2
        path_d += f" C {mx:.1f} {y0:.1f}, {mx:.1f} {y1:.1f}, {x1:.1f} {y1:.1f}"
    area_d = f"{path_d} L {pts[-1][0]:.1f} {sp_bot + 4} L {pts[0][0]:.1f} {sp_bot + 4} Z"

    wd_dots = []
    for px, py, lbl, val in pts:
        is_best = val == max_wd and val > 0
        col = "#34d399" if is_best else "#8b5cf6"
        r = "3.6" if is_best else "2.4"
        wd_dots.append(
            f'<circle cx="{px:.1f}" cy="{py:.1f}" r="{r}" fill="{col}" stroke="#0a0f1d" stroke-width="1"/>'
            f'<text x="{px:.1f}" y="{sp_bot + 16}" text-anchor="middle" font-family="{FONT_MONO}" font-size="7.8" fill="{"#34d399" if is_best else "#64748b"}">{lbl}</text>'
        )

    best_wd_idx = weekday.index(max_wd) if max_wd > 0 else 5
    best_wd_name = wd_labels[best_wd_idx]

    # Left terminal pane lines (with staggered fade/slide reveal)
    term_rows = [
        ('handle',   '"@pritu761"',                                  '#67e8f9'),
        ('name',     '"Pritam Kumar Nath"',                          '#f1f5f9'),
        ('origin',   '"India  //  IST +05:30"',                      '#cbd5e1'),
        ('role',     '"Full-Stack Developer & Problem Solver"',      '#a78bfa'),
        ('stack',    '["TypeScript", "Next.js", "Node", "Postgres"]', '#34d399'),
        ('systems',  '["C++", "DSA", "AST Tooling", "SIH Builds"]',  '#fbbf24'),
        ('bio',      '"Nothing So Serious !!!!"',                    '#f472b6'),
        ('status',   '"Shipping real apps, one commit at a time"',   '#6ee7b7'),
    ]
    term_svg = []
    for idx, (key, val, col) in enumerate(term_rows):
        ry = 112 + idx * 22
        pulse_begin = f"{0.35 * idx:.2f}s"
        term_svg.append(
            f'<g>'
            f'<circle cx="24" cy="{ry - 3.5}" r="1.6" fill="{col}" opacity="0.55">'
            f'<animate attributeName="opacity" values="0.25;0.95;0.25" dur="3.6s" begin="{pulse_begin}" repeatCount="indefinite"/>'
            f'</circle>'
            f'<text x="34" y="{ry}" font-family="{FONT_MONO}" font-size="10.6" fill="#64748b">{esc(key):<9}</text>'
            f'<text x="102" y="{ry}" font-family="{FONT_MONO}" font-size="10.6" fill="#475569">=</text>'
            f'<text x="116" y="{ry}" font-family="{FONT_MONO}" font-size="10.6" fill="{col}">{esc(val)}</text>'
            f'</g>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="900" height="332" viewBox="0 0 900 332" fill="none" role="img" aria-label="Terminal Dossier and Live GitHub Telemetry">
  <title>whoami.sh &amp; 12-Month GitHub Signal Matrix — @pritu761</title>
  <defs>
    <linearGradient id="tm-bg" x1="0" y1="0" x2="900" y2="332" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#070a13"/>
      <stop offset="100%" stop-color="#0c1020"/>
    </linearGradient>
    <linearGradient id="bar-grad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#8b5cf6"/>
      <stop offset="100%" stop-color="#3b2678" stop-opacity="0.7"/>
    </linearGradient>
    <linearGradient id="bar-peak" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#22d3ee"/>
      <stop offset="100%" stop-color="#0e7490"/>
    </linearGradient>
    <linearGradient id="spark-line" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#22d3ee"/>
      <stop offset="55%" stop-color="#8b5cf6"/>
      <stop offset="100%" stop-color="#34d399"/>
    </linearGradient>
    <linearGradient id="spark-area" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#8b5cf6" stop-opacity="0.28"/>
      <stop offset="100%" stop-color="#8b5cf6" stop-opacity="0"/>
    </linearGradient>
    <filter id="tm-glow" x="-60%" y="-60%" width="220%" height="220%">
      <feGaussianBlur stdDeviation="2.8" result="b"/>
      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
    <style>
      .blink {{ animation: curBlink 1.05s step-end infinite; }}
      .pulse-dot {{ animation: dotPulse 2s ease-in-out infinite; }}
      @keyframes curBlink {{ 0%, 49% {{ opacity: 1; }} 50%, 100% {{ opacity: 0; }} }}
      @keyframes dotPulse {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.35; }} }}
    </style>
  </defs>

  <!-- LEFT PANE: Terminal Dossier -->
  <g>
    <rect x="10" y="10" width="434" height="312" rx="12" fill="url(#tm-bg)" stroke="#1e2942" stroke-width="1.2"/>
    <!-- Window titlebar -->
    <path d="M 22 10 H 432 A 12 12 0 0 1 444 22 V 44 H 10 V 22 A 12 12 0 0 1 22 10 Z" fill="#0d1324"/>
    <line x1="10" y1="44" x2="444" y2="44" stroke="#1e2942" stroke-width="1"/>
    <circle cx="30" cy="27" r="5" fill="#f43f5e" opacity="0.88"/>
    <circle cx="48" cy="27" r="5" fill="#fbbf24" opacity="0.88"/>
    <circle cx="66" cy="27" r="5" fill="#34d399" opacity="0.88"/>
    <text x="227" y="31" text-anchor="middle" font-family="{FONT_MONO}" font-size="10.5" fill="#94a3b8" letter-spacing="0.6">~/pritu761/whoami.toml</text>

    <!-- Executed prompt line -->
    <text x="30" y="72" font-family="{FONT_MONO}" font-size="11.2">
      <tspan fill="#34d399" font-weight="700">➜</tspan>
      <tspan fill="#22d3ee" font-weight="600"> ~/pritu761</tspan>
      <tspan fill="#94a3b8"> cat profile.toml</tspan>
    </text>
    <line x1="28" y1="84" x2="424" y2="84" stroke="#1e2942" stroke-width="1" stroke-dasharray="4 4"/>

    {"".join(term_svg)}

    <!-- Bottom active prompt with blinking cursor -->
    <line x1="28" y1="286" x2="424" y2="286" stroke="#1e2942" stroke-width="1"/>
    <text x="30" y="306" font-family="{FONT_MONO}" font-size="10.8">
      <tspan fill="#34d399" font-weight="700">➜</tspan>
      <tspan fill="#22d3ee"> ~/pritu761</tspan>
      <tspan fill="#64748b"> git status --short</tspan>
      <tspan fill="#a78bfa">  # ready to build</tspan>
    </text>
    <rect class="blink" x="342" y="295" width="7" height="13" rx="1" fill="#22d3ee"/>
    {corner_brackets(16, 16, 422, 300, size=10, color="#22d3ee", opacity=0.45, sw=1.2)}
  </g>

  <!-- RIGHT PANE: Real GitHub Signal Matrix -->
  <g>
    <rect x="456" y="10" width="434" height="312" rx="12" fill="url(#tm-bg)" stroke="#1e2942" stroke-width="1.2"/>
    <path d="M 468 10 H 878 A 12 12 0 0 1 890 22 V 44 H 456 V 22 A 12 12 0 0 1 468 10 Z" fill="#0d1324"/>
    <line x1="456" y1="44" x2="890" y2="44" stroke="#1e2942" stroke-width="1"/>
    <circle class="pulse-dot" cx="478" cy="27" r="3.6" fill="#22d3ee" filter="url(#tm-glow)"/>
    <text x="490" y="31" font-family="{FONT_MONO}" font-size="10.5" fill="#e2e8f0" font-weight="600" letter-spacing="0.8">SIGNAL MATRIX // 12M</text>
    <text x="870" y="31" text-anchor="end" font-family="{FONT_MONO}" font-size="9.5" fill="#64748b">AUTO-SYNC</text>

    <!-- 4 Real KPI Tiles -->
    <g font-family="{FONT_MONO}">
      <rect x="474" y="56" width="93" height="52" rx="7" fill="#0b1120" stroke="#1e2942" stroke-width="1"/>
      <text x="484" y="72" font-size="8.2" fill="#64748b" letter-spacing="0.8">CONTRIBS</text>
      <text x="484" y="96" font-size="20" font-weight="800" fill="#22d3ee">{data["total_contribs"]}</text>

      <rect x="576" y="56" width="93" height="52" rx="7" fill="#0b1120" stroke="#1e2942" stroke-width="1"/>
      <text x="586" y="72" font-size="8.2" fill="#64748b" letter-spacing="0.8">ACTIVE DAYS</text>
      <text x="586" y="96" font-size="20" font-weight="800" fill="#a78bfa">{data["active_days"]}</text>

      <rect x="678" y="56" width="93" height="52" rx="7" fill="#0b1120" stroke="#1e2942" stroke-width="1"/>
      <text x="688" y="72" font-size="8.2" fill="#64748b" letter-spacing="0.8">MAX STREAK</text>
      <text x="688" y="96" font-size="20" font-weight="800" fill="#34d399">{data["longest_streak"]}d</text>

      <rect x="780" y="56" width="93" height="52" rx="7" fill="#0b1120" stroke="#1e2942" stroke-width="1"/>
      <text x="790" y="72" font-size="8.2" fill="#64748b" letter-spacing="0.8">PEAK DAY</text>
      <text x="790" y="96" font-size="20" font-weight="800" fill="#fbbf24">{data["peak_count"]}</text>
    </g>

    <!-- 12-month contribution bar chart -->
    <text x="476" y="128" font-family="{FONT_MONO}" font-size="9" fill="#94a3b8" letter-spacing="0.8">MONTHLY CADENCE</text>
    <text x="872" y="128" text-anchor="end" font-family="{FONT_MONO}" font-size="8.6" fill="#fbbf24">Peak: {esc(data["peak_label"])}</text>
    <line x1="474" y1="204" x2="872" y2="204" stroke="#1e2942" stroke-width="1"/>
    <line x1="474" y1="173" x2="872" y2="173" stroke="#162033" stroke-width="0.7" stroke-dasharray="3 4"/>
    <line x1="474" y1="142" x2="872" y2="142" stroke="#162033" stroke-width="0.7" stroke-dasharray="3 4"/>
    {"".join(bars_svg)}

    <!-- Weekly rhythm spline with traveling glowing beacon -->
    <text x="476" y="238" font-family="{FONT_MONO}" font-size="9" fill="#94a3b8" letter-spacing="0.8">WEEKLY RHYTHM</text>
    <text x="872" y="238" text-anchor="end" font-family="{FONT_MONO}" font-size="8.6" fill="#34d399">Top day: {best_wd_name}</text>
    <path d="{area_d}" fill="url(#spark-area)"/>
    <path id="wd-curve" d="{path_d}" stroke="url(#spark-line)" stroke-width="2.1" fill="none" stroke-linecap="round"/>
    {"".join(wd_dots)}
    <circle r="4" fill="#22d3ee" filter="url(#tm-glow)">
      <animateMotion dur="5s" repeatCount="indefinite" rotate="auto">
        <mpath href="#wd-curve"/>
      </animateMotion>
    </circle>

    <!-- Footer sync note -->
    <text x="673" y="309" text-anchor="middle" font-family="{FONT_MONO}" font-size="7.8" fill="#64748b" letter-spacing="0.5">SYNCED {esc(data["updated_at"])} · PUBLIC REPOS: {data["public_repos"]} · STARS: {data["total_stars"]} · FOLLOWERS: {data["followers"]}</text>
    {corner_brackets(462, 16, 422, 300, size=10, color="#8b5cf6", opacity=0.45, sw=1.2)}
  </g>
</svg>
'''


def chip_grid(items: list[tuple[str, str]], x0: float, y0: float, col_w: float, row_h: float, cols: int, accent: str) -> str:
    parts = []
    for idx, (glyph, label) in enumerate(items):
        col = idx % cols
        row = idx // cols
        cx = x0 + col * (col_w + 8)
        cy = y0 + row * (row_h + 8)
        parts.append(
            f'<g>'
            f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{col_w:.1f}" height="{row_h:.1f}" rx="5.5" fill="#070b14" stroke="#1e2942" stroke-width="1"/>'
            f'<rect x="{cx:.1f}" y="{cy + 4:.1f}" width="2.4" height="{row_h - 8:.1f}" rx="1" fill="{accent}" opacity="0.85"/>'
            f'<text x="{cx + 10:.1f}" y="{cy + 16:.1f}" font-family="{FONT_MONO}" font-size="9.5" font-weight="700" fill="{accent}">{esc(glyph)}</text>'
            f'<text x="{cx + 34:.1f}" y="{cy + 16:.1f}" font-family="{FONT_SANS}" font-size="10.5" font-weight="500" fill="#e2e8f0">{esc(label)}</text>'
            f'</g>'
        )
    return "".join(parts)


def render_tech_constellation(data: dict) -> str:
    langs = data.get("languages") or []
    total_lang_repos = sum(cnt for _, cnt in langs) or 1

    frontend = [
        ("TS", "TypeScript"), ("JS", "JavaScript"),
        ("RX", "React"), ("NX", "Next.js"),
        ("TW", "Tailwind"), ("UI", "HTML/CSS"),
        ("MU", "MUI"), ("FG", "Figma"),
    ]
    backend = [
        ("ND", "Node.js"), ("EX", "Express"),
        ("FZ", "Fastify"), ("PG", "PostgreSQL"),
        ("DZ", "Drizzle"), ("PR", "Prisma"),
        ("MG", "MongoDB"), ("PY", "Python"),
    ]
    systems = [
        ("C+", "C++"), ("CC", "C"),
        ("PL", "Prolog"), ("GT", "Git/GitHub"),
        ("DK", "Docker"), ("VC", "Vercel"),
        ("FB", "Firebase"), ("AW", "AWS"),
    ]

    # Primary language distribution bar (accurate by repo count)
    bar_x = 34
    bar_w = 832
    bar_y = 224
    bar_h = 14
    seg_x = bar_x
    segs = []
    legend = []
    leg_x = 34

    for idx, (lname, cnt) in enumerate(langs[:6]):
        frac = cnt / total_lang_repos
        sw = max(8.0, frac * bar_w)
        if idx == len(langs[:6]) - 1:
            sw = max(8.0, (bar_x + bar_w) - seg_x)
        color = LANG_COLORS.get(lname, LANG_COLORS["Other"])
        segs.append(
            f'<rect x="{seg_x:.1f}" y="{bar_y}" width="{sw:.1f}" height="{bar_h}" fill="{color}" opacity="0.92">'
            f'<animate attributeName="opacity" values="0.78;1;0.78" dur="{3.2 + idx * 0.4:.1f}s" repeatCount="indefinite"/>'
            f'</rect>'
        )
        pct = round(frac * 100)
        legend.append(
            f'<circle cx="{leg_x + 4:.1f}" cy="254" r="3.6" fill="{color}"/>'
            f'<text x="{leg_x + 13:.1f}" y="257.5" font-family="{FONT_MONO}" font-size="10" fill="#cbd5e1">'
            f'{esc(lname)} <tspan fill="#64748b">{cnt} ({pct}%)</tspan></text>'
        )
        leg_x += 138 + (len(lname) - 5) * 4.2
        seg_x += sw

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="900" height="278" viewBox="0 0 900 278" fill="none" role="img" aria-label="Tech Constellation and Language Distribution">
  <title>Stack Constellation &amp; Language Breakdown — @pritu761</title>
  <defs>
    <linearGradient id="tc-bg" x1="0" y1="0" x2="900" y2="278" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#060911"/>
      <stop offset="50%" stop-color="#0a0f1e"/>
      <stop offset="100%" stop-color="#0d0c1f"/>
    </linearGradient>
    <clipPath id="lang-bar-clip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="7"/>
    </clipPath>
    <filter id="tc-glow" x="-60%" y="-60%" width="220%" height="220%">
      <feGaussianBlur stdDeviation="2.6" result="b"/>
      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
    <style>
      .bus-flow {{ stroke-dasharray: 6 6; animation: busMove 1.6s linear infinite; }}
      .bus-flow-slow {{ stroke-dasharray: 6 6; animation: busMove 2.2s linear infinite; }}
      @keyframes busMove {{ from {{ stroke-dashoffset: 24; }} to {{ stroke-dashoffset: 0; }} }}
    </style>
  </defs>

  <rect x="2" y="2" width="896" height="274" rx="14" fill="url(#tc-bg)" stroke="#1e2942" stroke-width="1.2"/>

  <!-- Header row -->
  <text x="34" y="28" font-family="{FONT_MONO}" font-size="10.2" font-weight="600" fill="#94a3b8" letter-spacing="1.4">STACK CONSTELLATION // ACTIVE NODES</text>
  <text x="866" y="28" text-anchor="end" font-family="{FONT_MONO}" font-size="9.5" fill="#475569" letter-spacing="1">3 CLUSTERS · 24 TECHNOLOGIES</text>

  <!-- Animated energy buses between clusters -->
  <path id="bus-1" d="M 278 118 C 292 118, 294 118, 308 118" stroke="#22d3ee" stroke-width="1.6" class="bus-flow" opacity="0.7"/>
  <path id="bus-2" d="M 592 118 C 606 118, 608 118, 622 118" stroke="#8b5cf6" stroke-width="1.6" class="bus-flow-slow" opacity="0.7"/>
  <circle r="3" fill="#22d3ee" filter="url(#tc-glow)">
    <animateMotion dur="1.8s" repeatCount="indefinite"><mpath href="#bus-1"/></animateMotion>
  </circle>
  <circle r="3" fill="#a78bfa" filter="url(#tc-glow)">
    <animateMotion dur="2.1s" repeatCount="indefinite"><mpath href="#bus-2"/></animateMotion>
  </circle>

  <!-- Cluster 01: Frontend -->
  <rect x="26" y="42" width="252" height="150" rx="10" fill="#0b1120" stroke="#1e2942" stroke-width="1.1"/>
  <rect x="26" y="42" width="252" height="26" rx="10" fill="#0c1829"/>
  <rect x="26" y="56" width="252" height="12" fill="#0c1829"/>
  <circle cx="42" cy="55" r="3.4" fill="#22d3ee" filter="url(#tc-glow)"/>
  <text x="53" y="58.5" font-family="{FONT_MONO}" font-size="9.5" font-weight="700" fill="#67e8f9" letter-spacing="1.1">01 // FRONTEND</text>
  {chip_grid(frontend, 40, 76, 108, 22, 2, "#22d3ee")}

  <!-- Cluster 02: Backend & Data -->
  <rect x="308" y="42" width="284" height="150" rx="10" fill="#0b1120" stroke="#1e2942" stroke-width="1.1"/>
  <rect x="308" y="42" width="284" height="26" rx="10" fill="#16112a"/>
  <rect x="308" y="56" width="284" height="12" fill="#16112a"/>
  <circle cx="324" cy="55" r="3.4" fill="#8b5cf6" filter="url(#tc-glow)"/>
  <text x="335" y="58.5" font-family="{FONT_MONO}" font-size="9.5" font-weight="700" fill="#c4b5fd" letter-spacing="1.1">02 // BACKEND &amp; DATA</text>
  {chip_grid(backend, 322, 76, 124, 22, 2, "#8b5cf6")}

  <!-- Cluster 03: Systems & Tooling -->
  <rect x="622" y="42" width="252" height="150" rx="10" fill="#0b1120" stroke="#1e2942" stroke-width="1.1"/>
  <rect x="622" y="42" width="252" height="26" rx="10" fill="#0a1f1b"/>
  <rect x="622" y="56" width="252" height="12" fill="#0a1f1b"/>
  <circle cx="638" cy="55" r="3.4" fill="#34d399" filter="url(#tc-glow)"/>
  <text x="649" y="58.5" font-family="{FONT_MONO}" font-size="9.5" font-weight="700" fill="#6ee7b7" letter-spacing="1.1">03 // SYSTEMS &amp; OPS</text>
  {chip_grid(systems, 636, 76, 108, 22, 2, "#34d399")}

  <!-- Primary language distribution bar -->
  <text x="34" y="215" font-family="{FONT_MONO}" font-size="9.2" fill="#94a3b8" letter-spacing="1">OWN PUBLIC REPOS BY PRIMARY LANGUAGE</text>
  <text x="866" y="215" text-anchor="end" font-family="{FONT_MONO}" font-size="8.6" fill="#64748b">{total_lang_repos} language-tagged repos</text>
  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="7" fill="#131c2e"/>
  <g clip-path="url(#lang-bar-clip)">
    {"".join(segs)}
  </g>
  {"".join(legend)}

  {corner_brackets(10, 10, 880, 258, size=12, color="#22d3ee", opacity=0.55, sw=1.4)}
</svg>
'''


def render_project_card(
    slug: str,
    title: str,
    eyebrow: str,
    line1: str,
    line2: str,
    stack: list[str],
    accent: str,
    badge_text: str,
    badge_color: str,
    schematic_svg: str,
) -> str:
    chips = []
    cx = 22
    for item in stack:
        cw = max(48.0, len(item) * 6.4 + 18)
        chips.append(
            f'<rect x="{cx:.1f}" y="136" width="{cw:.1f}" height="21" rx="4.5" fill="#0d1426" stroke="#1e2942" stroke-width="1"/>'
            f'<text x="{cx + cw / 2:.1f}" y="150" text-anchor="middle" font-family="{FONT_MONO}" font-size="9" fill="#cbd5e1">{esc(item)}</text>'
        )
        cx += cw + 7

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="436" height="176" viewBox="0 0 436 176" fill="none" role="img" aria-label="{esc(title)} project card">
  <title>{esc(title)} ({esc(slug)})</title>
  <defs>
    <linearGradient id="pc-{esc(slug)}-bg" x1="0" y1="0" x2="436" y2="176" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#070b14"/>
      <stop offset="100%" stop-color="#0d1224"/>
    </linearGradient>
    <radialGradient id="pc-{esc(slug)}-glow" cx="0.88" cy="0.28" r="0.52">
      <stop offset="0%" stop-color="{accent}" stop-opacity="0.22"/>
      <stop offset="100%" stop-color="{accent}" stop-opacity="0"/>
    </radialGradient>
    <filter id="pc-{esc(slug)}-f" x="-60%" y="-60%" width="220%" height="220%">
      <feGaussianBlur stdDeviation="2.4" result="b"/>
      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
    <style>
      .blink-p {{ animation: bp 2s ease-in-out infinite; }}
      @keyframes bp {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.35; }} }}
    </style>
  </defs>
  <rect x="1.5" y="1.5" width="433" height="173" rx="12" fill="url(#pc-{esc(slug)}-bg)" stroke="#1e2942" stroke-width="1.2"/>
  <rect x="1.5" y="1.5" width="433" height="173" rx="12" fill="url(#pc-{esc(slug)}-glow)"/>

  <!-- Animated top laser border accent -->
  <line x1="22" y1="1.5" x2="170" y2="1.5" stroke="{accent}" stroke-width="2" stroke-linecap="round">
    <animate attributeName="x1" values="22;240;22" dur="6.5s" repeatCount="indefinite"/>
    <animate attributeName="x2" values="140;390;140" dur="6.5s" repeatCount="indefinite"/>
  </line>

  <!-- Eyebrow & live badge -->
  <text x="22" y="29" font-family="{FONT_MONO}" font-size="9.2" fill="{accent}" font-weight="600" letter-spacing="1.1">{esc(eyebrow)}</text>
  <g>
    <rect x="330" y="15" width="84" height="20" rx="10" fill="#0b1120" stroke="{badge_color}" stroke-opacity="0.55" stroke-width="1"/>
    <circle class="blink-p" cx="343" cy="25" r="2.8" fill="{badge_color}" filter="url(#pc-{esc(slug)}-f)"/>
    <text x="352" y="28.5" font-family="{FONT_MONO}" font-size="8.5" font-weight="700" fill="{badge_color}">{esc(badge_text)}</text>
  </g>

  <!-- Title & description -->
  <text x="22" y="60" font-family="{FONT_SANS}" font-size="19.5" font-weight="800" fill="#f8fafc" letter-spacing="-0.2">{esc(title)}</text>
  <text x="22" y="80" font-family="{FONT_MONO}" font-size="9.5" fill="#64748b">github.com/pritu761/{esc(slug)}</text>
  <text x="22" y="102" font-family="{FONT_SANS}" font-size="11.5" fill="#cbd5e1">{esc(line1)}</text>
  <text x="22" y="119" font-family="{FONT_SANS}" font-size="11.5" fill="#94a3b8">{esc(line2)}</text>

  <!-- Bespoke animated miniature schematic -->
  <g transform="translate(330, 52)">
    {schematic_svg}
  </g>

  <!-- Tech stack chips -->
  {"".join(chips)}

  <!-- Subtle arrow -->
  <text x="412" y="151" text-anchor="end" font-family="{FONT_MONO}" font-size="13" font-weight="700" fill="{accent}">↗</text>
  {corner_brackets(8, 8, 420, 160, size=9, color=accent, opacity=0.55, sw=1.2)}
</svg>
'''


def render_featured_cards(data: dict) -> dict[str, str]:
    meta = data.get("featured_meta") or {}
    lms_stars = (meta.get("LMS_SIH") or {}).get("stars", 2)

    schem_radar = '''
    <rect x="0" y="0" width="82" height="66" rx="8" fill="#060a14" stroke="#1e2942" stroke-width="1"/>
    <circle cx="41" cy="33" r="22" stroke="#22d3ee" stroke-opacity="0.35" stroke-width="1"/>
    <circle cx="41" cy="33" r="12" stroke="#22d3ee" stroke-opacity="0.5" stroke-width="0.9" stroke-dasharray="3 3"/>
    <g>
      <animateTransform attributeName="transform" type="rotate" from="0 41 33" to="360 41 33" dur="4s" repeatCount="indefinite"/>
      <path d="M 41 33 L 41 11 A 22 22 0 0 1 58 19 Z" fill="#22d3ee" fill-opacity="0.26"/>
      <line x1="41" y1="33" x2="41" y2="11" stroke="#22d3ee" stroke-width="1.8"/>
    </g>
    <circle cx="41" cy="33" r="3" fill="#22d3ee"/>
    <circle cx="53" cy="24" r="2.2" fill="#34d399">
      <animate attributeName="opacity" values="0.2;1;0.2" dur="2s" repeatCount="indefinite"/>
    </circle>
    <circle cx="29" cy="40" r="2" fill="#fbbf24">
      <animate attributeName="opacity" values="1;0.2;1" dur="2.6s" repeatCount="indefinite"/>
    </circle>
    '''

    schem_bars = '''
    <rect x="0" y="0" width="82" height="66" rx="8" fill="#060a14" stroke="#1e2942" stroke-width="1"/>
    <line x1="12" y1="52" x2="70" y2="52" stroke="#334155" stroke-width="1"/>
    <rect x="14" y="34" width="10" height="18" rx="2" fill="#8b5cf6" opacity="0.75">
      <animate attributeName="height" values="18;30;18" dur="2.8s" repeatCount="indefinite"/>
      <animate attributeName="y" values="34;22;34" dur="2.8s" repeatCount="indefinite"/>
    </rect>
    <rect x="29" y="22" width="10" height="30" rx="2" fill="#a78bfa">
      <animate attributeName="height" values="30;16;30" dur="3.1s" repeatCount="indefinite"/>
      <animate attributeName="y" values="22;36;22" dur="3.1s" repeatCount="indefinite"/>
    </rect>
    <rect x="44" y="28" width="10" height="24" rx="2" fill="#22d3ee" opacity="0.9">
      <animate attributeName="height" values="24;36;24" dur="2.5s" repeatCount="indefinite"/>
      <animate attributeName="y" values="28;16;28" dur="2.5s" repeatCount="indefinite"/>
    </rect>
    <rect x="59" y="18" width="10" height="34" rx="2" fill="#34d399">
      <animate attributeName="height" values="34;24;34" dur="3.4s" repeatCount="indefinite"/>
      <animate attributeName="y" values="18;28;18" dur="3.4s" repeatCount="indefinite"/>
    </rect>
    '''

    schem_ast = '''
    <rect x="0" y="0" width="82" height="66" rx="8" fill="#060a14" stroke="#1e2942" stroke-width="1"/>
    <line x1="20" y1="20" x2="46" y2="33" stroke="#34d399" stroke-width="1.3" opacity="0.7" stroke-dasharray="3 3">
      <animate attributeName="stroke-dashoffset" from="12" to="0" dur="1.4s" repeatCount="indefinite"/>
    </line>
    <line x1="20" y1="48" x2="46" y2="33" stroke="#22d3ee" stroke-width="1.3" opacity="0.7" stroke-dasharray="3 3">
      <animate attributeName="stroke-dashoffset" from="12" to="0" dur="1.7s" repeatCount="indefinite"/>
    </line>
    <line x1="46" y1="33" x2="66" y2="20" stroke="#8b5cf6" stroke-width="1.3" opacity="0.7" stroke-dasharray="3 3">
      <animate attributeName="stroke-dashoffset" from="12" to="0" dur="1.5s" repeatCount="indefinite"/>
    </line>
    <line x1="46" y1="33" x2="66" y2="48" stroke="#34d399" stroke-width="1.3" opacity="0.7"/>
    <circle cx="20" cy="20" r="5" fill="#0b1120" stroke="#34d399" stroke-width="1.6"/>
    <circle cx="20" cy="48" r="5" fill="#0b1120" stroke="#22d3ee" stroke-width="1.6"/>
    <circle cx="46" cy="33" r="6.5" fill="#34d399">
      <animate attributeName="r" values="5.5;7;5.5" dur="2.2s" repeatCount="indefinite"/>
    </circle>
    <circle cx="66" cy="20" r="4.5" fill="#0b1120" stroke="#8b5cf6" stroke-width="1.6"/>
    <circle cx="66" cy="48" r="4.5" fill="#0b1120" stroke="#fbbf24" stroke-width="1.6"/>
    '''

    schem_wave = '''
    <rect x="0" y="0" width="82" height="66" rx="8" fill="#060a14" stroke="#1e2942" stroke-width="1"/>
    <path d="M 8 42 Q 20 18, 32 34 T 56 28 T 74 22" stroke="#fbbf24" stroke-width="2" fill="none" stroke-linecap="round">
      <animate attributeName="stroke-dasharray" values="10 80;90 0;10 80" dur="3.8s" repeatCount="indefinite"/>
    </path>
    <circle cx="32" cy="34" r="2.8" fill="#22d3ee"/>
    <circle cx="56" cy="28" r="2.8" fill="#8b5cf6"/>
    <circle cx="74" cy="22" r="3.4" fill="#fbbf24">
      <animate attributeName="r" values="2.8;4.2;2.8" dur="1.8s" repeatCount="indefinite"/>
    </circle>
    <line x1="10" y1="54" x2="72" y2="54" stroke="#1e2942" stroke-width="1.2"/>
    <line x1="10" y1="54" x2="54" y2="54" stroke="#fbbf24" stroke-width="1.8">
      <animate attributeName="x2" values="20;70;20" dur="3.5s" repeatCount="indefinite"/>
    </line>
    '''

    return {
        "card-proj-sih.svg": render_project_card(
            slug="proj_sih",
            title="AICTE Complaint Hub",
            eyebrow="SHIP 01 // GOVTECH",
            line1="Integrated institution grievance monitoring,",
            line2="collision prevention & statutory SLA tracking.",
            stack=["TypeScript", "Next.js", "Vercel"],
            accent="#22d3ee",
            badge_text="LIVE APP",
            badge_color="#34d399",
            schematic_svg=schem_radar,
        ),
        "card-fdr-setu.svg": render_project_card(
            slug="aicte-security-deposit-portal",
            title="FDR Setu",
            eyebrow="SHIP 02 // FINTECH PORTAL",
            line1="Security deposit & FDR lifecycle portal",
            line2="built for AICTE Regulation Bureau workflows.",
            stack=["Next.js", "Drizzle", "Neon PG"],
            accent="#8b5cf6",
            badge_text="LIVE APP",
            badge_color="#34d399",
            schematic_svg=schem_bars,
        ),
        "card-cartographer.svg": render_project_card(
            slug="Cartographer",
            title="Cartograph",
            eyebrow="SHIP 03 // DEVTOOLING",
            line1="AST-parsed dependency map & structural",
            line2="intelligence for TS & JS GitHub codebases.",
            stack=["TypeScript", "AST", "AI Explain"],
            accent="#34d399",
            badge_text="TOOLING",
            badge_color="#22d3ee",
            schematic_svg=schem_ast,
        ),
        "card-lms-sih.svg": render_project_card(
            slug="LMS_SIH",
            title="LMS Platform",
            eyebrow="SHIP 04 // SIH BUILD",
            line1="Full-stack learning management system",
            line2="engineered for Smart India Hackathon.",
            stack=["TypeScript", "Full-Stack", "Vercel"],
            accent="#fbbf24",
            badge_text=f"★ {lms_stars} LIVE",
            badge_color="#fbbf24",
            schematic_svg=schem_wave,
        ),
    }


def render_footer_hud() -> str:
    particles = [
        (72, 92, 2.3, "#22d3ee", 5.2, 0.0),
        (164, 102, 1.9, "#8b5cf6", 6.1, 0.7),
        (258, 96, 2.2, "#34d399", 5.8, 1.4),
        (366, 104, 1.8, "#22d3ee", 6.6, 0.3),
        (540, 100, 2.2, "#8b5cf6", 5.5, 1.1),
        (652, 94, 2.5, "#22d3ee", 6.2, 0.5),
        (742, 106, 2.0, "#fbbf24", 5.9, 1.9),
        (824, 90, 2.3, "#34d399", 5.4, 0.9),
    ]
    pt_svg = []
    for px, py, r, col, dur, delay in particles:
        pt_svg.append(
            f'<circle cx="{px}" cy="{py}" r="{r}" fill="{col}" opacity="0.5" filter="url(#ft-glow)">'
            f'<animate attributeName="cy" values="{py};{py - 68}" dur="{dur}s" begin="{delay}s" repeatCount="indefinite"/>'
            f'<animate attributeName="opacity" values="0;0.95;0" dur="{dur}s" begin="{delay}s" repeatCount="indefinite"/>'
            f'</circle>'
        )

    # Subtle perspective horizon lines converging toward center top
    grid_lines = []
    for gx in range(-100, 1050, 100):
        grid_lines.append(
            f'<line x1="450" y1="22" x2="{gx}" y2="124" stroke="#1e2942" stroke-width="0.7" opacity="0.45"/>'
        )
    for gy in (58, 76, 96, 114):
        grid_lines.append(
            f'<line x1="0" y1="{gy}" x2="900" y2="{gy}" stroke="#1e2942" stroke-width="0.7" opacity="0.4"/>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="900" height="124" viewBox="0 0 900 124" fill="none" role="img" aria-label="Animated Obsidian Terminal Footer">
  <title>EOF // Signal Locked — @pritu761</title>
  <defs>
    <linearGradient id="ft-bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#05070e"/>
      <stop offset="100%" stop-color="#0c1022"/>
    </linearGradient>
    <linearGradient id="ft-beam" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#22d3ee" stop-opacity="0"/>
      <stop offset="50%" stop-color="#22d3ee"/>
      <stop offset="100%" stop-color="#8b5cf6" stop-opacity="0"/>
    </linearGradient>
    <filter id="ft-glow" x="-30%" y="-80%" width="160%" height="260%">
      <feGaussianBlur stdDeviation="2.6" result="b"/>
      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
    <clipPath id="ft-clip">
      <rect x="2" y="2" width="896" height="120" rx="14"/>
    </clipPath>
  </defs>
  <g clip-path="url(#ft-clip)">
    <rect width="900" height="124" fill="url(#ft-bg)"/>
    {"".join(grid_lines)}
    {"".join(pt_svg)}

    <!-- Top glowing scanner sweep -->
    <rect x="-240" y="1" width="240" height="2.4" fill="url(#ft-beam)" filter="url(#ft-glow)">
      <animate attributeName="x" values="-240;900" dur="5.2s" repeatCount="indefinite"/>
    </rect>

    <!-- Center quote & signoff -->
    <text x="450" y="48" text-anchor="middle" font-family="{FONT_SANS}" font-size="14.5" font-weight="600" fill="#e2e8f0" letter-spacing="0.2">“Code with passion, debug with patience.”</text>
    <text x="450" y="70" text-anchor="middle" font-family="{FONT_MONO}" font-size="10.2" fill="#94a3b8" letter-spacing="1.2">PRITAM KUMAR NATH  ·  <tspan fill="#22d3ee">@PRITU761</tspan>  ·  <tspan fill="#a78bfa">ALWAYS BUILDING</tspan></text>

    <!-- Bottom EOF pill -->
    <rect x="304" y="86" width="292" height="24" rx="12" fill="#070c17" stroke="#1e2942" stroke-width="1"/>
    <circle cx="323" cy="98" r="3" fill="#34d399" filter="url(#ft-glow)">
      <animate attributeName="opacity" values="1;0.3;1" dur="2s" repeatCount="indefinite"/>
    </circle>
    <text x="456" y="101.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="9" font-weight="600" fill="#94a3b8" letter-spacing="1.2">EOF // SIGNAL LOCKED · THANKS</text>

    <rect x="1.5" y="1.5" width="897" height="121" rx="14" stroke="#1e2942" stroke-width="1.2"/>
    {corner_brackets(10, 10, 880, 104, size=10, color="#8b5cf6", opacity=0.65, sw=1.4)}
  </g>
</svg>
'''


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true", help="Use cached assets/telemetry-snapshot.json instead of fetching APIs")
    args = parser.parse_args()

    ASSETS.mkdir(parents=True, exist_ok=True)
    token = os.environ.get("GITHUB_TOKEN") or None

    if args.offline and SNAPSHOT_PATH.exists():
        data = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
        print(f"[info] loaded snapshot from {SNAPSHOT_PATH}")
    else:
        try:
            data = fetch_live_data(token)
            SNAPSHOT_PATH.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            print(f"[info] fetched live telemetry for {USERNAME} (contribs={data['total_contribs']}, repos={data['public_repos']})")
        except Exception as exc:
            print(f"[warn] live fetch failed ({exc}); falling back to snapshot", file=sys.stderr)
            if not SNAPSHOT_PATH.exists():
                raise
            data = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))

    outputs = {
        "hero-hud.svg": render_hero_hud(data),
        "divider-pulse.svg": render_divider_pulse(),
        "telemetry-terminal.svg": render_telemetry_terminal(data),
        "tech-constellation.svg": render_tech_constellation(data),
        "footer-hud.svg": render_footer_hud(),
    }
    outputs.update(render_featured_cards(data))

    for filename, svg in outputs.items():
        target = ASSETS / filename
        target.write_text(svg, encoding="utf-8")
        print(f"[ok] wrote {target.relative_to(ROOT)} ({len(svg)} bytes)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
