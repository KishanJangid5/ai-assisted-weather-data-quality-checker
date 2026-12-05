# AI-Assisted Weather Data Quality Checker

**Kishan Jangid**  
[jangidkishan030@gmail.com](mailto:jangidkishan030@gmail.com)  
[Project Walkthrough Video](https://drive.google.com/file/d/1jP31RC6HE8HmhhnPulyWsWYWzQnfSfb/view)

**Run:** `python check.py <path-to-data-pack>`

---

<div align="center">

# 🌦️ AI-Assisted Weather Data Quality Checker

### A Python-Based Quality Control System for Weather Station Data

Identify suspicious weather observations, detect sensor and timestamp issues, and produce evidence-based quality flags through a modular data validation pipeline.

</div>

<div align="center">

![Project](https://img.shields.io/badge/PROJECT-Weather%20Data%20Quality%20Control-6A1B9A?style=for-the-badge)
![Python](https://img.shields.io/badge/PYTHON-3.8%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Tests](https://img.shields.io/badge/TESTS-37%2F37%20Expected%20Flags-success?style=for-the-badge)
![AI Assisted](https://img.shields.io/badge/AI-AI%20Assisted-blueviolet?style=for-the-badge)

</div>

<div align="center">

**Features** • **Technology Stack** • **Architecture** • **Installation** • **Results**

</div>

<div align="center">

Developed by **[Kishan Jangid](https://github.com/KishanJangid5)**

</div>

---

## 🛠️ Technology Stack

### 🤖 AI & AI-assisted development

- **ChatGPT** – Research, exploring data-quality concepts, brainstorming possible causes, and discussing approaches to problem-solving.
- **Claude Code** – AI-assisted Python code development, implementation, and debugging.

### 💻 Programming & scripting

- **Python 3.8+** – Main programming language used to develop the quality checker.
- **PowerShell** – Windows execution script.
- **Bash** – macOS/Linux execution script.
- **HTML** – Generated quality-control report.

### ⚙️ Development tools

- **Git** – Version control.
- **GitHub** – Source code hosting and project documentation.
- **Python CLI** – Running the checker and test suite.

### 🧠 Engineering concepts

- Time-series data analysis
- Rule-based anomaly detection
- Weather data validation
- Timestamp and GPS validation
- Fault injection and regression testing
- Evidence-based engineering decisions

---

## 📌 Project Overview

The Ridgeline Weather Data Quality Checker is a Python-based application designed to identify quality issues in weather station datasets.

Weather observations can contain errors caused by sensor malfunctions, incorrect timestamps, GPS metadata problems, communication failures, and environmental conditions.

This project applies multiple validation checks to identify suspicious observations and classify them with an action and supporting evidence.

### 🎯 Main objectives

- Detect invalid and suspicious weather observations.
- Identify timestamp, metadata, and sensor-related issues.
- Compare station readings with neighbouring observations where appropriate.
- Avoid incorrectly flagging valid unusual weather conditions.
- Generate clear, evidence-based quality-control reports.

## 📊 Project Results

| Metric | Result |
|---|---:|
| Weather stations analysed | 8 |
| Records processed | 48,170 |
| Quality flags generated | 22 |
| Exclude flags | 10 |
| Correct flags | 5 |
| Keep flags | 7 |
| Expected injected faults detected | 37/37 |
| Unexpected flags on original data | 0 |

## 🚦 Quality-Control Actions

| Action | Meaning |
|---|---|
| `exclude` | Observation should be excluded from reliable analysis. |
| `correct` | Observation appears to have a correctable issue; correction is recommended for review. |
| `keep` | Observation is retained because the available evidence supports its validity. |

The checker reports recommended corrections but does not automatically generate a corrected dataset.

## 🏗️ Architecture

```mermaid
flowchart TD
    A["Weather Data Pack"] --> B["Data Loading"]
    B --> C["Timestamp Validation"]
    C --> D["Metadata Validation"]
    D --> E["Single-Station Checks"]
    E --> F["Neighbour Comparisons"]
    F --> G["Solar and Environmental Checks"]
    G --> H["Quality Flag Generation"]
    H --> I["CSV Flags"]
    H --> J["HTML Report"]
```

## 🔍 Quality Checks

| Category | Checks performed |
|---|---|
| Time validation | Duplicate records, re-sent rows, clock offsets, gaps |
| Metadata validation | Station position, elevation, pressure level, GPS linkage |
| Single-station checks | Impossible values, sensor error codes, spikes, flat lines |
| Neighbour comparisons | Pressure, wind, temperature, humidity, rainfall and sunlight |
| Solar checks | Solar timing and sunlight-related consistency |

The checker also considers whether unusual readings may be legitimate, such as high-altitude conditions, snow, or local weather events.

## 🧪 Testing and Validation

The project includes a test suite and a fault-injection script to evaluate the checker against deliberately introduced data-quality problems.

The fault-injection tests include examples such as:

- Logger clock reset and timestamp offsets.
- Pressure measurement steps.
- Incorrect wind-speed scaling.
- Frozen temperature readings.
- Saturated humidity values.
- Re-sent records and large time gaps.
- Incorrect GPS coordinates.
- Blocked rain gauges and unusual rainfall dumps.
- Sun-heated temperature shields.
- Covered sunlight sensors.
- Sensor error codes.

**Validation result:** All 37 expected flags were detected, with zero unexpected flags on the original data pack.

## 🚀 Installation and Usage

### Requirements

- Python 3.8 or newer.
- No third-party Python packages are required.

### Run the checker

From the project directory:

```bash
python check.py <path-to-data-pack>
```

### Run the Windows launcher

```powershell
powershell -ExecutionPolicy Bypass -File .\run.ps1 ..\ridgeline_data_pack -Test
```

### Run the test suite

```bash
python tests/test_checker.py <path-to-data-pack>
```

## 📁 Project Structure

```text
ridgeline-qc/
│
├── check.py
├── qc/
│   ├── io.py
│   ├── timecheck.py
│   ├── metadata.py
│   ├── single.py
│   ├── neighbours.py
│   ├── solar.py
│   ├── flags.py
│   └── config.py
│
├── tests/
│   ├── test_checker.py
│   └── inject_faults.py
│
├── ai_logs/
├── README.md
├── EVIDENCE.md
├── DECISIONS.md
├── requirements.txt
├── report.html
├── flags.csv
├── run.ps1
└── run.sh
```

*The external weather data pack is not included in this repository.*

## 📄 Project Deliverables

- **`check.py`** – Main command-line entry point.
- **`qc/`** – Modular quality-control implementation.
- **`tests/`** – Test suite and fault-injection utilities.
- **`flags.csv`** – Generated quality-control flags.
- **`report.html`** – Printable HTML quality-control report.
- **`EVIDENCE.md`** – Supporting evidence for identified data issues.
- **`DECISIONS.md`** – Engineering decisions and reasoning.
- **`ai_logs/`** – AI-assisted development logs.

## 🤝 AI-Assisted Development and Human Decisions

AI tools supported research, exploration, implementation, and debugging during this project.

- ChatGPT was used to explore data-quality concepts, discuss possible causes, and brainstorm approaches.
- Claude Code was used to assist with Python implementation and debugging.

AI suggestions were treated as input for investigation, not as automatic conclusions. Final quality-control decisions and written engineering reasoning were based on the available dataset evidence, validation results, and independent evaluation.

## ⚠️ Limitations

- The checker produces quality flags and recommendations; it does not automatically create a corrected dataset.
- Results depend on the available observations, station metadata, and configured validation rules.
- Some unusual weather conditions require contextual review rather than automatic exclusion.

## 📚 What I Learned

- Building a modular Python application.
- Working with time-series weather data.
- Designing rule-based data-quality checks.
- Validating timestamps, metadata, and sensor readings.
- Creating fault-injection tests and validating expected outcomes.
- Evaluating AI-assisted suggestions through evidence-based reasoning.

---

<div align="center">

**Developed by [Kishan Jangid](https://github.com/KishanJangid5)**

[GitHub Profile](https://github.com/KishanJangid5) • [Project Walkthrough](https://drive.google.com/file/d/1jP31RC6HE8HmhhnPulyWsWYWzQnfSfb/view)

</div>
