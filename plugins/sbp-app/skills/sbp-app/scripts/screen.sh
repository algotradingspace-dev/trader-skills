#!/bin/bash
# Screen markets with the pipeline driver, unattended: for each market one generator run on the training window, then
# every unseen year, then the comparison table.   screen.sh <run folder> <MARKET> [MARKET ...]
# Env: ROUND (1), VARIANT (T0), MINUTES (10), PV2_YEARS (2022,2023,2024,2025,2026), SBP_DEVICE, and pv2.py's own.
# Round 1 deletes nothing (each market has its own collection). ROUND > 1 starts each run on an empty collection:
# pv2.py empty backs it up first and needs "Allow destructive actions" - the account owner's OK per chain, unticked afterwards.
# Resumable: a run whose magics file exists is skipped. A file named STOP in the run folder ends it.
set -u
D="$(cd "$(dirname "$0")" && pwd)"; RUN="$(cd "${1:?run folder}" && pwd)"; shift; cd "$RUN"; export PV2_RUN="$RUN"
R=${ROUND:-1}; V=${VARIANT:-T0}; MIN=${MINUTES:-10}; YRS=${PV2_YEARS:-2022,2023,2024,2025,2026}
pv() { python3 -I "$D/pv2.py" "$@"; }
nrec() { python3 -I -c "import json,sys; print(len(json.load(open(sys.argv[1]))))" "$1" 2>/dev/null || echo 0; }
for M in "$@"; do
  [ -f STOP ] && { echo "STOP file: chain stopped"; exit 1; }
  [ -f collections/$M-${V}r$R.magics.json ] && continue
  if [ "$R" -gt 1 ]; then pv empty $M || pv empty $M || { echo "could not empty $M before r$R: chain stopped"; exit 1; }; fi
  # CLEAR_FROM (earlier run folders joined by ':') = round 1 starts on an empty collection when every record in it came
  # from those runs (backup first); otherwise the market is skipped, never mixed with another experiment's records.
  if [ "$R" -eq 1 ] && [ -n "${CLEAR_FROM:-}" ]; then PV2_OWN_RUNS="$CLEAR_FROM" pv empty $M || PV2_OWN_RUNS="$CLEAR_FROM" pv empty $M || { echo "could not clear $M before r1: skipped"; continue; }; fi
  PV2_TAG=r$R pv gen $V $M $MIN || { if [ "$R" -gt 1 ] && [ -f collections/$M-${V}r$R-hung.collection.json ]; then   # a hung run's records are still in the browser: the retry starts empty
      pv empty $M || pv empty $M || { echo "GEN FAILED $M r$R: could not empty after a hang"; continue; }; fi
    [ "$R" -gt 1 ] && [ -f collections/$M-${V}r$R-before.collection.json ] && { echo "$M r$R: a retry would not start empty"; exit 1; }; PV2_TAG=r$R pv gen $V $M $MIN; } || { echo "GEN FAILED $M r$R"; continue; }
  N=$(nrec collections/$M-${V}r$R.magics.json)
  if [ "$N" -gt 0 ]; then
    PV2_YEARSDIR=years/$M/${V}r$R PV2_YEARS=$YRS pv years $M || PV2_YEARSDIR=years/$M/${V}r$R PV2_YEARS=$YRS pv years $M || echo "YEARS FAILED $M r$R"
  else echo "NO RECORDS $M r$R"; fi
  echo "RUN DONE $M r$R records $N $(date +%H:%M)"
done
echo "ROUND $R DONE $(date +%H:%M)"
python3 -I "$D/compare_pairs.py"
