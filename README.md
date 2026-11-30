
**Full name:** Kishan Jangid

**Email:** [jangidkishan030@gmail.com](mailto:jangidkishan030@gmail.com)

**Project video:** [Watch the project demonstration](https://drive.google.com/drive/folders/1XAwxEhqPNUa5qFufx2BgqlfAheXWBeTd?usp=drive_link)

**Run the checker:**
```bash
python check.py <path-to-data-pack>
```


# Ridgeline data-pack checker

Reads a Ridgeline-format weather data pack (`stations.csv`, `data/Sxx.csv`, `gps/Sxx.nmea`)
and writes **`flags.csv`** into the folder you run it from: one row per problem, each with
an action (`exclude`, `correct`, `keep`) and one sentence of evidence.

| File | What it is |
|---|---|
| `check.py` | the checker (entry point) |
| `qc/` | the checks, one module per stage |
| `flags.csv` | output for the supplied pack (22 rows) |
| `report.html` | one-page network health report for the coordinator (A4, print from the browser) |
| `DECISIONS.md` | the five written answers (written by me, not AI) |
| `tests/` | regression test and a fault-injection test for unseen packs |
| `run.ps1`, `run.sh` | one-step setup + run (installs Python if it is missing) |
| `ai_logs/` | complete AI chat exports |

The data pack itself is **not** in this repository (see `.gitignore`).

---

## 1. Install and run

### Dependencies

| Need | Version | Notes |
|---|---|---|
| Python | 3.8 or newer (tested on 3.12.10) | the only requirement |
| Third-party packages | **none** | standard library only: `argparse`, `bisect`, `collections`, `csv`, `dataclasses`, `datetime`, `math`, `os`, `shutil`, `statistics`, `sys`, `tempfile` |

`requirements.txt` exists but lists no packages, so `pip install -r requirements.txt` does nothing.

### Easiest: the run scripts (download what is missing, then run)

Windows (PowerShell), from the folder where you want `flags.csv`:

```powershell
.\run.ps1 C:\path\to\ridgeline_data_pack
```

macOS / Linux:

```bash
chmod +x run.sh
./run.sh /path/to/ridgeline_data_pack
```

The scripts find Python 3.8+. If it is missing, they install it (`winget` on Windows;
`brew`, `apt` or `dnf` on Mac/Linux). They then install anything in `requirements.txt`
(nothing today) and run the checker. If PowerShell refuses to run scripts, use
`powershell -ExecutionPolicy Bypass -File .\run.ps1 C:\path\to\pack` for that one run.

### Directly

```bash
python check.py path/to/ridgeline_data_pack            # writes ./flags.csv
python check.py path/to/ridgeline_data_pack -o out.csv # another file name
```

A run takes about 5 seconds for 8 stations × 6 weeks.

### Tests

```bash
python tests/test_checker.py path/to/ridgeline_data_pack
```

1. **Original pack:** the 12 problems a careful person finds are all flagged, and no other exclude/correct flags appear.
2. **Unseen pack:** `tests/inject_faults.py` copies the pack and plants 13 *new* faults in data that was clean:
   - a 2-hour clock reset
   - a 5 hPa pressure step
   - an anemometer reporting mph
   - a frozen thermometer
   - a saturated humidity sensor
   - a re-sent day
   - a 20-hour gap
   - a swapped-digit longitude
   - a blocked rain gauge and its dump
   - a sun-heated shield
   - a covered sunlight sensor
   - a sensor error code

   The test checks that all 13 are found and that the original problems are still found. Current result: **37/37, 0 unexpected**.

---

## 2. What each check does

The order matters. **Time is fixed first**, because every later check compares stations at
the same moment. Single-station faults are found next and hidden from the reference. The
neighbour comparison runs last, twice: the second pass removes the first pass's faults from
the reference, so two faulty neighbours cannot make a good station look bad.

| Stage | Check | How | Action |
|---|---|---|---|
| Time | Re-sent rows | rows with the same timestamp *and* identical values as earlier rows | correct (drop copy) |
| Time | Logger clock vs GPS | `$GPRMC` time vs the logger stamp, using valid checksum and fix status only; split at backward jumps; a constant-offset segment ≥ 2 min becomes a correction | correct |
| Time | Sun as a second clock | GHI-weighted daily centroid vs solar noon, compared with the other stations; confirms GPS corrections, replaces them when GPS is missing, flags 3+ days in a row out of step | correct / exclude |
| Time | Gaps | missing ≥ 1 h against the network's time span; says whether the GPS log is silent too | exclude |
| Metadata | Position | median GPS position vs `stations.csv`; > 300 m is flagged, swapped digits are spotted | correct |
| Metadata | Elevation, pressure level, GPS link | GGA altitude vs elevation; pressure vs standard atmosphere; checksum failure rate > 2 % | correct / keep |
| Single | Impossible values and error codes | physical ranges; codes such as 85 °C (DS18B20 power-on), −40, −127, −9999 | exclude |
| Single | Spikes | one reading that jumps and comes straight back (temperature 8 °C, RH 30 %, pressure 4 hPa) | exclude |
| Single | Flat lines | identical readings for ≥ 3 h (sunlight: 0 in daylight ≥ 2 h) while the neighbours keep changing | exclude |
| Neighbours | Pressure step | reduce all stations to this height; change point in the hourly difference; must be ≥ 1.5 hPa and happen within two readings (fronts are gradual) | correct (offset) |
| Neighbours | Wind scale | change point in log(station / neighbours' median); ≥ 30 % for 2+ days; factor checked against unit mix-ups (3.6, 1.609, 1.852) | correct (factor) |
| Neighbours | Temperature, daytime only | daily daytime vs night-time difference to the lapse-rate-adjusted neighbours, sunny days only; daytime moves ≥ 1 °C while nights move < 30 % of that → sun heating the sensor | exclude |
| Neighbours | Temperature offset | as for pressure, a sharp whole-day step ≥ 1.5 °C | correct |
| Neighbours | Humidity | ≥ 98 % for 3+ h while neighbours' median ≤ 85 %; slow calibration shifts ≥ 10 points | exclude |
| Neighbours | Rain | 0 mm on days most neighbours are clearly wet (blocked gauge); 10-min totals ≥ 5 mm nobody else saw (dump); local showers backed by own humidity (keep); precipitation below −2 °C (snow, keep) | exclude / keep |
| Neighbours | Sunlight | above the clear-sky limit; dark in daylight; change in daily ratio | exclude |
| Keep | High station | a station ≥ 500 m above the rest that is colder, windier or sunnier by about what height explains | keep |

All thresholds are in `qc/config.py`, each with its reason.

## 3. Assumptions I made where the brief is open

- **`start_utc`/`end_utc` are true UTC after clock correction.** For S06, the note also gives the raw logger stamps that need shifting.
- **Missing data uses `exclude`.** Nothing exists to keep or correct.
- **Which side of a step is "right":** the period that agrees best with the network. For S02 that is *before* the board swap. The teacher's "a bit off" before the swap is not supported by the data.
- **Daytime problems are flagged for the whole period**, with the note saying nights are fine. `flags.csv` has no column for "daytime only".
- **"keep" rows** are used sparingly, for things a reader might wrongly "fix": S01 being cold, windy and sunny, snow in S01's gauge, S02's noisy GPS link.
- **The maintenance log is not parsed by the code** (free text, different every time). I used it to check the flags, and the report says where it was wrong.
- **Days for daily checks run from local solar midnight**, not UTC midnight. In Colorado the afternoon sun runs past 00:00 UTC.

## 4. What I did not get to

- The checker *describes* corrections but does not write a corrected data set.
- S04's 33 mm dump is excluded. Spreading it back over 29 March to 1 April using the neighbours' pattern would rescue the total.
- Only sharp steps are corrected. A slow drift (a sensor ageing) would only be caught as a daytime or humidity shift.
- The reference is the median of *all* other stations. With 500 stations it should be the nearest similar ones.
- Validation is one real pack plus synthetic faults. Thresholds would need re-checking on another season (snow, summer storms).

## 5. Troubleshooting: Python crashes on some Intel PCs

While building this, Python crashed at random on the development PC (Intel Core i9-13900K):
"access violation", "unknown opcode", impossible `TypeError`s. A plain Python stress test
with none of this code crashed the same way. Pinning Python to the CPU's efficiency cores
stopped it (10/10 clean runs). This matches the known instability of Intel 13th/14th-gen
desktop CPUs. The fix is a BIOS update with Intel's microcode 0x12F or later, or a warranty
replacement. `run.ps1` uses the efficiency cores automatically on these CPUs and retries
after a crash. The checker itself is deterministic: same pack, same `flags.csv`.

## 6. Layout

```
check.py              entry point: load -> time -> metadata -> single -> neighbours -> flags.csv
qc/config.py          thresholds with reasons
qc/io.py              reading stations.csv, data/*.csv, gps/*.nmea (tolerant of odd rows)
qc/timecheck.py       re-sent rows, GPS clock model, sun timing, gaps
qc/metadata.py        position, elevation, pressure level, GPS link health
qc/single.py          ranges, error codes, spikes, flat lines
qc/neighbours.py      pressure, wind, temperature, humidity, rain, sunlight, "keep" rules
qc/solar.py           sun position (NOAA approximation)
qc/flags.py           Flag record, merging, writing flags.csv
tests/                test_checker.py, inject_faults.py
```
