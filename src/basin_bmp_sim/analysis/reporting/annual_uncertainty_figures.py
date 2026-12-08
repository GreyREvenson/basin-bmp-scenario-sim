"""SVG figures for completed annual uncertainty and input-sensitivity reports.

Analysis modules compute the intervals and associations. These renderers only
present the supplied estimates and their interpretation.
"""
from __future__ import annotations

from html import escape as xml_escape
from typing import Any, Mapping

def render_sensitivity_svg(report: Mapping[str, Any]) -> str:
    """Deterministic, XML-escaped, signed-rho dot plot for the primary target.

    Parameters
    ----------
    report : Mapping[str, Any]
        Completed analysis report whose validated values are rendered or
        summarized.

    Returns
    -------
    str
        Standalone SVG of signed Spearman correlations and available
        bootstrap intervals for the primary target.
    """
    wanted = f'signed_annual_removed_mass_kg::{report["primary_target"]}'
    outcome = next(x for x in report["outcomes"] if x["outcome"] == wanted)
    values = [(r["feature"], r["spearman_rho"]) for r in outcome["associations"]]
    if len(values) > 40:
        raise ValueError("Sensitivity SVG supports at most 40 features; omit --chart for more")
    values.sort(key=lambda row: (row[1] is None, -abs(row[1] or 0), row[0]))
    height = max(250, 145 + len(values) * 28)
    title = f'Exploratory rank association — {report["primary_target"]}'
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 {height}" role="img" aria-label="{xml_escape(title, quote=True)}">',
             f'<rect width="1000" height="{height}" fill="white"/>',
             f'<title>{xml_escape(title)}</title>',
             f'<text x="40" y="38" font-family="sans-serif" font-size="22">{xml_escape(title)}</text>',
             f'<path d="M610 67 V{height-48}" stroke="#64748b" stroke-dasharray="4 4"/>']
    for i, (name, rho) in enumerate(values):
        y = 82 + i * 28
        lines.append(f'<text x="385" y="{y+4}" font-size="13" text-anchor="end" font-family="sans-serif">{xml_escape(name)}</text>')
        if rho is None:
            lines.append(f'<text x="645" y="{y+4}" font-size="12" font-family="sans-serif">undefined (constant ranks)</text>')
        else:
            px = 610 + 205 * rho
            lines.append(f'<path d="M610 {y} H{px:.2f}" stroke="#2563eb" stroke-width="3"/>')
            lines.append(f'<circle cx="{px:.2f}" cy="{y}" r="5" fill="#1d4ed8"/>')
            lines.append(f'<text x="{px+9:.2f}" y="{y-4}" font-size="11" font-family="sans-serif">{rho:+.3f}</text>')
    for number in (-1, 0, 1):
        lines.append(f'<text x="{610+205*number}" y="{height-27}" text-anchor="middle" font-size="12" font-family="sans-serif">{number}</text>')
    lines.append(f'<text x="40" y="{height-12}" font-size="11" font-family="sans-serif">Descriptive only: not causal sensitivity or variance attribution</text>')
    lines.append('</svg>')
    return '\n'.join(lines) + '\n'


def render_primary_target_intervals_svg(report: dict[str, Any]) -> str:
    """Deterministic interval plot for signed annual removal mean differences.

    Parameters
    ----------
    report : dict[str, Any]
        Completed analysis report whose validated values are rendered or
        summarized.

    Returns
    -------
    str
        Standalone SVG of B-minus-A annual-removal means and bootstrap
        percentile intervals.
    """
    primary = report["primary_target"]
    rows = report["pairwise_differences"]
    if len(rows) > 60:
        raise ValueError("SVG interval chart supports at most 60 strategy pairs")
    vals = [0.0]
    for row in rows:
        metric = next(t["signed_annual_removed_mass_kg"] for t in row["targets"]
                      if t["name"] == primary)
        vals.extend(metric["bootstrap_percentile_interval"])
    low, high = min(vals), max(vals)
    span = high - low
    pad = max(1e-9, 0.07 * span)
    low -= pad
    high += pad
    width, height = 1050, max(220, 110 + 36 * len(rows))
    x = lambda v: 300 + 690 * (v - low) / (high - low)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" '
             f'aria-label="{xml_escape("Bootstrap differences in mean removal", quote=True)}">',
             '<rect width="100%" height="100%" fill="white"/>',
             f'<title>Monte Carlo intervals for {xml_escape(primary)}</title>',
             f'<text x="300" y="35" font-family="sans-serif" font-size="20">Difference in mean annual removal (B minus A)</text>',
             f'<line x1="{x(0):.2f}" y1="60" x2="{x(0):.2f}" y2="{height-40}" stroke="#64748b" stroke-dasharray="5 5"/>']
    for k, row in enumerate(rows):
        metric = next(t["signed_annual_removed_mass_kg"] for t in row["targets"]
                      if t["name"] == primary)
        lower, upper = metric["bootstrap_percentile_interval"]
        y = 75 + 36 * k
        title = f'{row["strategy_b"]} minus {row["strategy_a"]}'
        parts.append(f'<text x="290" y="{y+4}" text-anchor="end" font-family="sans-serif" font-size="12">{xml_escape(title)}</text>')
        parts.append(f'<path d="M{x(lower):.2f} {y} H{x(upper):.2f}" stroke="#2563eb" stroke-width="3"/>')
        for v in (lower, upper):
            parts.append(f'<path d="M{x(v):.2f} {y-5} V{y+5}" stroke="#2563eb" stroke-width="2"/>')
        parts.append(f'<circle cx="{x(metric["difference_b_minus_a"]):.2f}" cy="{y}" r="5" fill="#111827"/>')
    parts.append(f'<text x="300" y="{height-15}" font-family="sans-serif" font-size="12">Signed annual mass removed (kg); {report["bootstrap"]["confidence_level"]:.1%} percentile intervals (MC precision only)</text>')
    parts.append('</svg>')
    return '\n'.join(parts) + '\n'
