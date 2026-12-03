#!/usr/bin/env bash
# MRI TogetherThon 2026 · Team 18 · the whole pipeline, from the sequence to the analysis.
#
# Runs in the TogetherThon environment, from the repository's root (bash run_pipeline.sh), with no one stepping in.
# It reads the organisers' placenta phantoms from ~/material/data/phantoms, and the simulation stage downloads
# phantom-utils (GaussianKick.jl) from the organisers' Zenodo record the first time it runs. Each stage writes its
# contract's files (stages/*/README.md) into its own output folder, where the next stage reads them:
#   1 sequence        day1/sequence/output          sequence.seq, bvals, bvecs
#   2 simulation      day2/simulation/output        raw.mrd, with copies of the sequence's files
#   3 reconstruction  day2/reconstruction/output    dwi.nii.gz, bvals, bvecs
#   4 postprocessing  day3/postprocessing/output    dwi.nii.gz (motion-corrected), bvals, bvecs
#   5 analysis        day4/analysis/output          adc.nii.gz, metrics.json, adc.png
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"

stage() {
    local name=$1 t0=$SECONDS
    shift
    echo "=== ${name}"
    "$@"
    echo "=== ${name}: $((SECONDS - t0)) s"
}

stage "1 sequence" python3 day1/sequence/make_sequence.py day1/sequence/output
stage "2 simulation" julia day2/simulation/simulate_stage.jl day1/sequence/output day2/simulation/output
stage "3 reconstruction" python3 day2/reconstruction/recon_stage.py day2/simulation/output day2/reconstruction/output
stage "4 postprocessing" python3 day3/postprocessing/postprocess_stage.py day2/reconstruction/output day3/postprocessing/output
stage "5 analysis" python3 day4/analysis/analysis_stage.py day3/postprocessing/output day4/analysis/output
echo "pipeline done in ${SECONDS} s"
