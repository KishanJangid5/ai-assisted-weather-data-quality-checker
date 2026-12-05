Kishan Jangid
[jangidkishan030@gmail.com](mailto\:jangidkishan030@gmail.com)
[https://drive.google.com/file/d/1jP31RC6HE8HmhhnPulyWsWYWzQnfSfb/view](https://drive.google.com/file/d/1jP31RC6HE8HmhhnPulyWsWYWzQnfSfb/view)
Run: `python check.py <path-to-data-pack>`

# 🌦️ AI-Assisted Weather Station Data Quality Checker

**An evidence-driven Python system for detecting, investigating, and classifying weather station data-quality issues.**



\


> **Project focus:** Data quality · Python engineering · Weather data analysis · Evidence-based decisions · AI-assisted research

---

## 📌 Project overview

Weather station networks can produce unreliable readings because of sensor failures, incorrect timestamps, metadata errors, environmental interference, and communication problems.

This project analyses a Ridgeline-format weather data pack and identifies suspicious observations across multiple stations.

Instead of simply marking readings as wrong, the checker assigns each issue an action:

| Action       | Meaning                                      |
| ------------ | -------------------------------------------- |
| 🔴 `exclude` | Data should not be trusted for analysis      |
| 🟡 `correct` | A correction is supported by evidence        |
| 🟢 `keep`    | Unusual data is valid and should be retained |

Every flag includes a sentence explaining the evidence behind the decision.

## 📊 Results at a glance

| Metric                                 |  Result |
| -------------------------------------- | ------: |
| Weather stations analysed              |       8 |
| Records processed                      |  48,170 |
| Flags generated                        |      22 |
| Exclude decisions                      |      10 |
| Correct decisions                      |       5 |
| Keep decisions                         |       7 |
| Expected test flags detected           | 37 / 37 |
| Unexpected flags on original test pack |       0 |

*Results are from the supplied Ridgeline data pack and the project's current test suite.*

## ⚙️ How it works

The checker follows an ordered quality-control pipeline. Time corrections happen first because later checks depend on comparing stations at the same moment.

```mermaid
flowchart TD
    A["Weather Data Pack"] --> B["Data Loading"]
    B --> C["Time & GPS Checks"]
    C --> D["Metadata Validation"]
    D --> E["Single-Station Checks"]
    E --> F["Neighbour Comparison"]
    F --> G["Evidence Evaluation"]
    G --> H["Action Classification"]
    H --> I["flags.csv"]
    H --> J["report.html"]

    style A fill:#dbeafe,stroke:#2563eb,color:#111827
    style I fill:#dcfce7,stroke:#16a34a,color:#111827
    style J fill:#dcfce7,stroke:#16a34a,color:#111827
```

## 🔍 What does the checker detect?

| Category                 | Examples of checks                                                     |
| ------------------------ | ---------------------------------------------------------------------- |
| Time quality             | Duplicate records, GPS clock offsets, solar timing, missing periods    |
| Metadata                 | Incorrect station position, elevation mismatch, GPS quality            |
| Single-station anomalies | Impossible values, error codes, spikes, frozen sensors                 |
| Neighbour comparison     | Pressure steps, temperature shifts, wind unit errors                   |
| Environmental issues     | Blocked rain gauges, sunlight sensor problems, heated shields          |
| Data preservation        | Valid high-altitude conditions, snow, and genuine local weather events |

\<details> \<summary>\<strong>Explore the technical detection methods\</strong>\</summary>

**1. Time and GPS**

- Compare logger timestamps against valid GPS `$GPRMC` records.
- Detect constant clock offsets and backward clock jumps.
- Use solar timing as an additional source of evidence.
- Identify duplicate records and significant data gaps.

**2. Metadata**

- Compare GPS positions against station metadata.
- Check elevation and atmospheric pressure consistency.
- Evaluate GPS checksum failure rates.

**3. Single-station checks**

- Identify physically impossible values and known sensor error codes.
- Detect sudden spikes that immediately return to normal.
- Find flat-line readings while neighbouring stations continue changing.

**4. Neighbour comparisons**

- Detect sudden pressure and temperature offsets.
- Identify possible wind-speed unit conversion errors.
- Investigate humidity saturation and suspicious rainfall.
- Compare sunlight readings against expected solar conditions.

**5. Protecting valid observations**

The checker also avoids automatically rejecting unusual but legitimate readings, such as high-altitude temperature differences and snow-related precipitation.

Thresholds and their reasoning are maintained in `qc/config.py`.

\</details>

## 🧠 AI-assisted research and development

AI was used as a supporting tool throughout the research and development process.

The objective was not to blindly accept generated code or conclusions, but to use AI to explore technical approaches, investigate possible causes, and accelerate development.

| Area                  | How AI was used                                                       |
| --------------------- | --------------------------------------------------------------------- |
| Research              | Explored data-quality concepts and possible causes of anomalies       |
| Technical development | Assisted with implementation, code exploration, and debugging         |
| Problem-solving       | Helped investigate alternative approaches and edge cases              |
| Evaluation            | Suggestions were checked against actual observations and test results |
| Final decisions       | I evaluated the evidence and determined the final QC actions          |

**Tools used:** ChatGPT and Claude Code.

**My engineering approach:**

AI-assisted research → Independent evidence evaluation → Human-led decisions → Testing and validation.

The final classifications and written engineering decisions were based on the data and supporting evidence, not simply on AI suggestions.

See `ai_logs/` for the included development records and `DECISIONS.md` for my written reasoning.

## 🧪 Testing and validation

The project includes regression testing against the supplied data pack and fault-injection testing using additional synthetic faults.

**Current test result: 37/37 expected flags detected, with zero unexpected flags on the original test pack.**

The fault-injection test introduces 13 additional faults, including:

- Logger clock reset
- Sudden pressure step
- Incorrect wind-speed units
- Frozen temperature sensor
- Saturated humidity readings
- Duplicate data
- Extended data gaps
- Incorrect GPS longitude
- Blocked rain gauge and rainfall dump
- Sun-heated sensor shield
- Covered sunlight sensor
- Sensor error code

Run the tests:

```bash
python tests/test_checker.py path/to/ridgeline_data_pack
```

## 🚀 Getting started

### Requirements

- Python 3.8 or newer
- No third-party Python packages required
- Windows, macOS, or Linux

### Option 1: Run directly

```bash
python check.py path/to/ridgeline_data_pack
```

To specify another output file:

```bash
python check.py path/to/ridgeline_data_pack -o out.csv
```

### Option 2: Use the setup scripts

**Windows PowerShell**

```powershell
.\run.ps1 C:\path\to\ridgeline_data_pack
```

**macOS / Linux**

```bash
chmod +x run.sh
./run.sh /path/to/ridgeline_data_pack
```

The scripts check for Python 3.8+ and install it if necessary using the supported system package manager. They then run the checker.

## 📁 Project structure

```text
├── check.py
├── qc/
│   ├── config.py
│   ├── io.py
│   ├── timecheck.py
│   ├── metadata.py
│   ├── single.py
│   ├── neighbours.py
│   ├── solar.py
│   └── flags.py
├── tests/
│   ├── test_checker.py
│   └── inject_faults.py
├── ai_logs/
├── DECISIONS.md
├── EVIDENCE.md
├── report.html
├── flags.csv
├── requirements.txt
├── run.ps1
├── run.sh
└── README.md
```

## 📂 Main deliverables

| File           | Purpose                                      |
| -------------- | -------------------------------------------- |
| `check.py`     | Main checker entry point                     |
| `qc/`          | Individual quality-control modules           |
| `flags.csv`    | Generated issue classifications and evidence |
| `report.html`  | Printable network health report              |
| `DECISIONS.md` | Five written engineering decisions           |
| `EVIDENCE.md`  | Supporting observations and evidence         |
| `tests/`       | Regression and fault-injection tests         |
| `ai_logs/`     | Included AI development records              |

**Note:** The original weather data pack is not included in this repository.

## ⚖️ Engineering limitations and future improvements

This project is a practical quality-control prototype, not a complete automated weather-data correction platform.

Current limitations include:

- Corrections are reported but a corrected dataset is not generated.
- Gradual sensor drift is harder to identify than sudden changes.
- Neighbour comparisons currently use the available station network rather than selecting the nearest similar stations.
- Validation has been performed on one real data pack and synthetic injected faults.
- Thresholds should be evaluated against additional seasons and weather conditions.

Potential future improvements include corrected-data exports, configurable station-neighbour selection, broader seasonal validation, and additional sensor-drift detection.

## 🎯 What I learned

This project strengthened my understanding of:

- Python programming and modular code design.
- Working with real-world weather and time-series data.
- Investigating anomalies using multiple sources of evidence.
- Designing tests for both known and previously unseen faults.
- Using AI tools effectively for research and development while independently evaluating their suggestions.
- Making engineering decisions that balance data quality with the risk of removing valid observations.

---

**Built by Kishan Jangid**

*AI-assisted research. Evidence-driven engineering. Human-led decisions.*
