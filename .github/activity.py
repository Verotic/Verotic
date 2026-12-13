"""Generate the profile charts from Verotic's public GitHub calendar."""

import math
import re
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen

ASSETS = Path(__file__).resolve().parents[1] / "assets"


class Calendar(HTMLParser):
    """Match the calendar's date cells to their contribution tooltips by ID."""

    def __init__(self):
        super().__init__()
        self.dates = {}
        self.counts = {}
        self.day = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "td" and "data-date" in attrs:
            self.dates[attrs["id"]] = date.fromisoformat(attrs["data-date"])
        if tag == "tool-tip":
            self.day = self.dates.get(attrs.get("for"))

    def handle_endtag(self, tag):
        if tag == "tool-tip":
            self.day = None

    def handle_data(self, data):
        if self.day is None:
            return
        match = re.match(r"(No|[\d,]+) contributions?\b", data.strip())
        if match:
            value = match[1].replace(",", "")
            self.counts[self.day] = 0 if value == "No" else int(value)


def public_calendar(year):
    url = f"https://github.com/users/Verotic/contributions?from={year}-01-01&to={year}-12-31"
    request = Request(url, headers={"Accept-Language": "en-US", "User-Agent": "Verotic/profile"})
    parser = Calendar()
    with urlopen(request, timeout=30) as response:
        parser.feed(response.read().decode("utf-8"))
    parser.close()
    return parser.counts


def activity(today):
    end = today.replace(day=1)
    start = end.replace(year=end.year - 1)
    counts = {}
    for year in range(start.year, (end - timedelta(days=1)).year + 1):
        counts.update(public_calendar(year))

    months = {}
    active_days = 0
    day = start
    while day < end:
        if day not in counts:
            raise ValueError(f"Incomplete public calendar for {day}. Keeping previous charts.")
        month = day.replace(day=1)
        months[month] = months.get(month, 0) + counts[day]
        active_days += counts[day] > 0
        day += timedelta(days=1)
    return months, active_days


def bars(months, compact):
    peak = max(months.values())
    for i, (month, count) in enumerate(months.items()):
        fraction = count / max(peak, 1)
        color = "peak" if count == peak else "bar"
        if compact:
            y = 81 + i * 21
            yield f"""    <g transform="translate(0 {y})">
      <text class="muted" x="16" y="5">{month:%b}</text>
      <rect x="57" y="-6" width="{204 * fraction:.2f}" height="12" rx="2" fill="var(--{color})"/>
      <text class="value" x="304" y="5" text-anchor="end">{count}</text>
    </g>"""
        else:
            x = 50 + i * 60
            h = 107 * fraction
            yield f"""    <g transform="translate({x} 0)" text-anchor="middle">
      <rect x="-18" y="{194 - h:.2f}" width="36" height="{h:.2f}" rx="3" fill="var(--{color})"/>
      <text class="value" y="{187 - h:.2f}">{count}</text>
      <text class="muted" y="218">{month:%b}</text>
    </g>"""


def wave_frame(angle):
    """Offset each bend independently while keeping the ends anchored."""
    s, c = math.sin(angle), math.cos(angle)

    def point(x, y):
        return f"{round(x, 2):g} {round(y, 2):g}"

    return (
        f"M-220 -120 C-193 7 {point(-149 + 12*s, 41 + 8*c - 3*s)} "
        f"{point(-85 + 17*s - 3*c, 6 - 8*s)} "
        f"S{point(-6 + 11*s + 5*c, 68 - 9*c)} {point(63 + 15*s + 6*c, 36 + 7*s)} "
        f"S{point(134 + 8*s + 3*c, 52 + 6*c)} 208 -15"
    )


def contour(animated):
    path = "M-220 -120 C-193 7 -149 41 -85 6 S-6 68 63 36 S134 52 208 -15"
    if not animated:
        return f'<path id="depth" d="{path}"/>'
    # The final frame repeats the first for a seamless eight-second loop.
    frames = ";\n          ".join(wave_frame(math.tau * i / 24) for i in range(25))
    return f"""<g id="depth">
      <path class="still" d="{path}"/>
      <path class="swell" d="{path}">
        <animate attributeName="d" dur="8s" repeatCount="indefinite" values="
          {frames}"/>
      </path>
    </g>"""


def monthly_metrics(months):
    """Compare the two most recent complete months in the calendar."""
    previous, latest = sorted(months)[-2:]
    average = math.floor(sum(months.values()) / len(months) + 0.5)
    baseline = months[previous]
    if not baseline:
        change = "N/A"
    elif months[latest] == baseline:
        change = "0.0%"
    else:
        change = f"{(months[latest] - baseline) / baseline:+.1%}"
    return f"{average:,}", change, f"{latest:%b} vs {previous:%b}"


def chart(months, active_days, compact, animated=False):
    width, height = (320, 360) if compact else (760, 248)
    margin = 16 if compact else 24
    title = f"{sum(months.values()):,} GitHub contributions"
    period = f"{active_days} active days from {min(months):%b %Y} to {max(months):%b %Y}"
    average, change, comparison = monthly_metrics(months)
    details = ", ".join(f"{month:%B} ({count:,})" for month, count in months.items())
    axis = "M57 71 V322" if compact else "M24 194 H736"
    if compact:
        metrics = f"""    <text class="metric" x="16" y="77">{average}<tspan class="muted period" dx="6">per month</tspan></text>
    <path d="M142 64V80" stroke="var(--line)"/>
    <text class="metric" x="158" y="77" style="fill:var(--peak)">{change}<tspan class="muted period" dx="6">{comparison}</tspan></text>"""
    else:
        metrics = f"""    <path d="M358 20V61M520 20V61" stroke="var(--line)" opacity=".8"/>
    <text class="summary" x="387" y="36">{average}</text>
    <text class="muted period" x="387" y="60">Monthly average</text>
    <text class="summary" x="549" y="36" style="fill:var(--peak)">{change}</text>
    <text class="muted period" x="549" y="60">{comparison}</text>"""
    motion_style = """
    .swell { display: none; }
    @media (prefers-reduced-motion: no-preference) {
      .swell { display: inline; }
      .still { display: none; }
    }""" if animated else ""
    # Contour lines echo the ocean charts in SAR-C.
    lines = [f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title description">
  <title id="title">{title}, {period}</title>
  <desc id="description">Monthly average: {average}. {comparison}: {change}. Monthly GitHub contributions: {details}.</desc>
  <style>
    svg {{ --sea: #eef7fa; --ink: #122f42; --muted: #435f70; --bar: #137e96; --peak: #0c526f; --line: #91c9d2; }}
    @media (prefers-color-scheme: dark) {{
      svg {{ --sea: #0d2536; --ink: #ecf8ff; --muted: #b0cbd9; --bar: #43b9ce; --peak: #88edda; --line: #28677b; }}
    }}
    text {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; font-size: {14 if compact else 16}px; fill: var(--ink); }}
    .summary {{ font-size: {18 if compact else 20}px; font-weight: 600; }}
    .period {{ font-size: {13 if compact else 15}px; font-weight: 400; }}
    .muted {{ fill: var(--muted); }}
    .metric, .value {{ font-weight: 600; font-variant-numeric: tabular-nums; }}{motion_style}
  </style>
  <defs>
    <clipPath id="frame"><rect width="{width}" height="{height}" rx="12"/></clipPath>
    {contour(animated)}
  </defs>
  <g clip-path="url(#frame)">
    <rect width="{width}" height="{height}" fill="var(--sea)"/>
    <g transform="translate({331 if compact else 764} {-26 if compact else -30}) rotate(-9) scale({0.36 if compact else 0.61})" stroke="var(--line)" stroke-width="1.2" fill="none" opacity="0.62">"""]
    for i in range(9):
        lines.append(f'      <use href="#depth" transform="translate({-i * 3} {i * 8})"/>')
    lines.append(f"""    </g>
    <text class="summary" x="{margin}" y="{29 if compact else 36}">{title}</text>
    <text class="muted period" x="{margin}" y="{50 if compact else 60}">{period}</text>
{metrics}
    <g transform="translate(0 {26 if compact else 16})">
    <path d="{axis}" stroke="var(--line)"/>""")
    lines.extend(bars(months, compact))
    lines.append("    </g>\n  </g>\n</svg>\n")
    return "\n".join(lines)


if __name__ == "__main__":
    data = activity(datetime.now(timezone.utc).date())
    for name, compact in [("activity", False), ("activity-compact", True)]:
        for suffix, animated in [("", False), ("-waves", True)]:
            svg = chart(*data, compact, animated)
            (ASSETS / f"{name}{suffix}.svg").write_text(svg, encoding="utf-8")
