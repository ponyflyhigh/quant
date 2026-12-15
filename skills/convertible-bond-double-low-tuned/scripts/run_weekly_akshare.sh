#!/bin/bash
# Run the weekly akshare signal and save markdown/HTML outputs.
set -e
cd "$(dirname "$0")/.."
mkdir -p data_summary/logs
D=$(date +%Y%m%d)
n="${1:-5}"
python3 code/weekly_signal.py --n "$n" 2>&1 | tee "data_summary/logs/signal_${D}.log"
