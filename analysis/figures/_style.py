#!/usr/bin/env python3
"""Print dimensions, typography and colors for the registered plot."""
from __future__ import annotations

import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager as fm  # noqa: E402

TEXTWIDTH_IN = 5.5

# Print-point sizes assume the canvas is included at its declared width.
PT = {
    "base": 8.0,
    "tick": 7.0,
    "axis": 8.0,
    "title": 8.0,
    "annot": 7.0,
    "small": 6.5,
}

# Okabe-Ito blue and vermillion for the profile arms; grey for the no-profile arm.
COLOR = {
    "P_nov": "#0072B2",       # blue
    "P_adv": "#D55E00",       # vermillion
    "D": "#6E6E6E",           # neutral reference
    "ink": "#1A1A1A",
}

# Prefer Times-compatible TrueType fonts for PDF embedding. Rendering can vary
# with the installed fonts. OpenType/CFF faces can trigger Poppler's
# "Mismatch between font type and embedded font file" warning with fonttype=42.
SERIF_STACK = [
    "Times New Roman",   # macOS, Windows           (TrueType)
    "Tinos",             # metric clone of the above (TrueType)
    "Liberation Serif",  # most Linux distributions  (TrueType)
    "Nimbus Roman",      # TeX Live                  (OpenType/CFF)
    "Nimbus Roman No9 L",
    "TeX Gyre Termes",
    "FreeSerif",
    "DejaVu Serif",
]


def resolve_serif() -> str:
    """Return the first installed serif and warn on fallback to DejaVu Serif."""
    for name in SERIF_STACK:
        try:
            fm.findfont(fm.FontProperties(family=name), fallback_to_default=False)
        except Exception:
            continue
        if name == "DejaVu Serif":
            warnings.warn(
                "No Times-metric serif found; falling back to DejaVu Serif. "
                "Figure text will not match the paper's ptm body font. "
                "Install one of: " + ", ".join(SERIF_STACK[:5]),
                stacklevel=2,
            )
        return name
    return "serif"


def apply() -> str:
    """Apply the shared rcParams. Call once before creating any figure."""
    serif = resolve_serif()
    plt.rcParams.update({
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "svg.fonttype": "none",
        "pdf.compression": 6,

        "font.family": "serif",
        "font.serif": [serif] + [f for f in SERIF_STACK if f != serif],
        "mathtext.fontset": "stix",       # Times-metric math
        "font.size": PT["base"],
        "axes.titlesize": PT["title"],
        "axes.labelsize": PT["axis"],
        "xtick.labelsize": PT["tick"],
        "ytick.labelsize": PT["tick"],
        "legend.fontsize": PT["small"],

        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.linewidth": 0.6,
        "axes.edgecolor": COLOR["ink"],
        "axes.labelcolor": COLOR["ink"],
        "text.color": COLOR["ink"],
        "axes.axisbelow": True,
        "axes.grid": False,

        "xtick.color": COLOR["ink"],
        "ytick.color": COLOR["ink"],
        "xtick.major.width": 0.6,
        "ytick.major.width": 0.6,
        "xtick.major.size": 2.6,
        "ytick.major.size": 2.6,
        "xtick.minor.size": 1.4,
        "ytick.minor.size": 1.4,
        "xtick.minor.width": 0.5,
        "ytick.minor.width": 0.5,

        "lines.linewidth": 1.1,
        "lines.markersize": 3.2,
        "lines.markeredgewidth": 0.0,
        "errorbar.capsize": 2.0,

        "legend.frameon": False,
        "legend.handlelength": 1.2,
        "legend.handletextpad": 0.5,
        "legend.borderpad": 0.0,
        "legend.labelspacing": 0.3,

        "figure.dpi": 300,
        "savefig.dpi": 600,
        "savefig.bbox": None,   # honour the declared canvas; see figsize_for()
    })
    return serif


def figsize_for(frac_linewidth: float, aspect: float = 0.72) -> tuple[float, float]:
    """Canvas size for a figure included at ``width=<frac>\\linewidth``; ``aspect`` is height/width."""
    if not 0 < frac_linewidth <= 1.0:
        raise ValueError("frac_linewidth must be in (0, 1]")
    w = TEXTWIDTH_IN * frac_linewidth
    return (w, w * aspect)


def tidy(ax) -> None:
    """Spine and tick treatment applied to every axes."""
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(COLOR["ink"])
        ax.spines[side].set_linewidth(0.6)
    ax.tick_params(direction="out", pad=2)


def save(fig, out_dir: Path, stem: str, *, formats=("pdf", "svg", "png")) -> list[Path]:
    """Save each format at the original canvas size."""
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for ext in formats:
        p = out_dir / f"{stem}.{ext}"
        fig.savefig(p, format=ext)
        written.append(p)
    return written
