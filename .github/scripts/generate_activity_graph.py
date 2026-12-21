import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone


def fetch_contributions(username: str, token: str) -> tuple[list[tuple[str, int]], int]:
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=30)
    query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                date
                contributionCount
              }
            }
          }
        }
      }
    }
    """
    payload = json.dumps(
        {
            "query": query,
            "variables": {
                "login": username,
                "from": start.isoformat(),
                "to": now.isoformat(),
            },
        }
    ).encode("utf-8")

    req = urllib.request.Request("https://api.github.com/graphql", data=payload, method="POST")
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Content-Type", "application/json")
    req.add_header("User-Agent", "SantaLK-Profile-Graph")

    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    cal = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days: list[tuple[str, int]] = []
    for week in cal["weeks"]:
        for day in week["contributionDays"]:
            days.append((day["date"], int(day["contributionCount"])))

    # Keep last 30 days
    days = days[-30:]
    return days, int(cal["totalContributions"])


def build_smooth_path(pts: list[tuple[float, float]]) -> str:
    if not pts:
        return ""
    if len(pts) == 1:
        return f"M {pts[0][0]:.1f} {pts[0][1]:.1f}"
    d = [f"M {pts[0][0]:.1f} {pts[0][1]:.1f}"]
    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        cx = (x0 + x1) / 2.0
        d.append(f"C {cx:.1f} {y0:.1f}, {cx:.1f} {y1:.1f}, {x1:.1f} {y1:.1f}")
    return " ".join(d)


def render_svg(username: str, days: list[tuple[str, int]], total_30d: int) -> str:
    width, height = 1000, 290
    pad_left, pad_right = 56, 36
    pad_top, pad_bottom = 78, 44
    chart_w = width - pad_left - pad_right
    chart_h = height - pad_top - pad_bottom

    counts = [c for _, c in days] or [0]
    max_val = max(counts)
    y_max = max(4, ((max_val + 3) // 4) * 4)
    peak_idx = counts.index(max_val)
    peak_date, peak_count = days[peak_idx]
    active_days = sum(1 for c in counts if c > 0)

    n = max(1, len(days) - 1)
    pts: list[tuple[float, float]] = []
    for i, (_, c) in enumerate(days):
        x = pad_left + (i / n) * chart_w
        y = pad_top + chart_h - (c / y_max) * chart_h
        pts.append((x, y))

    line_path = build_smooth_path(pts)
    area_path = (
        f"{line_path} L {pts[-1][0]:.1f} {pad_top + chart_h:.1f} "
        f"L {pts[0][0]:.1f} {pad_top + chart_h:.1f} Z"
    )

    # Horizontal grid lines (5 levels)
    grid_lines = []
    for step in range(5):
        val = int(y_max * step / 4)
        y = pad_top + chart_h - (step / 4) * chart_h
        grid_lines.append(
            f'<line x1="{pad_left}" y1="{y:.1f}" x2="{width - pad_right}" y2="{y:.1f}" '
            f'stroke="#21262D" stroke-dasharray="3 4" stroke-width="1"/>'
        )
        grid_lines.append(
            f'<text x="{pad_left - 10}" y="{y + 3.5:.1f}" text-anchor="end" '
            f'class="mono" font-size="10" fill="#8B949E">{val}</text>'
        )

    # X-axis labels every ~5 days
    x_labels = []
    label_indices = sorted(set([0, 5, 10, 15, 20, 25, len(days) - 1]))
    for idx in label_indices:
        if 0 <= idx < len(days):
            dt = datetime.strptime(days[idx][0], "%Y-%m-%d").strftime("%b %d")
            x = pts[idx][0]
            x_labels.append(
                f'<text x="{x:.1f}" y="{height - 16}" text-anchor="middle" '
                f'class="mono" font-size="10" fill="#8B949E">{dt}</text>'
            )

    # Data point dots (highlight active & peak)
    dots = []
    for i, (_, c) in enumerate(days):
        x, y = pts[i]
        if i == peak_idx and c > 0:
            dots.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5.5" fill="#A78BFA" stroke="#0D1117" stroke-width="2"/>'
            )
        elif c > 0:
            dots.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="#58A6FF" stroke="#0D1117" stroke-width="1.2"/>'
            )

    return f"""<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="agBg" x1="0" y1="0" x2="{width}" y2="{height}" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#0B1018"/>
      <stop offset="100%" stop-color="#0D1117"/>
    </linearGradient>
    <linearGradient id="agLine" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="#58A6FF"/>
      <stop offset="60%" stop-color="#60A5FA"/>
      <stop offset="100%" stop-color="#A78BFA"/>
    </linearGradient>
    <linearGradient id="agArea" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#58A6FF" stop-opacity="0.34"/>
      <stop offset="100%" stop-color="#58A6FF" stop-opacity="0.01"/>
    </linearGradient>
    <clipPath id="agClip">
      <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="12"/>
    </clipPath>
  </defs>

  <style>
    .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
  </style>

  <g clip-path="url(#agClip)">
    <rect width="{width}" height="{height}" fill="url(#agBg)"/>

    <!-- Header -->
    <text x="28" y="34" class="sans" font-size="16" font-weight="700" fill="#F0F6FC">Contribution Activity</text>
    <text x="28" y="54" class="mono" font-size="11" fill="#8B949E">@{username} · Last 30 Days</text>

    <!-- Summary Pills -->
    <rect x="610" y="20" width="122" height="32" rx="8" fill="#161B22" stroke="#21262D"/>
    <text x="624" y="40" class="mono" font-size="11" fill="#8B949E">30d:</text>
    <text x="658" y="40" class="mono" font-size="12" font-weight="700" fill="#58A6FF">{total_30d}</text>

    <rect x="742" y="20" width="112" height="32" rx="8" fill="#161B22" stroke="#21262D"/>
    <text x="756" y="40" class="mono" font-size="11" fill="#8B949E">Active:</text>
    <text x="808" y="40" class="mono" font-size="12" font-weight="700" fill="#3FB950">{active_days}d</text>

    <rect x="864" y="20" width="108" height="32" rx="8" fill="#161B22" stroke="#21262D"/>
    <text x="878" y="40" class="mono" font-size="11" fill="#8B949E">Peak:</text>
    <text x="920" y="40" class="mono" font-size="12" font-weight="700" fill="#A78BFA">{peak_count}</text>

    <!-- Grid -->
    {''.join(grid_lines)}

    <!-- Area & Smooth Line -->
    <path d="{area_path}" fill="url(#agArea)"/>
    <path d="{line_path}" stroke="url(#agLine)" stroke-width="2.4" fill="none" stroke-linecap="round"/>

    <!-- Data Points -->
    {''.join(dots)}

    <!-- X Axis Labels -->
    {''.join(x_labels)}
  </g>
  <rect x="0.75" y="0.75" width="{width - 1.5}" height="{height - 1.5}" rx="12" stroke="#30363D" stroke-width="1.5"/>
</svg>
"""


def main() -> None:
    username = os.environ.get("GITHUB_ACTOR") or os.environ.get("GH_USER") or "SantaLK"
    token = os.environ.get("GITHUB_TOKEN")
    out_path = sys.argv[1] if len(sys.argv) > 1 else "dist/github-activity-graph.svg"
    if not token:
        raise RuntimeError("GITHUB_TOKEN environment variable is required.")

    days, total_30d = fetch_contributions(username, token)
    svg = render_svg(username, days, total_30d)
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Generated {out_path} ({len(svg)} bytes, 30d total={total_30d})")


if __name__ == "__main__":
    main()
