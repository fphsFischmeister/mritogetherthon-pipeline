"""MRI TogetherThon 2026 · Team 18 · sequence stage (day 1).

Writes the stage's files (stages/sequence/README.md) into a work folder:
  sequence.seq   one Pulseq file; its ADC events split into equal volumes, one volume after the other
  bvals, bvecs   FSL format, one column per volume

The volumes are our level 1 exports, each one full TR, written by our filled-in level 1 notebook
(../pulseq/notebooks/level1_beginner_team18.ipynb, run in Colab):
  level1/my_dwepi_M1.seq   b = 0                    MILESTONE = 1
  level1/my_dwepi_M2.seq   b = 500 s/mm², along x   MILESTONE = 2, the notebook's saved state
Both: spin-echo EPI, TE 47 ms, TR 8 s, 128 × 64 matrix, 48 of 64 lines (partial Fourier 0.75),
ramp sampling, no navigators, one 3 mm slice.

Every block of each export is copied in order, with its duration. Two labels are set on each ADC,
so that KomaMRI writes the counters the simulation stage's contract asks for into raw.mrd:
  REP = the volume, from 0   -> idx.repetition
  LIN = the k-space row      -> idx.kspace_encode_step_1
LIN is the row of the Ny-line Cartesian grid the readout's ky falls on, round(ky × FOVy) + Ny/2,
the rule of the day 2 reconstruction's KomaMRI exporter. The script checks what it wrote: per-volume
k-space and ADC timing identical to the exports, and the labels.

Run in the TogetherThon container:  python make_sequence.py [OUT]   (default: ./output, which the
simulation stage reads)
"""
import sys
from pathlib import Path

import numpy as np
import pypulseq as pp

HERE = Path(__file__).resolve().parent
WORK = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE / "output"
VOLUMES = [("level1/my_dwepi_M1.seq", 0, (0, 0, 0)),          # export, b (s/mm²), unit direction
           ("level1/my_dwepi_M2.seq", 500, (1, 0, 0))]
PER_VOLUME = ("BValue", "DiffusionDirection", "TotalDuration", "Name")


def read(path):
    seq = pp.Sequence()
    seq.read(str(path))
    return seq


def adc_blocks(seq):
    return [i for i in seq.block_events if seq.get_block(i).adc is not None]


def kspace(seq):
    """k-space (1/m) and times (s) of every ADC sample, one row per ADC."""
    k_adc, _, _, _, t_adc = seq.calculate_kspace()
    n = {seq.get_block(i).adc.num_samples for i in adc_blocks(seq)}
    assert len(n) == 1, "expected equal ADCs"
    n = n.pop()
    return k_adc.reshape(3, -1, n), np.asarray(t_adc).reshape(-1, n)


def grid_rows(seq):
    ny, fov_y = int(seq.definitions["Ny"]), float(seq.definitions["FOV"][1])
    ky = kspace(seq)[0][1]
    rows = np.rint(np.median(ky, axis=1) * fov_y).astype(int) + ny // 2
    assert np.max(np.abs(ky * fov_y - (rows[:, None] - ny // 2))) < 0.04, "readout off the Cartesian grid"
    assert len(set(rows)) == len(rows) and rows.min() >= 0 and rows.max() < ny, "each line once"
    return rows


def label_event(label, kind):
    return pp.make_label(label=label.label, type="SET" if kind == "labelset" else "INC", value=int(label.value))


def main():
    sources = [(read(HERE / name), b, direction) for name, b, direction in VOLUMES]
    first = sources[0][0]
    system = pp.Opts(max_grad=100, grad_unit="mT/m", max_slew=200, slew_unit="T/m/s",
                     grad_raster_time=first.grad_raster_time, rf_raster_time=first.rf_raster_time,
                     adc_raster_time=first.adc_raster_time, block_duration_raster=first.block_duration_raster)
    out = pp.Sequence(system)
    for volume, (src, _, _) in enumerate(sources):
        rows = iter(grid_rows(src))
        for i in src.block_events:
            block = src.get_block(i)
            assert block.soft_delay is None, "soft delays are not copied"
            events = [e for e in (block.rf, block.gx, block.gy, block.gz, block.adc) if e is not None]
            labels = list(block.label.values()) if isinstance(block.label, dict) else list(block.label or [])
            labels = [label_event(l, l.type) for l in labels if l.label not in ("REP", "LIN")]
            if block.adc is not None:
                labels += [pp.make_label(label="REP", type="SET", value=volume),
                           pp.make_label(label="LIN", type="SET", value=int(next(rows)))]
            out.add_block(*events, *labels, pp.make_delay(block.block_duration))

    for key, value in first.definitions.items():
        if key not in PER_VOLUME and not key.endswith("Raster") and not key.endswith("RasterTime"):
            out.set_definition(key, value)
    out.set_definition("Name", "team18_dwepi")
    out.set_definition("NVolumes", len(sources))
    out.set_definition("BValues", [b for _, b, _ in sources])
    out.set_definition("TotalDuration", out.duration()[0])
    ok, report = out.check_timing()
    if not ok:
        raise RuntimeError("timing errors:\n" + "".join(map(str, report)))

    WORK.mkdir(parents=True, exist_ok=True)
    out.write(str(WORK / "sequence.seq"))
    np.savetxt(WORK / "bvals", [[b for _, b, _ in sources]], fmt="%d")
    np.savetxt(WORK / "bvecs", np.array([d for _, _, d in sources], dtype=float).T, fmt="%g")

    # check what was written: each volume's k-space and ADC timing are its export's, shifted in time
    back = read(WORK / "sequence.seq")
    k, t = kspace(back)
    labels = back.evaluate_labels(evolution="adc")
    start, offset = 0, 0.0
    for volume, (src, b, _) in enumerate(sources):
        k_src, t_src = kspace(src)
        n = t_src.shape[0]
        np.testing.assert_allclose(k[:, start:start + n], k_src, atol=1e-3, err_msg=f"k-space of volume {volume}")
        np.testing.assert_allclose(t[start:start + n], t_src + offset, atol=1e-9, err_msg=f"ADC times of volume {volume}")
        assert np.all(labels["REP"][start:start + n] == volume), f"REP of volume {volume}"
        np.testing.assert_array_equal(labels["LIN"][start:start + n], grid_rows(src), err_msg=f"LIN of volume {volume}")
        print(f"volume {volume}: b = {b}, {n} lines, rows {grid_rows(src).min()}-{grid_rows(src).max()}, "
              f"first ADC at {t_src[0, 0] + offset:.4f} s")
        start, offset = start + n, offset + src.duration()[0]
    assert start == t.shape[0]
    print(f"wrote {WORK / 'sequence.seq'} ({len(sources)} volumes, {back.duration()[0]:g} s), bvals, bvecs")


if __name__ == "__main__":
    main()
