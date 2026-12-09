#!/usr/bin/env python3
"""生成 GitHub 个人主页自适应深浅主题的 Hero 与统计 Bento SVG 资源。"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import subprocess
import urllib.request
from collections import defaultdict
from pathlib import Path

USERNAME = "xtyooo"
GRAPHQL_ENDPOINT = "https://api.github.com/graphql"

# 过滤非核心业务/配置标记语言，使语言占比更准确反映开发主力栈
EXCLUDED_LANGUAGES = {
    "CSS",
    "HTML",
    "SCSS",
    "Less",
    "FreeMarker",
    "Makefile",
    "Batchfile",
    "PowerShell",
    "Dockerfile",
}

DEFAULT_LANG_COLORS = {
    "TypeScript": "#3178c6",
    "Go": "#00ADD8",
    "Java": "#b07219",
    "JavaScript": "#f1e05a",
    "Vue": "#41b883",
    "Python": "#3572A5",
    "Rust": "#dea584",
    "Other": "#8b949e",
}

SANS_FONT = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif"
MONO_FONT = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace"

THEMES = {
    "dark": {
        "card_bg": "#11161f",
        "border": "#242c37",
        "chip_bg": "#161d29",
        "chip_border": "#2a3441",
        "text_primary": "#f0f6fc",
        "text_secondary": "#8b949e",
        "text_muted": "#6e7681",
        "accent_start": "#60a5fa",
        "accent_end": "#818cf8",
        "status_dot": "#3fb950",
        "grid_dot": "#1e2633",
        "glow_opacity": "0.14",
        "motif_stroke": "#334155",
        "motif_accent": "#60a5fa",
        "bar_track": "#1a2230",
        "heatmap": ["#161d29", "#1d3557", "#2563eb", "#38bdf8", "#7dd3fc"],
    },
    "light": {
        "card_bg": "#fafbfc",
        "border": "#e1e7ee",
        "chip_bg": "#f1f5f9",
        "chip_border": "#dbe3ec",
        "text_primary": "#0f172a",
        "text_secondary": "#475569",
        "text_muted": "#64748b",
        "accent_start": "#2563eb",
        "accent_end": "#4f46e5",
        "status_dot": "#16a34a",
        "grid_dot": "#cbd5e1",
        "glow_opacity": "0.10",
        "motif_stroke": "#cbd5e1",
        "motif_accent": "#2563eb",
        "bar_track": "#e2e8f0",
        "heatmap": ["#eef2f6", "#bfdbfe", "#60a5fa", "#2563eb", "#1d4ed8"],
    },
}

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      totalRepositoryContributions
      contributionCalendar {
        totalContributions
        weeks {
          firstDay
          contributionDays {
            date
            contributionCount
            contributionLevel
          }
        }
      }
    }
    repositories(first: 100, isFork: false, privacy: PUBLIC, ownerAffiliations: OWNER) {
      totalCount
      nodes {
        name
        stargazerCount
        forkCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
              color
            }
          }
        }
      }
    }
  }
}
"""

LEVEL_INDEX = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
}


def get_github_token() -> str:
    """优先从环境变量读取 Token，回退到本机 gh CLI 登录凭证。"""
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        return token
    return subprocess.check_output(["gh", "auth", "token"], text=True).strip()


def fetch_github_stats(username: str, token: str) -> dict:
    """调用 GitHub GraphQL API 拉取近一年贡献数据与公开仓库语言统计。"""
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        GRAPHQL_ENDPOINT,
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "xtyooo-profile-generator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    if "errors" in data:
        raise RuntimeError(f"GitHub GraphQL returned errors: {data['errors']}")

    user = data["data"]["user"]
    cc = user["contributionsCollection"]
    cal = cc["contributionCalendar"]
    weeks = cal["weeks"]
    days = [d for w in weeks for d in w["contributionDays"]]

    active_days = sum(1 for d in days if d["contributionCount"] > 0)
    peak_count = max((d["contributionCount"] for d in days), default=0)

    longest_streak = 0
    current_streak = 0
    for d in days:
        if d["contributionCount"] > 0:
            current_streak += 1
            if current_streak > longest_streak:
                longest_streak = current_streak
        else:
            current_streak = 0

    repos = user["repositories"]
    total_stars = sum(r["stargazerCount"] for r in repos["nodes"])

    lang_sizes: dict[str, int] = defaultdict(int)
    lang_colors: dict[str, str] = {}
    for repo in repos["nodes"]:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            if name in EXCLUDED_LANGUAGES:
                continue
            lang_sizes[name] += edge["size"]
            if edge["node"].get("color"):
                lang_colors[name] = edge["node"]["color"]

    total_bytes = sum(lang_sizes.values()) or 1
    sorted_langs = sorted(lang_sizes.items(), key=lambda item: -item[1])
    top5 = sorted_langs[:5]
    other_bytes = sum(sz for _, sz in sorted_langs[5:])

    raw_items: list[tuple[str, float, str]] = []
    for name, sz in top5:
        pct = sz / total_bytes * 100.0
        color = lang_colors.get(name) or DEFAULT_LANG_COLORS.get(name, "#8b949e")
        raw_items.append((name, pct, color))

    other_pct = other_bytes / total_bytes * 100.0
    if other_pct >= 0.5:
        raw_items.append(("Other", other_pct, DEFAULT_LANG_COLORS["Other"]))

    # 使用最大余数法把百分比规整到 0.1% 精度，确保总和严格等于 100.0%
    scaled_sum = sum(pct for _, pct, _ in raw_items) or 100.0
    normalized = [pct / scaled_sum * 100.0 for _, pct, _ in raw_items]
    tenths = [int(val * 10) for val in normalized]
    remainder = 1000 - sum(tenths)
    fractions = sorted(
        enumerate(normalized),
        key=lambda item: (item[1] * 10) - int(item[1] * 10),
        reverse=True,
    )
    for idx, _ in fractions[:remainder]:
        tenths[idx] += 1

    top_languages = [
        {
            "name": name,
            "pct": tenths[i] / 10.0,
            "color": color,
        }
        for i, (name, _, color) in enumerate(raw_items)
    ]

    return {
        "total_contributions": cal["totalContributions"],
        "commits": cc["totalCommitContributions"],
        "prs": cc["totalPullRequestContributions"],
        "total_stars": total_stars,
        "public_repos": repos["totalCount"],
        "active_days": active_days,
        "peak_count": peak_count,
        "longest_streak": longest_streak,
        "weeks": weeks,
        "top_languages": top_languages,
        "updated_date": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
    }


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def render_hero_svg(theme_name: str, t: dict) -> str:
    """渲染极简现代工程风格 Hero SVG，含点阵背景与右侧工作树节点向量装饰。"""
    tags = [
        ("AI Agent Tooling", 34, 138),
        ("TypeScript & Go", 182, 132),
        ("Rust / Java / Python", 324, 168),
        ("Cloud Native", 502, 112),
    ]
    tag_elements = []
    for label, x, width in tags:
        cx = x + width / 2.0
        tag_elements.append(
            f'  <rect x="{x}" y="152" width="{width}" height="28" rx="7" '
            f'fill="{t["chip_bg"]}" stroke="{t["chip_border"]}" stroke-width="1"/>\n'
            f'  <text x="{cx:.1f}" y="170" text-anchor="middle" '
            f'font-family="{MONO_FONT}" font-size="11.5" font-weight="500" '
            f'fill="{t["text_secondary"]}">{esc(label)}</text>'
        )

    pill_text = "AI Engineering · Full-Stack · Open Source"
    pill_width = 322

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 860 212" width="860" height="212" role="img" aria-label="xtyooo profile hero banner ({esc(theme_name)})">
  <defs>
    <linearGradient id="accent-{theme_name}" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{t["accent_start"]}"/>
      <stop offset="100%" stop-color="{t["accent_end"]}"/>
    </linearGradient>
    <radialGradient id="glow-{theme_name}" cx="85%" cy="18%" r="55%">
      <stop offset="0%" stop-color="{t["accent_start"]}" stop-opacity="{t["glow_opacity"]}"/>
      <stop offset="65%" stop-color="{t["accent_end"]}" stop-opacity="0.03"/>
      <stop offset="100%" stop-color="{t["card_bg"]}" stop-opacity="0"/>
    </radialGradient>
    <pattern id="dots-{theme_name}" x="0" y="0" width="24" height="24" patternUnits="userSpaceOnUse">
      <circle cx="2" cy="2" r="1" fill="{t["grid_dot"]}" opacity="0.55"/>
    </pattern>
    <clipPath id="card-clip-{theme_name}">
      <rect x="2" y="2" width="856" height="208" rx="14"/>
    </clipPath>
    <style>
      @keyframes pulseDot {{
        0%, 100% {{ opacity: 1; }}
        50% {{ opacity: 0.42; }}
      }}
      .pulse-dot {{
        animation: pulseDot 2.8s ease-in-out infinite;
      }}
    </style>
  </defs>

  <g clip-path="url(#card-clip-{theme_name})">
    <rect x="2" y="2" width="856" height="208" rx="14" fill="{t["card_bg"]}"/>
    <rect x="2" y="2" width="856" height="208" fill="url(#dots-{theme_name})"/>
    <rect x="2" y="2" width="856" height="208" fill="url(#glow-{theme_name})"/>

    <!-- 右侧轻量架构与 Worktree 节点几何装饰 -->
    <g opacity="0.55" fill="none" stroke="{t["motif_stroke"]}" stroke-width="1.25">
      <rect x="668" y="34" width="156" height="144" rx="12" stroke-dasharray="3 4"/>
      <path d="M 696 64 L 696 148"/>
      <path d="M 696 92 C 722 92, 722 68, 748 68 L 788 68"/>
      <path d="M 696 118 C 722 118, 722 106, 748 106 L 796 106"/>
      <path d="M 696 144 C 722 144, 722 144, 748 144 L 776 144"/>
      <circle cx="696" cy="64" r="4.5" fill="{t["card_bg"]}" stroke="{t["motif_accent"]}" stroke-width="1.8"/>
      <circle cx="696" cy="148" r="4" fill="{t["card_bg"]}" stroke="{t["motif_stroke"]}" stroke-width="1.5"/>
      <circle cx="748" cy="68" r="4.5" fill="{t["motif_accent"]}" stroke="none"/>
      <circle cx="748" cy="106" r="4" fill="{t["card_bg"]}" stroke="{t["motif_accent"]}" stroke-width="1.6"/>
      <circle cx="748" cy="144" r="3.5" fill="{t["card_bg"]}" stroke="{t["motif_stroke"]}" stroke-width="1.5"/>
      <rect x="760" y="61" width="32" height="14" rx="4" fill="{t["chip_bg"]}" stroke="{t["chip_border"]}" stroke-width="1"/>
      <rect x="760" y="99" width="40" height="14" rx="4" fill="{t["chip_bg"]}" stroke="{t["chip_border"]}" stroke-width="1"/>
      <rect x="760" y="137" width="24" height="14" rx="4" fill="{t["chip_bg"]}" stroke="{t["chip_border"]}" stroke-width="1"/>
    </g>
  </g>

  <rect x="2" y="2" width="856" height="208" rx="14" fill="none" stroke="{t["border"]}" stroke-width="1.2"/>

  <!-- 顶部状态标签 -->
  <rect x="34" y="26" width="{pill_width}" height="26" rx="13" fill="{t["chip_bg"]}" stroke="{t["chip_border"]}" stroke-width="1"/>
  <circle class="pulse-dot" cx="49" cy="39" r="3.6" fill="{t["status_dot"]}"/>
  <text x="61" y="43" font-family="{MONO_FONT}" font-size="11" font-weight="500" fill="{t["text_secondary"]}">{esc(pill_text)}</text>

  <!-- 主标题与中文副标题 -->
  <text x="34" y="94" font-family="{SANS_FONT}" font-size="34" font-weight="700" letter-spacing="-0.6" fill="{t["text_primary"]}">Hi, I'm <tspan fill="url(#accent-{theme_name})">xtyooo</tspan></text>
  <text x="34" y="128" font-family="{SANS_FONT}" font-size="14" font-weight="400" fill="{t["text_secondary"]}">全栈与 AI 工程开发者 · 专注 Coding Agent 工作流、开发工具链与高并发后端架构</text>

  <!-- 底部技术方向标签 -->
{chr(10).join(tag_elements)}
</svg>
'''


def render_stats_svg(theme_name: str, t: dict, stats: dict) -> str:
    """渲染 Bento 风格 GitHub 统计卡片：核心指标 + 语言分布 + 53 周贡献热力图。"""
    kpis = [
        (stats["total_contributions"], "Contributions", 24),
        (stats["commits"], "Commits", 144),
        (stats["prs"], "Pull Requests", 264),
        (stats["total_stars"], "Stars Earned", 384),
    ]
    kpi_svg = []
    for val, label, x in kpis:
        kpi_svg.append(
            f'  <text x="{x}" y="76" font-family="{SANS_FONT}" font-size="26" font-weight="700" '
            f'letter-spacing="-0.5" fill="{t["text_primary"]}">{esc(val)}</text>\n'
            f'  <text x="{x}" y="98" font-family="{SANS_FONT}" font-size="11.5" '
            f'fill="{t["text_secondary"]}">{esc(label)}</text>'
        )

    overview_summary = (
        f'{stats["public_repos"]} public repos · {stats["active_days"]} active days · peak {stats["peak_count"]}/day'
    )

    # 语言进度条分段与两列三行图例
    bar_x = 535.0
    bar_y = 46.0
    bar_w = 302.0
    bar_h = 10.0
    bar_segments = []
    cursor = bar_x
    langs = stats["top_languages"]
    for idx, item in enumerate(langs):
        seg_w = (bar_x + bar_w - cursor) if idx == len(langs) - 1 else (bar_w * item["pct"] / 100.0)
        if seg_w <= 0:
            continue
        bar_segments.append(
            f'    <rect x="{cursor:.2f}" y="{bar_y:.1f}" width="{seg_w:.2f}" height="{bar_h:.1f}" fill="{esc(item["color"])}"/>'
        )
        cursor += seg_w

    legend_svg = []
    row_ys = [78, 99, 120]
    for idx, item in enumerate(langs[:6]):
        col = idx % 2
        row = idx // 2
        lx = 535 if col == 0 else 694
        rx = 674 if col == 0 else 837
        ly = row_ys[row]
        legend_svg.append(
            f'  <circle cx="{lx + 4}" cy="{ly - 3.5}" r="3.8" fill="{esc(item["color"])}"/>\n'
            f'  <text x="{lx + 14}" y="{ly}" font-family="{SANS_FONT}" font-size="11.5" '
            f'font-weight="500" fill="{t["text_primary"]}">{esc(item["name"])}</text>\n'
            f'  <text x="{rx}" y="{ly}" text-anchor="end" font-family="{MONO_FONT}" font-size="11" '
            f'fill="{t["text_secondary"]}">{item["pct"]:.1f}%</text>'
        )

    # 53 周贡献热力图与月份刻度
    weeks = stats["weeks"]
    start_x = 34.0
    start_y = 212.0
    cell_size = 11.5
    step = 15.0

    month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    month_labels_svg = []
    last_label_col = -4
    last_month = None
    for w_idx, week in enumerate(weeks):
        first_day = week.get("firstDay") or week["contributionDays"][0]["date"]
        month_num = int(first_day[5:7])
        if month_num != last_month:
            if w_idx - last_label_col >= 3:
                mx = start_x + w_idx * step
                month_labels_svg.append(
                    f'  <text x="{mx:.1f}" y="202" font-family="{MONO_FONT}" font-size="10" '
                    f'fill="{t["text_muted"]}">{month_names[month_num - 1]}</text>'
                )
                last_label_col = w_idx
            last_month = month_num

    cells_svg = []
    for w_idx, week in enumerate(weeks):
        cx = start_x + w_idx * step
        for day in week["contributionDays"]:
            weekday = dt.date.fromisoformat(day["date"]).weekday()
            # GitHub 周视图从周日开始：周日 -> 0, 周一 -> 1, ..., 周六 -> 6
            row_idx = (weekday + 1) % 7
            cy = start_y + row_idx * step
            lvl = LEVEL_INDEX.get(day["contributionLevel"], 0)
            fill = t["heatmap"][lvl]
            cells_svg.append(
                f'  <rect x="{cx:.1f}" y="{cy:.1f}" width="{cell_size:.1f}" height="{cell_size:.1f}" '
                f'rx="2.5" fill="{fill}"><title>{esc(day["date"])}: {day["contributionCount"]} contributions</title></rect>'
            )

    # 右上角 Less / More 图例
    legend_cells = []
    for i, fill in enumerate(t["heatmap"]):
        lx = 752 + i * 12
        legend_cells.append(
            f'  <rect x="{lx}" y="169" width="9" height="9" rx="2" fill="{fill}"/>'
        )

    footer_left = f'Longest streak: {stats["longest_streak"]}d · Total: {stats["total_contributions"]} contributions'
    footer_right = f'Updated {stats["updated_date"]} UTC'

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 860 360" width="860" height="360" role="img" aria-label="xtyooo GitHub statistics ({esc(theme_name)})">
  <defs>
    <clipPath id="lang-bar-clip-{theme_name}">
      <rect x="535" y="46" width="302" height="10" rx="5"/>
    </clipPath>
  </defs>

  <!-- 卡片 1：核心贡献概览 -->
  <rect x="2" y="2" width="497" height="136" rx="14" fill="{t["card_bg"]}" stroke="{t["border"]}" stroke-width="1.2"/>
  <text x="24" y="28" font-family="{MONO_FONT}" font-size="10.5" font-weight="600" letter-spacing="0.8" fill="{t["text_muted"]}">GITHUB OVERVIEW · LAST 12 MONTHS</text>
{chr(10).join(kpi_svg)}
  <line x1="24" y1="109" x2="475" y2="109" stroke="{t["border"]}" stroke-width="0.8"/>
  <text x="24" y="125" font-family="{MONO_FONT}" font-size="10.5" fill="{t["text_muted"]}">{esc(overview_summary)}</text>

  <!-- 卡片 2：主力编程语言 -->
  <rect x="513" y="2" width="345" height="136" rx="14" fill="{t["card_bg"]}" stroke="{t["border"]}" stroke-width="1.2"/>
  <text x="535" y="28" font-family="{MONO_FONT}" font-size="10.5" font-weight="600" letter-spacing="0.8" fill="{t["text_muted"]}">TOP LANGUAGES</text>
  <rect x="535" y="46" width="302" height="10" rx="5" fill="{t["bar_track"]}"/>
  <g clip-path="url(#lang-bar-clip-{theme_name})">
{chr(10).join(bar_segments)}
  </g>
{chr(10).join(legend_svg)}

  <!-- 卡片 3：近 53 周贡献热力图 -->
  <rect x="2" y="152" width="856" height="206" rx="14" fill="{t["card_bg"]}" stroke="{t["border"]}" stroke-width="1.2"/>
  <text x="24" y="177" font-family="{MONO_FONT}" font-size="10.5" font-weight="600" letter-spacing="0.8" fill="{t["text_muted"]}">CONTRIBUTION ACTIVITY</text>
  <text x="745" y="177" text-anchor="end" font-family="{MONO_FONT}" font-size="10" fill="{t["text_muted"]}">Less</text>
{chr(10).join(legend_cells)}
  <text x="814" y="177" font-family="{MONO_FONT}" font-size="10" fill="{t["text_muted"]}">More</text>

{chr(10).join(month_labels_svg)}
{chr(10).join(cells_svg)}

  <text x="24" y="340" font-family="{MONO_FONT}" font-size="10.5" fill="{t["text_muted"]}">{esc(footer_left)}</text>
  <text x="836" y="340" text-anchor="end" font-family="{MONO_FONT}" font-size="10.5" fill="{t["text_muted"]}">{esc(footer_right)}</text>
</svg>
'''


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    assets_dir = repo_root / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    token = get_github_token()
    stats = fetch_github_stats(USERNAME, token)

    for theme_name, theme_tokens in THEMES.items():
        (assets_dir / f"hero-{theme_name}.svg").write_text(
            render_hero_svg(theme_name, theme_tokens), encoding="utf-8"
        )
        (assets_dir / f"stats-{theme_name}.svg").write_text(
            render_stats_svg(theme_name, theme_tokens, stats), encoding="utf-8"
        )

    print(
        f"Generated 4 SVGs for @{USERNAME}: "
        f"{stats['total_contributions']} contributions, "
        f"{stats['total_stars']} stars, "
        f"{len(stats['top_languages'])} language entries."
    )


if __name__ == "__main__":
    main()
