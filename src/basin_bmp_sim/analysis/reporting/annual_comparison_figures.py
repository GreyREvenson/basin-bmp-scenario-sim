"""SVG figures for saved annual ensemble strategy comparisons.

The renderers consume validated comparison data and never rerun a formulation
or modify its results. Statistical comparisons are owned by ``analysis``.
"""
from __future__ import annotations

from html import escape as xml_escape
from typing import Any

import numpy as np

_PALETTE = ("#2563eb", "#d97706", "#059669", "#9333ea", "#dc2626", "#0891b2", "#be185d", "#475569")


def _scale(values: list[float], margin: float = 0.07) -> tuple[float, float]:
    """Compute a padded, nondegenerate plotting interval.

    Parameters
    ----------
    values : list of float
        Finite coordinates on one plotting axis.
    margin : float
        Fractional padding added to each side of a nonconstant plotting
        range.

    Returns
    -------
    tuple of float
        Lower and upper padded axis limits.
    """
    low, high = float(min(values)), float(max(values))
    if low == high:
        pad = max(1.0, abs(low) * 0.1)
    else:
        pad = (high - low) * margin
    return low - pad, high + pad


def _svg_frame(title: str, x_label: str, y_label: str, body: list[str], legend: list[str]) -> str:
    """Assemble the SVG frame, labels, body and legend.

    Parameters
    ----------
    title : str
        Human-readable figure title.
    x_label : str
        Horizontal-axis label.
    y_label : str
        Vertical-axis label.
    body : list[str]
        SVG element fragments forming the plot body.
    legend : list[str]
        SVG fragments describing strategy colors and labels.

    Returns
    -------
    str
        Complete standalone SVG document.
    """
    lines = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 660" role="img" aria-label="'+xml_escape(title, quote=True)+'">',
             '<rect width="1000" height="660" fill="white"/>',
             f'<title>{xml_escape(title)}</title>',
             '<text x="90" y="45" font-family="sans-serif" font-size="24" font-weight="bold">'+xml_escape(title)+'</text>',
             '<path d="M90 80 V550 H820" fill="none" stroke="#334155" stroke-width="2"/>',
             f'<text x="460" y="610" text-anchor="middle" font-family="sans-serif" font-size="16">{xml_escape(x_label)}</text>',
             f'<text transform="translate(27 320) rotate(-90)" text-anchor="middle" font-family="sans-serif" font-size="16">{xml_escape(y_label)}</text>']
    lines.extend(body)
    lines.extend(legend)
    lines.append('</svg>')
    return '\n'.join(lines) + '\n'


def _legend(rows: list[dict[str, Any]]) -> list[str]:
    """Render deterministic SVG legend entries for the strategies.

    Parameters
    ----------
    rows : list of dict
        Named strategy summaries in the color and legend order.

    Returns
    -------
    list of str
        SVG legend fragments in strategy order.
    """
    entries = []
    for i, row in enumerate(rows):
        y = 95 + 31 * i
        entries.append(f'<circle cx="855" cy="{y}" r="6" fill="{_PALETTE[i % len(_PALETTE)]}"/>')
        entries.append(f'<text x="870" y="{y+5}" font-family="sans-serif" font-size="12">{xml_escape(row["name"])}</text>')
    return entries


def _tick_labels(xlo: float, xhi: float, ylo: float, yhi: float) -> list[str]:
    """Render numeric labels for the plotted data ranges.

    Parameters
    ----------
    xlo : float
        Lower bound of the horizontal data range.
    xhi : float
        Upper bound of the horizontal data range.
    ylo : float
        Lower bound of the vertical data range.
    yhi : float
        Upper bound of the vertical data range.

    Returns
    -------
    list of str
        SVG text fragments for horizontal and vertical ticks.
    """
    result = []
    for i in range(5):
        x = 90 + 730 * i / 4
        y = 550 - 470 * i / 4
        xv = xlo + (xhi - xlo) * i / 4
        yv = ylo + (yhi - ylo) * i / 4
        result.extend((
            f'<text x="{x:.1f}" y="575" text-anchor="middle" font-family="sans-serif" font-size="11">{xv:.4g}</text>',
            f'<text x="80" y="{y+4:.1f}" text-anchor="end" font-family="sans-serif" font-size="11">{yv:.3g}</text>',
            f'<path d="M{x:.1f} 550 V80" stroke="#e2e8f0" stroke-width="1"/>',
            f'<path d="M90 {y:.1f} H820" stroke="#e2e8f0" stroke-width="1"/>',
        ))
    return result


def render_cost_removal_svg(report: dict[str, Any]) -> str:
    """One point per strategy: mean implementation cost vs mean signed removal.

    Parameters
    ----------
    report : dict[str, Any]
        Completed analysis report whose validated values are rendered or
        summarized.

    Returns
    -------
    str
        Standalone SVG comparing strategy mean implementation costs in USD
        and signed annual removals in kg.
    """
    primary = report["primary_target"]
    target = next(t for t in report["targets"] if t["name"] == primary)
    t_idx = [t["name"] for t in report["targets"]].index(primary)
    rows = report["strategies"]
    xs = [float(s["mean_implementation_cost_usd"]) for s in rows]
    ys = [float(s["targets"][t_idx]["signed_removed_mass_kg"]["mean"]) for s in rows]
    xlo, xhi = _scale(xs + [0.0])
    ylo, yhi = _scale(ys + [target["minimum_removed_mass_kg"]])
    def xy(x, y):
        """Transform data coordinates into SVG plotting coordinates.

        Parameters
        ----------
        x : float
            Horizontal data coordinate.
        y : float
            Vertical data coordinate.

        Returns
        -------
        tuple of float
            SVG X and Y coordinates for the data point.
        """
        return (90 + 730 * (x - xlo) / (xhi - xlo), 550 - 470 * (y - ylo) / (yhi - ylo))
    body = _tick_labels(xlo, xhi, ylo, yhi)
    _, yt = xy(0, target["minimum_removed_mass_kg"])
    body.append(f'<path d="M90 {yt:.2f} H820" stroke="#64748b" stroke-dasharray="5 5" fill="none"/>')
    front = report["pareto_frontiers"]
    for i, (s, x, y) in enumerate(zip(rows, xs, ys)):
        xp, yp = xy(x, y)
        efficient = front is not None and front[primary]["mean_cost_vs_mean_annual_kg"][s["name"]]
        body.append(f'<circle cx="{xp:.2f}" cy="{yp:.2f}" r="{9 if efficient else 6}" fill="{_PALETTE[i%len(_PALETTE)]}" stroke="{ "#111827" if efficient else "white" }" stroke-width="2"><title>{xml_escape(s["name"])}: USD {x:.6g}, kg {y:.6g}</title></circle>')
    body.append('<text x="90" y="638" font-family="sans-serif" font-size="12" fill="#475569">Dashed: specified annual removal target; black ring: non-dominated strategy mean (when enabled)</text>')
    return _svg_frame(f'Strategy means — {primary}', 'Mean implementation cost (USD)',
                      'Mean signed annual outlet removal (kg)', body, _legend(rows))


def render_attainment_curve_svg(report: dict[str, Any], records: list[dict[str, Any]]) -> str:
    """Empirical exceedance curves, with exactly computed probabilities at sampled thresholds.

    Parameters
    ----------
    report : dict[str, Any]
        Completed analysis report whose validated values are rendered or
        summarized.
    records : list[dict[str, Any]]
        Verified annual realization or strategy records with aligned
        response arrays.

    Returns
    -------
    str
        Standalone SVG of empirical removal-threshold exceedance curves for
        the primary target.
    """
    target = next(t for t in report["targets"] if t["name"] == report["primary_target"])
    values = [record["target_values"][report["primary_target"]] for record in records]
    all_values = [float(v) for a in values for v in a]
    xlo, xhi = _scale(all_values + [target["minimum_removed_mass_kg"]])
    xs = np.linspace(xlo, xhi, 121)
    body = _tick_labels(xlo, xhi, 0.0, 1.0)
    tx = 90 + 730 * (target["minimum_removed_mass_kg"] - xlo) / (xhi - xlo)
    body.append(f'<path d="M{tx:.2f} 80 V550" stroke="#64748b" stroke-dasharray="5 5"/>')
    for i, a in enumerate(values):
        sorted_values = np.sort(a)
        probabilities = 1 - np.searchsorted(sorted_values, xs, side="left") / len(sorted_values)
        coords = ' '.join(f'{90 + 730*(x-xlo)/(xhi-xlo):.2f},{550-470*p:.2f}'
                          for x, p in zip(xs, probabilities))
        body.append(f'<polyline points="{coords}" stroke="{_PALETTE[i%len(_PALETTE)]}" stroke-width="3" fill="none"><title>{xml_escape(records[i]["spec"].name)}</title></polyline>')
    body.append('<text x="90" y="638" font-family="sans-serif" font-size="12" fill="#475569">Fraction of independent Monte Carlo realizations meeting each threshold; dashed: configured target</text>')
    return _svg_frame(f'Annual reduction attainment — {report["primary_target"]}',
                      'Minimum signed annual removal threshold (kg)',
                      'Fraction meeting threshold', body, _legend(report["strategies"]))
