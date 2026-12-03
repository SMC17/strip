"""Demo: where the section aero oracle was checked against measured polars, and where the wings fly.

``python -m demos.validation_ladson`` (from ``tools/gym``; ≈ 10 s). Writes
``demos/results/validation_ladson/``: ``ladson_polars.png``, ``re_bands.png``, ``report.md``,
``summary.json``, ``evidence.jsonl``.

Live part: NACA 0012 at Re 6×10⁶, tripped, from Ladson NASA TM-4074 (vendored, 3 grit sizes) vs three
oracles — NeuralFoil ``xlarge``, the gym's section oracle (NeuralFoil ``small`` on the gym's NACA
4-digit geometry) and the analytic fallback. Committed part: the 453-polar UIUC LSAT + Ladson
validation report (``reports/validation/neuralfoil_polar_validation.json``; LSAT needs a data cache
that is not in git, so this demo reads the committed numbers instead of recomputing them), shown
per Reynolds band next to the operating Reynolds numbers of the ``wing_search`` wings.

Honest limits: 2-D sections only (no 3-D or tunnel-to-flight corrections); low-Re tunnel data
scatter by ~0.01–0.02 in C_d; the validation criterion (median |ΔC_L| ≤ 0.05 and median |E_CD| ≤ 15 %
over attached points) is a convention. Not FAA / EASA, not ARP6983 / ED-324.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from strip_uas_v0.validation import CD_TOL_PCT, CL_TOL, load_ladson, predict
from strip_uas_v0.wing import WingState

from ._common import out_dir, plt, provenance, showcase, write_jsonl

NAME = "validation_ladson"
REPORT = Path(__file__).resolve().parents[1] / "reports" / "validation" / "neuralfoil_polar_validation.json"
ORACLES = {"neuralfoil_xlarge": "tab:blue", "gym_section": "tab:orange", "analytic": "tab:green"}
NU_AIR, V_CRUISE = 1.5e-5, 22.0


def _wing_res() -> dict[str, dict[str, float]]:
    out = {"parent": WingState()}
    ws = Path(__file__).resolve().parent / "results" / "wing_search" / "summary.json"
    if ws.is_file():
        for arm, b in json.loads(ws.read_text())["best"].items():
            if b:
                out[f"best {arm}"] = WingState.from_vector(b["wing"])
    return {k: {"Re_root": V_CRUISE * w.chord_root_m / NU_AIR, "Re_mac": V_CRUISE * w.mac_m() / NU_AIR,
                "Re_tip": V_CRUISE * w.chord_tip_m() / NU_AIR} for k, w in out.items()}


def main() -> dict[str, Any]:
    d = out_dir(NAME)
    p = plt()
    pol = load_ladson()
    rows = [provenance(NAME, source="Ladson NASA TM-4074, NACA 0012, Re 6e6, M 0.15, tripped")]
    live: dict[str, dict[str, Any]] = {o: {"dcl": [], "ecd": []} for o in ORACLES}
    fig, axs = p.subplots(1, 2, figsize=(10.4, 4.2))
    for k, P in enumerate(pol):
        m = P.attached_mask
        axs[0].scatter(P.alpha, P.cl, s=14, c="k", marker="os^"[k % 3], label=f"measured, {P.meta['grit']}")
        axs[1].scatter(P.cd * 1e4, P.cl, s=14, c="k", marker="os^"[k % 3])
        for o, c in ORACLES.items():
            r = predict(P, o)
            if r is None:
                continue
            if k == 0:
                axs[0].plot(P.alpha, r["cl"], color=c, lw=1.6, label=o)
                axs[1].plot(r["cd"] * 1e4, r["cl"], color=c, lw=1.6)
            dcl = r["cl"][m] - P.cl[m]
            ecd = (P.cd[m] - r["cd"][m]) / P.cd[m] * 100
            live[o]["dcl"] += list(map(float, dcl))
            live[o]["ecd"] += list(map(float, ecd))
            for a, cm, cp, dm, dp in zip(P.alpha[m], P.cl[m], r["cl"][m], P.cd[m], r["cd"][m]):
                rows.append({"type": "point", "polar": P.source, "oracle": o, "alpha": float(a), "cl_meas": float(cm),
                             "cl_pred": float(cp), "cd_meas": float(dm), "cd_pred": float(dp)})
    axs[0].set_xlabel("α [deg]")
    axs[0].set_ylabel("C_l")
    axs[0].legend(fontsize=7)
    axs[0].set_title("Lift (all points; stats use attached flow only)", fontsize=9)
    axs[1].set_xlabel("C_d × 10⁴")
    axs[1].set_ylabel("C_l")
    axs[1].set_xlim(0, 300)
    axs[1].set_title("Drag polar", fontsize=9)
    fig.suptitle("NACA 0012, Re 6×10⁶, tripped — Ladson NASA TM-4074 vs section oracles")
    fig.tight_layout()
    figs = [d / "ladson_polars.png"]
    fig.savefig(figs[-1])
    p.close(fig)
    live_s = {o: {"n": len(v["dcl"]), "median_abs_dCL": float(np.median(np.abs(v["dcl"]))),
                  "median_abs_E_CD_pct": float(np.median(np.abs(v["ecd"]))),
                  "within_criterion": bool(np.median(np.abs(v["dcl"])) <= CL_TOL and np.median(np.abs(v["ecd"])) <= CD_TOL_PCT)}
              for o, v in live.items() if v["dcl"]}
    # ---------------------------------------------------------------- committed LSAT report, by Re band
    rep = json.loads(REPORT.read_text())
    bands = ["0e+00-1e+05", "1e+05-2e+05", "2e+05-6e+05", "1e+06-2e+07"]
    edges = [(1e4, 1e5), (1e5, 2e5), (2e5, 5.5e5), (1e6, 2e7)]
    show = ("neuralfoil_small", "neuralfoil_xlarge", "gym_section")
    fig, axs = p.subplots(1, 2, figsize=(10.4, 4.0), sharex=True)
    for o, c in zip(show, ("tab:purple", "tab:blue", "tab:orange")):
        bb = rep["per_oracle"][o]["by_Re_band"]
        for ax, key, tol in ((axs[0], "median_abs_dCL", CL_TOL), (axs[1], "median_abs_E_CD_pct", CD_TOL_PCT)):
            for (lo, hi), b in zip(edges, bands):
                v = bb.get(b, {})
                if v.get("n"):
                    ax.plot([lo, hi], [v[key]] * 2, color=c, lw=3, solid_capstyle="butt")
            ax.plot([], [], color=c, lw=3, label=o)
    for ax, tol, lab in ((axs[0], CL_TOL, "median |ΔC_l|"), (axs[1], CD_TOL_PCT, "median |E_Cd| [%]")):
        ax.axhline(tol, color="k", ls="--", lw=0.8, label="criterion (convention)")
        ax.set_xscale("log")
        ax.set_ylabel(lab)
        ax.set_xlabel("chord Reynolds number")
    wr = _wing_res()
    for i, (k, v) in enumerate(wr.items()):
        for ax in axs:
            ax.axvspan(v["Re_tip"], v["Re_root"], color="tab:gray", alpha=0.06)
            ax.axvline(v["Re_mac"], color="tab:gray", lw=0.8, ls=":")
    axs[0].text(wr["parent"]["Re_mac"], axs[0].get_ylim()[1] * 0.95, " wing_search wings\n (tip–root band, MAC dotted)",
                fontsize=7, va="top")
    axs[0].legend(fontsize=7, loc="upper right")
    fig.suptitle(f"Committed validation: {rep['n_polars']} measured polars, {rep['n_airfoils']} airfoils (UIUC LSAT + Ladson), attached flow")
    fig.tight_layout()
    figs.append(d / "re_bands.png")
    fig.savefig(figs[-1])
    p.close(fig)
    band_s = {o: {b: {k: rep["per_oracle"][o]["by_Re_band"].get(b, {}).get(k) for k in
                      ("n", "median_abs_dCL", "median_abs_E_CD_pct", "validated")} for b in bands} for o in show}
    rows.append({"type": "committed_report", "schema": rep["schema"], "n_polars": rep["n_polars"], "by_band": band_s})
    rows.append({"type": "wing_reynolds", **wr})
    write_jsonl(d / "evidence.jsonl", rows)
    md = [f"# Demo: section-oracle validation vs measured polars ({NAME})", "",
          "Command: `python -m demos.validation_ladson` (from `tools/gym`), or `make demo-validation`.", "",
          "## Live: NACA 0012, Re 6×10⁶, tripped (Ladson NASA TM-4074, 3 grit sizes, attached flow)", "",
          f"| oracle | points | median abs ΔC_l | median abs E_Cd | within criterion (≤ {CL_TOL}, ≤ {CD_TOL_PCT:.0f} %) |",
          "|---|---|---|---|---|"]
    for o, v in live_s.items():
        md.append(f"| {o} | {v['n']} | {v['median_abs_dCL']:.3f} | {v['median_abs_E_CD_pct']:.1f} % | {'yes' if v['within_criterion'] else 'no'} |")
    md += ["", "## Committed: 453 polars by Reynolds band (attached flow)", "",
           "| oracle | Re band | n | median abs ΔC_l | median abs E_Cd | validated |", "|---|---|---|---|---|---|"]
    for o, bs in band_s.items():
        for b, v in bs.items():
            if v["n"]:
                md.append(f"| {o} | {b} | {v['n']} | {v['median_abs_dCL']:.3f} | {v['median_abs_E_CD_pct']:.1f} % | "
                          f"{'yes' if v['validated'] else 'no'} |")
    md += ["", "Operating chord Reynolds numbers at 22 m/s (ν = 1.5×10⁻⁵ m²/s convention):", "",
           "| wing | tip | MAC | root |", "|---|---|---|---|"]
    for k, v in wr.items():
        md.append(f"| {k} | {v['Re_tip']:.2e} | {v['Re_mac']:.2e} | {v['Re_root']:.2e} |")
    gs = band_s["gym_section"]["2e+05-6e+05"]
    ns = band_s["neuralfoil_small"]["2e+05-6e+05"]
    md += ["", "What the numbers say:", "",
           f"* NACA 0012, tripped, Re 6×10⁶: NeuralFoil xlarge on the measured geometry is well inside the criterion "
           f"(|ΔC_l| {live_s['neuralfoil_xlarge']['median_abs_dCL']:.3f}); the gym's section oracle is "
           f"{'inside' if live_s['gym_section']['within_criterion'] else 'just outside'} on lift "
           f"(|ΔC_l| {live_s['gym_section']['median_abs_dCL']:.3f} vs {CL_TOL}) with drag at "
           f"{live_s['gym_section']['median_abs_E_CD_pct']:.1f} %. Same small network as `neuralfoil_small` "
           f"(|ΔC_l| {band_s['neuralfoil_small']['1e+06-2e+07']['median_abs_dCL']:.3f} on the true coordinates), so the gap is "
           "the gym's shape parameterisation (its own Kulfan fit of the NACA 4-digit section), not the network.",
           f"* The `wing_search` wings fly at chord Re ≈ {min(v['Re_tip'] for v in wr.values()):.1e}–"
           f"{max(v['Re_root'] for v in wr.values()):.1e}. In the 2–6×10⁵ band NeuralFoil on true geometry meets the "
           f"criterion (|ΔC_l| {ns['median_abs_dCL']:.3f}, |E_Cd| {ns['median_abs_E_CD_pct']:.1f} %); the gym's oracle does not "
           f"(|ΔC_l| {gs['median_abs_dCL']:.3f}, |E_Cd| {gs['median_abs_E_CD_pct']:.1f} %), and no band is validated for it. "
           f"Tapered tips (lowest tip here {min(v['Re_tip'] for v in wr.values()):.1e}) reach the 1–2×10⁵ band, which is not "
           "validated for any oracle.",
           "* So the wing-search gains are rankings inside a NACA 4-digit design space by an oracle that is about 0.06 "
           "off in C_l on real low-Re sections. That is the envelope to quote with them; a NeuralFoil-on-true-geometry or "
           "XFOIL re-check of the final section is the next fidelity step.", "",
           "![Ladson polars](ladson_polars.png)", "", "![Re bands](re_bands.png)", "",
           "Honest limits: 2-D sections only; tunnel corrections as published; low-Re drag scatter ~0.01–0.02 between "
           "tunnels; the validation criterion is a convention. Not FAA / EASA, not ARP6983 / ED-324.", ""]
    (d / "report.md").write_text("\n".join(md))
    (d / "summary.json").write_text(json.dumps({"ladson_live": live_s, "committed_by_band": band_s, "wing_reynolds": wr}, indent=1))
    print("\n".join(md))
    print("showcase:", showcase(figs, "strip"))
    return live_s


if __name__ == "__main__":
    main()
