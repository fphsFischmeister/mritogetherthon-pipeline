"""MRI TogetherThon 2026 · Team 18 · one figure per pipeline step, for README.md, from the stages' output folders.

Run in the TogetherThon container, after run_pipeline.sh, from the repository's root:  python3 docs/make_figures.py
Writes docs/1_sequence.png ... docs/5_analysis.png.
"""
import json
from pathlib import Path

import h5py
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import nibabel as nib  # noqa: E402
import numpy as np  # noqa: E402
import pypulseq as pp  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
GAMMA = 42.577e6                                         # Hz/T
plt.rcParams.update({"font.size": 10, "axes.titlesize": 11})


def show(ax, img, title, **kw):
    ax.imshow(img.T, origin="lower", cmap=kw.pop("cmap", "gray"), **kw)
    ax.set_title(title); ax.set_xticks([]); ax.set_yticks([])


# 1 sequence: gradients of the b = 500 volume around its diffusion encoding, and the k-space of its readout
seq = pp.Sequence(); seq.read(str(ROOT / "day1/sequence/output/sequence.seq"))
bvals = np.atleast_1d(np.loadtxt(ROOT / "day1/sequence/output/bvals"))
waves = seq.waveforms_and_times(append_RF=True)[0]
k_adc = seq.calculate_kspace()[0]
n_vol = len(bvals)
per = k_adc.shape[1] // n_vol
t0 = 8.0                                                  # the second volume starts one TR (8 s) later
fig, ax = plt.subplots(1, 2, figsize=(12, 3.8), gridspec_kw=dict(width_ratios=[2.2, 1]), constrained_layout=True)
for w, name, colour in zip(waves[:3], ("Gx", "Gy", "Gz"), ("#257de0", "#f47230", "#00b894")):
    sel = (w[0] >= t0) & (w[0] <= t0 + 0.09)
    ax[0].plot((w[0][sel] - t0) * 1e3, w[1][sel] / GAMMA * 1e3, color=colour, lw=1.2, label=name)
ax[0].set_xlabel("time in the b = 500 volume (ms)"); ax[0].set_ylabel("gradient (mT/m)")
ax[0].legend(frameon=False, ncol=3); ax[0].set_title("Spin-echo EPI, TE 47 ms: diffusion gradients around the 180°, then the EPI readout")
kx, ky = k_adc[0, per:2 * per], k_adc[1, per:2 * per]
ax[1].plot(kx, ky, ".", ms=1, color="#257de0")
ax[1].set_xlabel("kx (1/m)"); ax[1].set_ylabel("ky (1/m)"); ax[1].set_title("k-space of one volume: 48 of 64 lines")
fig.suptitle(f"1 · Sequence: sequence.seq, {n_vol} volumes (b = " + ", ".join(f"{b:g}" for b in bvals) + " s/mm²), labels REP and LIN",
             x=0.01, ha="left", fontsize=12)
fig.savefig(DOCS / "1_sequence.png", dpi=90); plt.close(fig)

# 2 simulation: the raw k-space of each volume in raw.mrd, as the counters place it
with h5py.File(ROOT / "day2/simulation/output/raw.mrd", "r") as f:
    acq = f["dataset/data"][:]
heads = acq["head"]
reps = np.array([h["idx"]["repetition"] for h in heads]); lines = np.array([h["idx"]["kspace_encode_step_1"] for h in heads])
data = [np.asarray(d, np.float32).view(np.complex64) for d in acq["data"]]
n_s = max(len(d) for d in data)
fig, ax = plt.subplots(1, n_vol, figsize=(11, 3.6), constrained_layout=True)
for v in range(n_vol):
    k = np.zeros((64, n_s), complex)
    for r, l, d in zip(reps, lines, data):
        if r == v:
            k[l, :len(d)] = d
    ax[v].imshow(np.log1p(np.abs(k)), cmap="magma", aspect="auto", origin="lower")
    ax[v].set_title(f"raw.mrd, volume {v} (b = {bvals[v]:g}): {np.sum(reps == v)} lines")
    ax[v].set_xlabel("readout sample (ramps included)"); ax[v].set_ylabel("line (kspace_encode_step_1)")
fig.suptitle("2 · Simulation: KomaMRI on the placenta phantom (flow + breathing + fetal kicks), log |k|",
             x=0.01, ha="left", fontsize=12)
fig.savefig(DOCS / "2_simulation.png", dpi=90); plt.close(fig)

# 3 reconstruction and 4 post-processing
rec = nib.load(ROOT / "day2/reconstruction/output/dwi.nii.gz").get_fdata()[:, :, 0, :]
post = nib.load(ROOT / "day3/postprocessing/output/dwi.nii.gz").get_fdata()[:, :, 0, :]
level = np.percentile(rec[..., 0], 99.5)
fig, ax = plt.subplots(1, n_vol, figsize=(11, 3.2), constrained_layout=True)
for v in range(n_vol):
    show(ax[v], rec[..., v], f"dwi.nii.gz, b = {bvals[v]:g}", vmin=0, vmax=level)
fig.suptitle("3 · Reconstruction: readout delay and even–odd phase fitted by entropy, ramp regridding, zero-filled partial Fourier",
             x=0.01, ha="left", fontsize=12)
fig.savefig(DOCS / "3_reconstruction.png", dpi=90); plt.close(fig)


def overlay(a, b):
    return np.clip(np.stack([a / level, b / level, a / level], axis=-1), 0, 1)


fig, ax = plt.subplots(1, 2, figsize=(11, 3.2), constrained_layout=True)
for a, img, title in ((ax[0], rec, "before: b = 0 (magenta) and b = 500 (green)"),
                      (ax[1], post, "after: b = 500 moved onto b = 0")):
    a.imshow(np.transpose(overlay(img[..., 0], img[..., 1]), (1, 0, 2)), origin="lower")
    a.set_title(title); a.set_xticks([]); a.set_yticks([])
fig.suptitle("4 · Post-processing: rigid (phase cross-correlation) + non-rigid (TV-L1 on the outlines) registration",
             x=0.01, ha="left", fontsize=12)
fig.savefig(DOCS / "4_postprocessing.png", dpi=90); plt.close(fig)

# 5 analysis
adc = nib.load(ROOT / "day4/analysis/output/adc.nii.gz").get_fdata()[:, :, 0]
metrics = json.loads((ROOT / "day4/analysis/output/metrics.json").read_text())
fig, ax = plt.subplots(1, 2, figsize=(11, 3.4), gridspec_kw=dict(width_ratios=[1.6, 1]), constrained_layout=True)
im = ax[0].imshow(adc.T, origin="lower", cmap="viridis", vmin=0, vmax=0.004)
fig.colorbar(im, ax=ax[0], label="ADC (mm²/s)"); ax[0].set_xticks([]); ax[0].set_yticks([])
ax[0].set_title("adc.nii.gz: high only in the flow jets (the phantom has no Brownian diffusion)")
keys = ("object_voxels", "noise_sigma", "snr_b0", "snr_b500", "ghost_to_signal_b0", "ghost_to_signal_b500",
        "adc_median_mm2_s", "adc_iqr_mm2_s", "adc_definition")
text = "\n".join(f"{k}: {metrics[k]:.3g}" if isinstance(metrics[k], float) else f"{k}: {metrics[k]}" for k in keys if k in metrics)
ax[1].axis("off"); ax[1].text(0, 1, "metrics.json\n\n" + text, va="top", family="monospace", fontsize=9)
fig.suptitle("5 · Analysis: ADC map and image quality metrics", x=0.01, ha="left", fontsize=12)
fig.savefig(DOCS / "5_analysis.png", dpi=90); plt.close(fig)
print("wrote", sorted(p.name for p in DOCS.glob("*.png")))
