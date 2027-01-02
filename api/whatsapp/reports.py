"""Pictures and PDFs that a WhatsApp reply can carry: a price chart and a one-page KrishiPulse report.

Everything drawn here comes from the KrishiPulse data bundle (the numbers passed in), never from a model.
Synthetic demo data is stamped on the picture itself, so a forwarded image cannot pass as real prices.
The drawing is English only (fonts), the caption that goes with it is in the farmer's language.
matplotlib is imported only when a picture is asked for, so text replies and the Databricks app never load it.
"""
from __future__ import annotations

import io
from dataclasses import dataclass

import pandas as pd

BG, PANEL, INK, MUTED = "#07150d", "#0d1f16", "#eafaf0", "#9fc3ad"
MINT, GOLD, GRID = "#34d399", "#f5c451", "#1f3b2c"
LINES = ["#34d399", "#f5c451", "#5aa9ff", "#ff8a72", "#b39ddb", "#4dd0c4"]
DEMO_STAMP = "SYNTHETIC DEMO DATA - not real mandi prices"


@dataclass(frozen=True)
class OutFile:
    name: str
    mime: str
    data: bytes


class Reply(str):
    """A reply text that also carries files. It is a plain str everywhere else, so nothing that only reads text changes."""
    files: tuple = ()
    limit: int = 0

    def __new__(cls, text: str, files=(), limit: int = 0):
        obj = super().__new__(cls, text)
        obj.files, obj.limit = tuple(files), limit
        return obj


def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    return plt


def slug(*parts) -> str:
    out = "-".join(str(p) for p in parts if p)
    return "".join(c if c.isalnum() else "-" for c in out.lower()).strip("-")[:60] or "krishipulse"


def _crop_frame(b, crop: str, mandi: str | None, days: int) -> pd.DataFrame:
    d = b.prices[b.prices["commodity"] == crop].copy()
    if mandi:
        d = d[d["market"] == mandi]
    if d.empty:
        raise ValueError("no price data")
    d["date"] = pd.to_datetime(d["date"])
    return d[d["date"] >= d["date"].max() - pd.Timedelta(days=days - 1)]


def _footer(b) -> str:
    d = pd.to_datetime(b.prices["date"]).max().date().isoformat()
    s = f"Source: {b.source_label} - data as of {d}. Estimates are not guarantees."
    return f"{DEMO_STAMP}\n{s}" if b.synthetic else s


def _style(ax):
    ax.set_facecolor(PANEL)
    for sp in ax.spines.values():
        sp.set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(color=GRID, linewidth=.8)
    ax.yaxis.label.set_color(MUTED)


def _plot_lines(ax, d: pd.DataFrame, mandi: str | None, p7: dict | None):
    import matplotlib.dates as mdates
    groups = [(mandi, d)] if mandi else list(d.groupby("market"))
    for i, (name, g) in enumerate(groups):
        s = g.groupby("date")["modal_price"].mean().sort_index()
        ax.plot(s.index, s.values, color=LINES[i % len(LINES)], linewidth=2.4 if mandi else 1.9, label=name)
        if mandi:
            ax.annotate(f"Rs {s.iloc[-1]:,.0f}", (s.index[-1], s.iloc[-1]), textcoords="offset points", xytext=(-6, 9),
                        color=INK, fontsize=10, fontweight="bold", ha="right")
            ax.scatter([s.index[-1]], [s.iloc[-1]], color=MINT, zorder=5, s=36)
            if p7 and p7.get("yhat") is not None:
                x = s.index[-1] + pd.Timedelta(days=7)
                lo, hi = p7.get("lo"), p7.get("hi")
                if lo is not None and hi is not None:
                    ax.errorbar([x], [p7["yhat"]], yerr=[[p7["yhat"] - lo], [hi - p7["yhat"]]], color=GOLD, capsize=4, linewidth=1.6)
                ax.scatter([x], [p7["yhat"]], color=GOLD, zorder=5, s=44, label="7-day estimate")
                ax.plot([s.index[-1], x], [s.iloc[-1], p7["yhat"]], color=GOLD, linestyle="--", linewidth=1.4)
    ax.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=3, maxticks=6))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    ax.set_ylabel("Rs per quintal")
    handles, labels = ax.get_legend_handles_labels()
    ax.legend(handles, labels, loc="lower left", bbox_to_anchor=(0, 1.01), ncol=min(len(labels), 6), fontsize=8.5,
              frameon=False, labelcolor=INK, handlelength=1.6, columnspacing=1.2)   # above the plot, so it never hides the line


def chart_png(b, crop: str, mandi: str | None = None, days: int = 30, p7: dict | None = None) -> bytes:
    """The last `days` days of modal price: one mandi, or every mandi for the crop when none is given."""
    plt = _plt()
    d = _crop_frame(b, crop, mandi, days)
    fig, ax = plt.subplots(figsize=(8, 4.9), dpi=130)
    fig.patch.set_facecolor(BG)
    _style(ax)
    _plot_lines(ax, d, mandi, p7)
    where = mandi or "all mandis"
    fig.text(0.04, 0.975, f"KrishiPulse  |  {crop} - {where}", color=INK, fontsize=13, fontweight="bold", va="top")
    fig.text(0.04, 0.925, f"Modal price, last {days} days (Rs per quintal)", color=MUTED, fontsize=9.5, va="top")
    fig.text(0.04, 0.02, _footer(b), color=GOLD if b.synthetic else MUTED, fontsize=7.4, va="bottom", linespacing=1.5)
    fig.subplots_adjust(left=.11, right=.97, top=.80, bottom=.2)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=BG)
    plt.close(fig)
    return buf.getvalue()


ABOUT = [
    "KrishiPulse helps farmers in the Amravati region decide where and when to sell. It shows mandi prices, 7-day price",
    "estimates, a net-money comparison after costs, weather, arrivals and an AI assistant, in English and Marathi,",
    "on the web and on WhatsApp.",
]
HONEST = [
    "Forecasts are estimates, not guarantees, and this is not financial advice.",
    "Costs that are not entered are shown as unknown, never as zero.",
    "Open source (MIT licence): github.com/ashaydeshpande31/krishipulse",
]


def report_pdf(b, crop: str, mandi: str | None = None, p7: dict | None = None) -> bytes:
    """One A4 page: key numbers, a price chart, a mandi table and a short honest note about KrishiPulse."""
    plt = _plt()
    from matplotlib.backends.backend_pdf import PdfPages
    d = _crop_frame(b, crop, None, 60)
    latest = d[d["date"] == d["date"].max()].groupby("market")[["modal_price", "min_price", "max_price"]].mean()
    latest = latest.sort_values("modal_price", ascending=False)
    date = d["date"].max().date().isoformat()
    focus = mandi if mandi in latest.index else latest.index[0]

    fig = plt.figure(figsize=(8.27, 11.69))
    fig.patch.set_facecolor(BG)
    fig.text(0.07, 0.955, "KrishiPulse", color=INK, fontsize=26, fontweight="bold", va="top")
    fig.text(0.07, 0.918, f"Mandi price report  |  {crop}  |  data as of {date}", color=GOLD, fontsize=11.5, va="top")
    if b.synthetic:
        fig.text(0.07, 0.892, DEMO_STAMP, color="#ffd27a", fontsize=9.5, fontweight="bold", va="top")

    r = latest.loc[focus]
    facts = [("Latest modal price", f"Rs {r['modal_price']:,.0f}", f"{focus}, per quintal"),
             ("Min - Max", f"Rs {r['min_price']:,.0f} - {r['max_price']:,.0f}", focus),
             ("Best price today", f"Rs {latest['modal_price'].iloc[0]:,.0f}", latest.index[0])]
    if p7 and p7.get("yhat") is not None:
        rng = f"range {p7['lo']:,.0f} - {p7['hi']:,.0f}" if p7.get("lo") is not None else "estimate, not a price"
        facts.append(("7-day estimate", f"Rs {p7['yhat']:,.0f}", rng))
    else:
        facts.append(("7-day estimate", "not shown", "ask for a forecast with a mandi"))
    for i, (lab, val, sub) in enumerate(facts):
        x = 0.07 + i * 0.225
        fig.patches.append(plt.Rectangle((x - .01, .790), .21, .085, transform=fig.transFigure, facecolor=PANEL, edgecolor=GRID))
        fig.text(x, 0.866, lab, color=MUTED, fontsize=8, va="top")
        fig.text(x, 0.846, val, color=INK, fontsize=13, fontweight="bold", va="top")
        fig.text(x, 0.812, sub, color=MUTED, fontsize=7.5, va="top")

    ax = fig.add_axes([0.11, 0.47, 0.85, 0.25])
    _style(ax)
    _plot_lines(ax, d, None, None)
    fig.text(0.07, 0.775, f"{crop}: modal price in every mandi, last 60 days", color=INK, fontsize=10, fontweight="bold", va="top")

    fig.text(0.07, 0.425, "Latest price in each mandi (Rs per quintal)", color=INK, fontsize=10.5, fontweight="bold", va="top")
    tax = fig.add_axes([0.07, 0.275, 0.86, 0.13])
    tax.axis("off")
    cells = [[m, f"{v.modal_price:,.0f}", f"{v.min_price:,.0f}", f"{v.max_price:,.0f}", date] for m, v in latest.iterrows()]
    tbl = tax.table(cellText=cells, colLabels=["Mandi", "Modal", "Min", "Max", "Date"], loc="upper center", cellLoc="left")
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(8.5)
    tbl.scale(1, 1.28)
    for (row, _), cell in tbl.get_celld().items():
        cell.set_facecolor(GRID if row == 0 else PANEL)
        cell.set_edgecolor(BG)
        cell.get_text().set_color(GOLD if row == 0 else INK)

    fig.text(0.07, 0.248, "About KrishiPulse", color=INK, fontsize=10.5, fontweight="bold", va="top")
    fig.text(0.07, 0.226, "\n".join(ABOUT), color=MUTED, fontsize=8.6, va="top", linespacing=1.6)
    fig.text(0.07, 0.158, "Please note", color=INK, fontsize=10.5, fontweight="bold", va="top")
    fig.text(0.07, 0.136, "\n".join(("- " + h) for h in HONEST), color=MUTED, fontsize=8.6, va="top", linespacing=1.6)
    fig.text(0.07, 0.03, _footer(b), color=GOLD if b.synthetic else MUTED, fontsize=7.4, va="bottom", linespacing=1.5)

    buf = io.BytesIO()
    with PdfPages(buf, metadata={"Title": f"KrishiPulse report - {crop}", "Author": "KrishiPulse"}) as pdf:
        pdf.savefig(fig, facecolor=BG)
    plt.close(fig)
    return buf.getvalue()
