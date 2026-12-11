"""Generate every data figure in the paper from results/, or fail loudly.

Rules this script follows, which are the same rules the tables follow:

  * No number is typed in here. Every value is read from results/*.json.
  * If a results file is missing, the figure is SKIPPED and named in the
    summary. It is never drawn from a placeholder, and the script exits
    non-zero so a build cannot quietly produce a paper with invented
    figures.
  * Vector PDF output, so the figures stay sharp at any zoom and embed
    cleanly in LaTeX.
  * A colour-blind-safe palette, and every series is also distinguishable
    by marker or hatch, because a reviewer may print the paper greyscale.

Usage:  python scripts/16_figures.py
Output: paper/generated/figures/*.pdf
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
OUT = ROOT / "paper" / "generated" / "figures"

# Okabe-Ito: colour-blind safe.
BLUE, ORANGE, GREEN, RED = "#0072B2", "#E69F00", "#009E73", "#D55E00"
GREY, PURPLE = "#555555", "#CC79A7"

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "DejaVu Serif"],
    "font.size": 8,
    "axes.labelsize": 8,
    "axes.titlesize": 8.5,
    "xtick.labelsize": 7,
    "ytick.labelsize": 7,
    "legend.fontsize": 7,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.alpha": 0.25,
    "grid.linewidth": 0.5,
    "figure.dpi": 150,
    "savefig.bbox": "tight",
    "savefig.pad_inches": 0.02,
})

# IEEE two-column: a single column is about 3.4in wide.
COL, WIDE = 3.4, 7.0

made: list[str] = []
skipped: list[str] = []


def load(name: str):
    p = RES / name
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8", errors="replace"))
    except Exception as e:  # noqa: BLE001
        print(f"[!] {name} did not parse: {e}")
        return None


def save(fig, stem: str, caption_note: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{stem}.pdf"
    fig.savefig(path)
    plt.close(fig)
    made.append(stem)
    print(f"  [+] {stem}.pdf  -- {caption_note}")


def skip(stem: str, why: str) -> None:
    skipped.append(f"{stem} ({why})")
    print(f"  [-] {stem} SKIPPED: {why}")


PRETTY = {
    "rules": "Hand rules",
    "logreg_payment": "LogReg (payment)",
    "rf_payment": "Random forest (payment)",
    "xgb_payment": "XGBoost (payment)",
    "lgbm_payment": "LightGBM (payment)",
    "conv_score_only": "Conversation score only",
    "xgb_conv_only": "XGBoost (conversation)",
    "keyword_rules_v0": "Keyword rules",
    "late_fusion": "Late fusion",
    "gated_fusion": "Gated fusion",
    "feature_fusion": "Feature fusion (ours)",
}


# ----------------------------------------------------------------- fig 1
def fig_main(exp) -> None:
    """PR-AUC per arm with pooled bootstrap 95% CI."""
    ci = exp.get("pooled_bootstrap_ci_pr_auc")
    if not ci:
        return skip("fig_main_prauc", "no pooled_bootstrap_ci_pr_auc")
    rows = sorted(ci.items(), key=lambda kv: kv[1]["mean"])
    labels = [PRETTY.get(k, k) for k, _ in rows]
    means = [v["mean"] for _, v in rows]
    lo = [v["mean"] - v["lo"] for _, v in rows]
    hi = [v["hi"] - v["mean"] for _, v in rows]
    ours = [k == exp.get("protocol", {}).get("ours", "feature_fusion") for k, _ in rows]

    fig, ax = plt.subplots(figsize=(COL, 2.9))
    y = range(len(rows))
    # Drawn per point: errorbar's ecolor takes one colour, not a sequence.
    for i, (m, l, h, o) in enumerate(zip(means, lo, hi, ours)):
        ax.errorbar([m], [i], xerr=[[l], [h]], fmt="none",
                    ecolor=BLUE if o else GREY, elinewidth=1.1, capsize=2)
    for i, (m, o) in enumerate(zip(means, ours)):
        ax.plot(m, i, marker="D" if o else "o", ms=4.2 if o else 3.4,
                color=BLUE if o else GREY, zorder=3)
    ax.set_yticks(list(y))
    ax.set_yticklabels(labels)
    ax.set_xlabel("PR-AUC (pooled over seeds, 95% bootstrap CI)")
    ax.set_xlim(0, 1)
    n_boot = rows[0][1].get("n_boot")
    ax.set_title(f"Detection quality by arm ({n_boot} bootstrap resamples)")
    save(fig, "fig_main_prauc", "main result, all arms with CI")


# ----------------------------------------------------------------- fig 2
def fig_observability(exp) -> None:
    """RQ-b: what the signal is worth at partial handset coverage."""
    rq = exp.get("rq_b_observability")
    if not rq:
        return skip("fig_observability", "no rq_b_observability")
    x = [r["observability"] * 100 for r in rq]
    y = [r["pr_auc_mean"] for r in rq]
    sd = [r.get("pr_auc_std", 0.0) for r in rq]
    rec = [r.get("recall_at_fpr_0.001_mean") for r in rq]

    fig, ax = plt.subplots(figsize=(COL, 2.2))
    ax.fill_between(x, [a - b for a, b in zip(y, sd)],
                    [a + b for a, b in zip(y, sd)], color=BLUE, alpha=0.15, lw=0)
    ax.plot(x, y, marker="o", ms=3.6, color=BLUE, lw=1.3, label="PR-AUC")
    if all(v is not None for v in rec):
        ax.plot(x, rec, marker="s", ms=3.2, color=ORANGE, lw=1.1, ls="--",
                label="Recall @ FPR $10^{-3}$")
    # The payment-only floor is the 0% point: it is what the bank has today.
    ax.axhline(y[0], color=GREY, lw=0.8, ls=":")
    ax.annotate("payment-only floor", xy=(x[-1], y[0]), xytext=(-2, 3),
                textcoords="offset points", ha="right", fontsize=6.3, color=GREY)
    ax.set_xlabel("Handset coverage: scam conversations the bank can see (%)")
    ax.set_ylabel("Score")
    ax.set_ylim(0, 1)
    ax.legend(frameon=False, loc="lower right")
    ax.set_title("RQ-b: value under partial observability")
    save(fig, "fig_observability", "RQ-b coverage sweep, shaded band = 1 s.d.")


# ----------------------------------------------------------------- fig 3
def fig_tau(exp) -> None:
    """The decay constant was fitted, not hand-picked. Show the sweep."""
    sel = (exp.get("protocol") or {}).get("tau_selection") or {}
    sweep = sel.get("sweep")
    if not sweep:
        return skip("fig_tau_sweep", "no protocol.tau_selection.sweep")
    x = [s["tau_minutes"] for s in sweep]
    y = [s["val_pr_auc"] for s in sweep]
    chosen = sel.get("chosen_tau_minutes")

    fig, ax = plt.subplots(figsize=(COL, 1.95))
    ax.plot(x, y, marker="o", ms=3.4, color=BLUE, lw=1.2)
    if chosen is not None:
        cy = next((s["val_pr_auc"] for s in sweep if s["tau_minutes"] == chosen), None)
        if cy is not None:
            ax.plot([chosen], [cy], marker="D", ms=6, mfc="none", mec=RED, mew=1.4)
            ax.annotate(f"selected $\\tau={chosen}$ min", xy=(chosen, cy),
                        xytext=(6, -10), textcoords="offset points",
                        fontsize=6.5, color=RED)
    ax.set_xscale("log")
    ax.set_xticks(x)
    ax.set_xticklabels([str(v) for v in x])
    ax.minorticks_off()
    ax.set_xlabel(r"Evidence decay constant $\tau$ (minutes, log scale)")
    ax.set_ylabel("Validation PR-AUC")
    ax.set_title(r"$\tau$ selected on validation data")
    save(fig, "fig_tau_sweep", "tau sweep; note the narrow y-range")


# ----------------------------------------------------------------- fig 4
def fig_policy(exp) -> None:
    """The operating point that matters: value stopped vs customers held."""
    pol = exp.get("policy")
    if not pol:
        return skip("fig_policy", "no policy block")
    fig, ax = plt.subplots(figsize=(COL, 2.3))
    ours_key = (exp.get("protocol") or {}).get("ours", "feature_fusion")
    for k, v in pol.items():
        x = v.get("mean_false_holds_per_1000")
        y = v.get("mean_scam_value_stopped_pct")
        if x is None or y is None:
            continue
        is_ours = k == ours_key
        ax.scatter([x], [y], s=46 if is_ours else 28,
                   marker="D" if is_ours else "o",
                   color=BLUE if is_ours else GREY, zorder=3)
        ax.annotate(PRETTY.get(k, k), xy=(x, y), xytext=(5, -1),
                    textcoords="offset points", fontsize=6.4,
                    color=BLUE if is_ours else GREY)
    ax.set_xlabel("False holds per 1,000 legitimate payments  (lower is better)")
    ax.set_ylabel("Scam value stopped (%)")
    ax.set_title("Cost-sensitive operating points")
    # Generous right margin: the rightmost label is drawn outward and was
    # clipping at the canvas edge.
    ax.margins(x=0.42, y=0.20)
    save(fig, "fig_policy", "policy trade-off, up-and-left is better")


# ----------------------------------------------------------------- fig 5
def fig_paraphrase() -> None:
    """The result that does not flatter the method. It belongs in the paper."""
    pr = load("paraphrase_robustness.json")
    if not pr:
        return skip("fig_paraphrase", "no paraphrase_robustness.json")
    labels = ["Original", "LLM paraphrase"]
    model = [pr.get("mean_score_original"), pr.get("mean_score_paraphrased")]
    caught_m = [pr.get("model_caught_original"), pr.get("model_caught_paraphrased")]
    caught_r = [pr.get("rules_caught_original"), pr.get("rules_caught_paraphrased")]
    n = pr.get("n_pairs")
    if None in model or None in caught_m:
        return skip("fig_paraphrase", "paraphrase file missing expected keys")

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(COL, 2.45))
    a1.bar(labels, model, color=[GREY, RED], width=0.58)
    thr = pr.get("threshold")
    if thr is not None:
        a1.axhline(thr, color="black", lw=0.9, ls="--")
        # Axes coordinates, so the label cannot be placed outside the view
        # and silently vanish -- which is what happened with data coords.
        a1.text(0.97, thr + 0.015, f"threshold {thr}", transform=a1.get_yaxis_transform(),
                ha="right", va="bottom", fontsize=6.0)
    a1.set_ylabel("Mean detector score")
    a1.set_ylim(0, max(1.0, thr or 0) * 1.05)
    a1.tick_params(axis="x", labelrotation=12)

    xs = range(len(labels))
    a2.bar([i - 0.19 for i in xs], caught_m, width=0.36, color=RED, label="Model")
    if None not in caught_r:
        a2.bar([i + 0.19 for i in xs], caught_r, width=0.36, color=BLUE,
               hatch="//", label="Keyword rules")
    a2.set_xticks(list(xs))
    a2.set_xticklabels(labels)
    a2.set_ylabel(f"Caught (of {n})")
    # Headroom for the legend, which previously sat on top of the bars and
    # the y-axis label.
    a2.set_ylim(0, (n or 12) * 1.34)
    a2.legend(frameon=False, loc="upper center", ncol=2, columnspacing=0.9,
              handlelength=1.2, borderaxespad=0.1)
    a2.tick_params(axis="x", labelrotation=12)
    fig.suptitle("A negative result: paraphrase evades the learned detector", y=1.03)
    fig.subplots_adjust(wspace=0.52)
    save(fig, "fig_paraphrase", "RQ-d, the evasion result")


# ----------------------------------------------------------------- fig 6
def fig_channel_transfer() -> None:
    """Trained on SMS, deployed on calls: the drop is the point."""
    ct = load("channel_transfer.json")
    if not ct:
        return skip("fig_channel_transfer", "no channel_transfer.json")
    sms, call = ct.get("sms_test_pr_auc"), ct.get("model_pr_auc_on_calls")
    if sms is None or call is None:
        return skip("fig_channel_transfer", "missing PR-AUC keys")
    fig, ax = plt.subplots(figsize=(COL, 1.9))
    bars = ax.bar(["SMS (trained on)", "Call transcripts"], [sms, call],
                  color=[BLUE, RED], width=0.5)
    for b, v in zip(bars, [sms, call]):
        ax.annotate(f"{v:.3f}", xy=(b.get_x() + b.get_width() / 2, v),
                    xytext=(0, 2), textcoords="offset points",
                    ha="center", fontsize=7)
    ax.set_ylabel("PR-AUC")
    ax.set_ylim(0, 1.08)
    n_s, n_b = ct.get("n_scam_call"), ct.get("n_benign_call")
    ax.set_title(f"Channel transfer (calls: {n_s} scam / {n_b} benign)")
    save(fig, "fig_channel_transfer", "cross-channel generalisation gap")


# ----------------------------------------------------------------- fig 7
def fig_language() -> None:
    """False alarms by language, on minimal pairs with identical intent."""
    lp = load("language_probe.json")
    if not lp:
        return skip("fig_language", "no language_probe.json")
    keys = [k for k in ("english", "hinglish", "devanagari") if isinstance(lp.get(k), dict)]
    if not keys:
        return skip("fig_language", "no language groups present")
    names = {"english": "English", "hinglish": "Hinglish", "devanagari": "Devanagari"}
    far = [lp[k].get("false_alarm_rate") for k in keys]
    mean = [lp[k].get("mean") for k in keys]
    if any(v is None for v in far):
        return skip("fig_language", "missing false_alarm_rate")

    fig, ax = plt.subplots(figsize=(COL, 1.95))
    xs = range(len(keys))
    ax.bar([i - 0.19 for i in xs], far, width=0.36, color=RED,
           label="False-alarm rate")
    if all(v is not None for v in mean):
        ax.bar([i + 0.19 for i in xs], mean, width=0.36, color=GREY,
               hatch="//", label="Mean score")
    ax.set_xticks(list(xs))
    ax.set_xticklabels([names[k] for k in keys])
    ax.set_ylabel("Rate / score")
    ax.set_ylim(0, max([v for v in far + [m for m in mean if m is not None]]) * 1.45)
    ax.legend(frameon=False, loc="upper center", ncol=2, columnspacing=0.9,
              handlelength=1.2)
    ax.set_title(f"Language probe: {lp.get('n_pairs', '?')} benign minimal pairs")
    save(fig, "fig_language", "language fairness probe, negatives only")


# ----------------------------------------------------------------- fig 8
def fig_significance(exp) -> None:
    """Paired bootstrap deltas against ours, with the zero line visible."""
    sig = exp.get("significance_vs_ours")
    if not sig:
        return skip("fig_significance", "no significance_vs_ours")
    rows = []
    for k, v in sig.items():
        other = k.replace("feature_fusion_vs_", "")
        rows.append((PRETTY.get(other, other), v["observed_delta"],
                     v["ci_lo"], v["ci_hi"], v.get("p_value")))
    rows.sort(key=lambda r: r[1])          # weakest advantage first
    fig, ax = plt.subplots(figsize=(COL, 2.8))
    for i, (lab, d, lo, hi, pv) in enumerate(rows):
        crosses = lo <= 0 <= hi
        c = ORANGE if crosses else BLUE
        ax.errorbar([d], [i], xerr=[[d - lo], [hi - d]], fmt="none",
                    ecolor=c, elinewidth=1.1, capsize=2)
        ax.plot(d, i, marker="D" if crosses else "o", ms=4.2 if crosses else 3.4,
                color=c, zorder=3)
    ax.axvline(0, color="black", lw=0.9, ls="--")
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r[0] for r in rows])
    ax.set_xlabel("PR-AUC advantage of feature fusion (95% CI)")
    ax.set_title("Paired bootstrap on identical test rows")
    # Name the one comparison that does not reach significance.
    for i, (lab, d, lo, hi, pv) in enumerate(rows):
        if lo <= 0 <= hi:
            ax.annotate("CI spans zero", xy=(hi, i), xytext=(6, -2),
                        textcoords="offset points", fontsize=6.2, color=ORANGE)
    save(fig, "fig_significance", "forest plot, orange = not significant")


# ----------------------------------------------------------------- fig 9
def fig_calibration(exp) -> None:
    """Ranking is not enough: a cost-sensitive policy compares probabilities."""
    agg = exp.get("aggregate")
    if not agg:
        return skip("fig_calibration", "no aggregate block")
    rows = [(PRETTY.get(k, k), v["ece"]["mean"], k) for k, v in agg.items()
            if isinstance(v.get("ece"), dict)]
    if not rows:
        return skip("fig_calibration", "no ece values")
    rows.sort(key=lambda r: r[1])
    ours_key = (exp.get("protocol") or {}).get("ours", "feature_fusion")
    fig, ax = plt.subplots(figsize=(COL, 2.7))
    ax.barh(range(len(rows)), [r[1] for r in rows],
            color=[BLUE if r[2] == ours_key else GREY for r in rows], height=0.62)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r[0] for r in rows])
    ax.set_xlabel("Expected calibration error (lower is better)")
    ax.set_title("Calibration by arm")
    save(fig, "fig_calibration", "ECE per arm")


# ---------------------------------------------------------------- fig 10
def fig_privacy(exp) -> None:
    """RQ-c: what detection is lost by disclosing less."""
    rq = exp.get("rq_c_privacy")
    if not rq:
        return skip("fig_privacy", "no rq_c_privacy")
    names = {"envelope_score_and_strongest_tactics": "Minimal envelope\n(score + top tactics)",
             "fuller_disclosure_all_window_tactics": "Fuller disclosure\n(all window tactics)"}
    labs = [names.get(r["disclosure"], r["disclosure"]) for r in rq]
    pr = [r["pr_auc_mean"] for r in rq]
    rec = [r.get("recall_at_fpr_0.001_mean") for r in rq]
    xs = range(len(rq))
    fig, ax = plt.subplots(figsize=(COL, 2.1))
    ax.bar([i - 0.19 for i in xs], pr, width=0.36, color=BLUE, label="PR-AUC")
    if all(v is not None for v in rec):
        ax.bar([i + 0.19 for i in xs], rec, width=0.36, color=GREY, hatch="//",
               label="Recall @ FPR $10^{-3}$")
    for i, v in enumerate(pr):
        ax.annotate(f"{v:.4f}", xy=(i - 0.19, v), xytext=(0, 2),
                    textcoords="offset points", ha="center", fontsize=6.2)
    ax.set_xticks(list(xs)); ax.set_xticklabels(labs, fontsize=6.4)
    ax.set_ylim(0, 1.0)
    ax.set_ylabel("Score")
    ax.legend(frameon=False, loc="upper right", fontsize=6.2)
    ax.set_title("RQ-c: the privacy exchange rate")
    save(fig, "fig_privacy", "RQ-c disclosure levels")


# ---------------------------------------------------------------- fig 11
def fig_seed_spread(exp) -> None:
    """Five seeds is few. Show the spread rather than only the mean."""
    agg = exp.get("aggregate")
    if not agg:
        return skip("fig_seed_spread", "no aggregate block")
    want = ["feature_fusion", "gated_fusion", "late_fusion", "xgb_conv_only",
            "rf_payment", "xgb_payment"]
    rows = [(PRETTY.get(k, k), agg[k]["pr_auc"].get("per_seed"))
            for k in want if k in agg and agg[k]["pr_auc"].get("per_seed")]
    if not rows:
        return skip("fig_seed_spread", "no per_seed values")
    fig, ax = plt.subplots(figsize=(COL, 2.4))
    for i, (lab, vals) in enumerate(rows):
        ax.scatter(vals, [i] * len(vals), s=15, color=GREY, zorder=3, alpha=0.85)
        m = sum(vals) / len(vals)
        ax.plot([m], [i], marker="|", ms=14, color=BLUE, mew=1.8, zorder=4)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r[0] for r in rows])
    ax.set_xlabel("PR-AUC, one point per seed (bar = mean)")
    ax.set_title(f"Seed-to-seed spread ({len(rows[0][1])} seeds)")
    save(fig, "fig_seed_spread", "per-seed variability")


# ---------------------------------------------------------------- fig 12
def fig_latency() -> None:
    """Serving behaviour under concurrency, including what it does badly."""
    lt = load("load_test.json")
    if not lt or not lt.get("runs"):
        return skip("fig_latency", "no load_test.json")
    runs = [r for r in lt["runs"] if r.get("ok")]
    if not runs:
        return skip("fig_latency", "load test recorded no successful requests")
    c = [r["concurrency"] for r in runs]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(COL, 2.0))
    for key, col, mk, lab in (("p50_ms", BLUE, "o", "p50"),
                              ("p95_ms", ORANGE, "s", "p95"),
                              ("p99_ms", RED, "^", "p99")):
        a1.plot(c, [r[key] for r in runs], marker=mk, ms=3.4, color=col, lw=1.1, label=lab)
    a1.set_xscale("log"); a1.set_yscale("log")
    a1.set_xticks(c); a1.set_xticklabels([str(v) for v in c]); a1.minorticks_off()
    a1.set_xlabel("Concurrency"); a1.set_ylabel("Latency (ms)")
    a1.legend(frameon=False, fontsize=6.2)
    a2.plot(c, [r["throughput_rps"] for r in runs], marker="o", ms=3.4,
            color=BLUE, lw=1.2)
    a2.set_xscale("log")
    a2.set_xticks(c); a2.set_xticklabels([str(v) for v in c]); a2.minorticks_off()
    a2.set_xlabel("Concurrency"); a2.set_ylabel("Throughput (req/s)")
    a2.set_ylim(0, max(r["throughput_rps"] for r in runs) * 1.25)
    fig.suptitle("Serving under load: latency rises, throughput falls", y=1.04)
    fig.subplots_adjust(wspace=0.55)
    save(fig, "fig_latency", "load test; throughput is flat")


# ---------------------------------------------------------------- fig 13
def fig_benign_weight() -> None:
    """The augmentation trade-off, which is a real cost we paid knowingly."""
    tm = load("text_model.json")
    if not tm or not tm.get("benign_weight_sweep"):
        return skip("fig_benign_weight", "no benign_weight_sweep")
    sw = tm["benign_weight_sweep"]
    w = [r["weight"] for r in sw]
    pr = [r["pr_auc"] for r in sw]
    fa = [r["probe_false_alarm_at_0.5"] for r in sw]
    shipped = tm.get("benign_weight")
    fig, ax = plt.subplots(figsize=(COL, 2.1))
    ax.plot(w, pr, marker="o", ms=3.4, color=BLUE, lw=1.2, label="PR-AUC (corpus)")
    ax.plot(w, fa, marker="s", ms=3.2, color=RED, lw=1.1, ls="--",
            label="False alarms on hard negatives")
    if shipped is not None:
        ax.axvline(shipped, color=GREY, lw=0.9, ls=":")
        ax.annotate(f"shipped w={shipped:g}", xy=(shipped, 0.5),
                    xytext=(4, 0), textcoords="offset points",
                    fontsize=6.3, color=GREY, rotation=90, va="center")
    ax.set_xscale("log")
    ax.set_xticks(w); ax.set_xticklabels([f"{v:g}" for v in w]); ax.minorticks_off()
    ax.set_xlabel("Weight on benign topical negatives (log scale)")
    ax.set_ylabel("Score / rate")
    ax.set_ylim(0, 1.05)
    ax.legend(frameon=False, fontsize=6.2, loc="center right")
    ax.set_title("Suppressing false alarms costs corpus PR-AUC")
    save(fig, "fig_benign_weight", "augmentation trade-off")


def main() -> int:
    exp = load("experiments.json")
    print("[i] writing figures to paper/generated/figures/")
    if exp:
        fig_main(exp)
        fig_observability(exp)
        fig_tau(exp)
        fig_policy(exp)
        fig_significance(exp)
        fig_calibration(exp)
        fig_privacy(exp)
        fig_seed_spread(exp)
    else:
        for s in ("fig_main_prauc", "fig_observability", "fig_tau_sweep",
                  "fig_policy", "fig_significance", "fig_calibration",
                  "fig_privacy", "fig_seed_spread"):
            skip(s, "results/experiments.json missing -- run scripts/04_experiments.py")
    fig_paraphrase()
    fig_channel_transfer()
    fig_language()
    fig_latency()
    fig_benign_weight()

    print(f"\n[i] {len(made)} figure(s) written")
    if skipped:
        print(f"[-] {len(skipped)} figure(s) SKIPPED, so the paper is incomplete:")
        for s in skipped:
            print(f"      {s}")
        print("    Run the missing experiment rather than drawing the figure by hand.")
        return 1
    print("[+] every figure the paper references was produced from results/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
