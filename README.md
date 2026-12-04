# MRI TogetherThon 2026 · Team 18: a placenta diffusion MRI pipeline

Our end-to-end pipeline for placenta diffusion MRI, from the Pulseq sequence to the ADC map, built in the
[MRI TogetherThon](https://mritogether.esmrmb.org/26m/) environment. Each stage follows its contract in
[`stages/`](stages) and reads the files the stage before it wrote. **All five stages are Team 18's own code**,
built from the hands-on notebooks; none is taken from another team.

```bash
bash run_pipeline.sh          # in the TogetherThon environment, from the repository's root
```

It reads the organisers' placenta phantoms from `~/material/data/phantoms` and downloads the organisers'
`phantom-utils` (fetal kicks) from their Zenodo record the first time. Nothing else is needed.

| Step | Day | Our code | Writes |
|---|---|---|---|
| 1 Sequence | 1 | [`day1/sequence/make_sequence.py`](day1/sequence/make_sequence.py) | `sequence.seq`, `bvals`, `bvecs` |
| 2 Simulation | 2 | [`day2/simulation/simulate_stage.jl`](day2/simulation/simulate_stage.jl) | `raw.mrd` |
| 3 Reconstruction | 2 | [`day2/reconstruction/recon_stage.py`](day2/reconstruction/recon_stage.py) + [`export_stage.jl`](day2/reconstruction/export_stage.jl) | `dwi.nii.gz` |
| 4 Post-processing | 3 | [`day3/postprocessing/postprocess_stage.py`](day3/postprocessing/postprocess_stage.py) | `dwi.nii.gz`, motion-corrected |
| 5 Analysis | 4 | [`day4/analysis/analysis_stage.py`](day4/analysis/analysis_stage.py) | `adc.nii.gz`, `metrics.json` |

Each stage writes into its own `output/` folder, and can also run on its own (`python3 <stage> [IN [OUT]]`,
`julia <stage> [IN [OUT]]`).

**Runtime**, measured in the environment on a fresh clone: 186 s in all (sequence 1 s, simulation 162 s,
reconstruction 20 s, post-processing 1 s, analysis 1 s); the largest process, the KomaMRI simulation, peaked at
2.6 GB.

## 1 · Sequence

A spin-echo EPI from our filled-in day 1 level 1 notebook: TE 47 ms, TR 8 s, 128 × 64 matrix with 48 of the
64 lines (partial Fourier 0.75), ramp sampling, one 3 mm slice; b = 0 and b = 500 s/mm² along x. The stage
joins the two volumes into one `sequence.seq` and labels every readout with its volume (`REP`) and k-space line
(`LIN`), so that the simulation writes the counters the contract asks for; it checks the k-space, the timing and
the labels it wrote.

![Sequence](docs/1_sequence.png)

## 2 · Simulation

KomaMRI on the organisers' 2D placenta phantom (intervillous space and outer tissue), with the maternal blood
flow, the mother's breathing and the fetal kicks. The acquisition starts at the peak of the second kick, so the
two volumes, one TR apart, see the placenta in different places, as in a real scan. One acquisition per k-space
line; `idx.repetition` is the volume and `idx.kspace_encode_step_1` the line.

![Simulation](docs/2_simulation.png)

## 3 · Reconstruction

The day 2 reconstruction (Lyu pipeline) on our own echoes: the readout delay and the even–odd phase error are
fitted on the b = 0 volume by minimum image entropy and applied to both volumes, the ramp samples are regridded
onto the Cartesian kx grid, and the partial Fourier is filled with zeros, as the contract asks. Without the fit,
a 3 µs hardware delay leaves N/2 ghosts at 86 % of the signal; with it, 4 %. At b = 500 the flow jets of the
spiral arteries go dark: the blood's pseudo-diffusion.

![Reconstruction](docs/3_reconstruction.png)

## 4 · Post-processing

Motion correction, with the tools of the day 3 hands-on: a rigid shift from the phase cross-correlation (the
breathing), then TV-L1 optical flow between the filled, smoothed outlines of the placenta (the kicks). Outlines
rather than intensities, because the diffusion weighting darkens the flow jets, which optical flow on intensities
takes for motion. Checked against the phantom's true motion
([`check_moco.py`](day3/postprocessing/check_moco.py)): the b = 500 volume sits 6.41 mm from the b = 0 volume on
average, 0.69 mm after correction. No denoising: the simulation is noise-free.

![Post-processing](docs/4_postprocessing.png)

## 5 · Analysis

The ADC map and the image quality metrics. With two b-values the ADC is the two-point value; with more, the
stage fits a mono-exponential over b ≥ 200 s/mm², denoises by a PCA across the b-values, and adds IVIM maps
(f, D\*, D) when there are at least four b-values below 200. `metrics.json` holds the noise level (from the
background, or from neighbouring voxels when the background is blank), the SNR and the N/2 ghost-to-signal ratio
at each b-value, and the ADC's median and spread. The ADC is near zero except in the flow jets: the phantom's
tissue has no Brownian diffusion, so only the flowing blood loses signal. On the day 3 placenta data (19
b-values, converted to the contract's format outside this repository) the same stage gives ADC 0.0016 mm²/s and
IVIM f 0.41.

![Analysis](docs/5_analysis.png)

## Day 4 · QC and segmentation (hands-on, on the shared scan, outside the pipeline)

The hands-on notebook of day 4, filled in with our answers and two go-further cells: [`day4/qc-segmentation/qc_segmentation_team18.ipynb`](day4/qc-segmentation/qc_segmentation_team18.ipynb)
(no images of the scan in it; the shared scan is the organisers', so it is not run by `run_pipeline.sh`). The
rules are fully automatic: the experts' mask is used only to evaluate, never to choose a threshold.

| What | Result |
|---|---|
| Volumes flagged by DTIPlayground (tuned) | 4 / 2 / 2 on TE117 / 161 / 205 (volumes 4, 79 dropouts, 58 motion; 20 noise, missed by the tool) |
| Noisy volume found from the background (new, no false alarm) | volume 20: background sigma 4.37 x its shell, robust z 337; 40 of 40 random seeds caught |
| `segment` (ranges read off the maps) | 12 086 voxels = 774 ml, one piece; Dice 0.618 against the experts' 625 ml, MSD 6.5 mm, HD95 16.5 mm |
| `segment_v2` (ranges re-estimated on the scan + MSK, an additional mask) | 711 ml; worst-case stability 0.832 to 0.861; Dice 0.634, MSD 6.0 mm, HD95 15.0 mm (for information) |
| Stability of `segment` (other MD, no QC, smoothing, parameters) | Dice 0.965 (DTIPlayground MD) and 0.898 (no QC) |
| What the QC changed | mask 939 to 774 ml, from dropping two intact b1000 volumes (93, 95), not from the faults |
| MSK instead of MD | 754 ml, Dice 0.649; no diffusion map 1 275 ml, Dice 0.556 |

![Noise outside the body, every volume](docs/day4_noise_qc.png)

Two cautions we measured: the stability check cannot see a stable but wrong mask (a shifted t2 range gives Dice 0.134 and
still passes), and dipy's MSDKI rounds the b-values to the nearest 100 (b750 becomes 800; use `bmag=0` for a
low-b protocol).

## What is where

- `day1` to `day4`: our code for each stage, its output, and the hands-on notebooks we filled in
  (`day1/pulseq/notebooks/level1_beginner_team18.ipynb`, `day3/moco-phantom/moco_phantom_team18.ipynb`,
  `day3/process-055T/process_data_team18.ipynb`, the last without the images of the shared scan; day 4:
  `day4/qc-segmentation/qc_segmentation_team18.ipynb`). Next to each filled notebook is an `.html` page of it,
  to read in a browser.
- `day2/simulation/tasks_1_2_simulate.jl`, `task_4_hw_delay.jl` and `day2/reconstruction/recon_team18.py`: the
  day 2 tasks (two phantom configurations × two b-values, a 3 µs hardware delay and its N/2 ghosts).
- `docs/make_figures.py` draws the figures above from the stages' outputs, after `run_pipeline.sh`.

## Limits

- The phantom has no Brownian diffusion, so the ADC of the tissue is near zero; a tissue diffusivity in the
  phantom would give a realistic one.
- The simulation is noise-free: `noise_sigma` measures the reconstruction's background, not thermal noise.
- Two b-values give a two-point ADC; IVIM needs more low b-values (the analysis code handles them).
