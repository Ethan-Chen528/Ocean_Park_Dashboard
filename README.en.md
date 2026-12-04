# Ocean Park Intelligence — Four-Park Competitive Intelligence & Operations Dashboard

<p align="center">
  <a href="./README.md">简体中文</a> · <a href="./README.zh-HK.md">繁體中文</a> · <strong>English</strong>
</p>

An end-to-end competitive intelligence and operational forecasting platform built on **100% verified social media records (20,229 Xiaohongshu posts and comments)**, **authenticated Baidu Search Index snapshots (180-day daily series, 34 provincial origins & demographic TGI)**, **two-stage Antigravity semantic scoring**, and **live Hong Kong Observatory (HKO) / attraction queue APIs**.

Benchmarked across four flagship resorts: **Ocean Park Hong Kong (`op`)** × **Hong Kong Disneyland (`hkdl`)** × **Universal Studios Beijing / Japan (`us`)** × **Chimelong Resort (`cl`)**.

---

## Interactive Dashboard & Presentation Tour

### 1. Executive Overview (Four-Park Benchmark, Monthly Sentiment Trajectory & Dual Slide Entry)

![Executive Overview and Dual Briefing Sidebar](./docs/assets/01_overview_benchmark.png)

> The left navigation rail unifies six diagnostic modules alongside two built-in `1920×1080` presentation stages under **Briefings & Methodology** (**5-Page Executive Briefing** and **12-Page Technical Briefing**), with instant switching across single-park vs. four-park scopes, Simplified Chinese / Traditional Cantonese, and Light / Dark themes.

### 2. Core Analytical Modules & Dual Built-In 16:9 Presentation Stages

| Module 1: Orthogonal Personas × Baidu 34-Province Origin & TGI | Module 2: Pre-Visit Inquiry Funnel × Baidu 3-Curve Search Heat |
| :---: | :---: |
| ![Module 1 Personas and Origin TGI](./docs/assets/m1_persona_origin_tgi.png) | ![Module 2 Pre-Visit and Baidu Search Heat](./docs/assets/02_previsit_search_heat.png) |
| MECE mutually exclusive persona classification (summing to 100%) paired with cross-border penetration, weekday/weekend heatmaps, and Baidu 34-province origin & age/gender TGI profiles. | Strictly separates post mention rates from dual-denominator comment inquiry rates, paired with 180-day `0–100` normalized Brand, Mobile, and `Ticket + Guide` search curves across seasonal windows. |

| Module 3: 5-Dimension Pass-Line Heatmap × In-Park Radar | Module 4: HK–Mainland Dual Calendar × 7-Day Crowding & Live Queues |
| :---: | :---: |
| ![Module 3 Pass-Line Heatmap](./docs/assets/03_experience_gap_matrix.png) | ![Module 4 Calendar and Crowding Forecast](./docs/assets/04_calendar_crowd_forecast.png) |
| Decouples pre-visit expectation (posts) from in-park reality (comments), highlighting category leaders (`Green`) and sub-60 redline alerts (`Red`) across five core touchpoints. | Overlays Hong Kong public holidays, Mainland statutory breaks, and 20-province school autumn breaks with HKO weather attenuation to project 7-day first-entry crowding and monitor live cable-car/ride wait times. |

| Built-In Executive Briefing (5-Page · 1920×1080 Stage) | Built-In Technical Briefing (12-Page · Swiss Blueprint Stage) |
| :---: | :---: |
| ![Executive Briefing Stage](./docs/assets/05_exec_briefing_stage.png) | ![Technical Briefing Stage](./docs/assets/06_tech_briefing_stage.png) |
| Pyramid-structured executive summary (Overview → Cross-Border Personas → Bundled Packages → 5-Dimension Gaps → 90-Day Roadmap) with `N` speaker notes and PDF print. | Complete 5-layer architecture, M1–M4 formulas, production Antigravity prompts, and data schemas with arrow navigation, `G` 12-sheet overview grid, `N` speaker notes, and instant SC/HK localization. |

---

## Key Engineering Highlights

- **Zero-Build Single-File Architecture**: [`ocean_park_dashboard.html`](./ocean_park_dashboard.html) (`6,580` lines) encapsulates all CSS tokens, custom SVG visualizations, verified data snapshots, and both presentation decks into one standalone HTML file—openable offline in any modern browser with zero runtime dependencies.
- **Expectation vs. In-Park Reality Decoupling**: Evaluates Xiaohongshu travelogues (seeding expectation, `1,902` valid posts) separately from comment threads (in-park reality, `15,988` valid comments) across five orthogonal experience dimensions to quantify psychological expectation gaps (`ΔGap`).
- **Two-Stage Antigravity Semantic Engine + ECB Log-Damped Weighting**:
  - Per-record scoring captures Cantonese slang, sarcasm, and contrastive `"praise-then-criticize"` structures while filtering **2,339 off-topic records (11.6%)** such as ticket scalping and carpool spam;
  - Applies **Reactiveness Log-Damped Weighting** grounded in *European Central Bank (ECB) Working Paper No. 3276* to tame Pareto engagement tails, maps neutral sentiment to the `60.0` pass/fail redline, and clusters **Top 2–3 facility-level praise/pain tags** per dimension.
- **7-Day First-Entry Crowding Model & Dual-Source Live Queue Failover**:
  - Two-step multiplicative headcount model (`Calendar Baseline × Origin-Weighted School Breaks × Park/HKDL Scenarios × HKO Rain/Temperature`) mapped onto historical `P10 / P50 / P80 / P95` percentile anchors (`[20, 60, 80, 100]`), supporting one-click 35-column CSV factor export;
  - Cascades `ParkQueueTimes` and `ThemeParks.wiki` live APIs with stale-feed detection and verified snapshot fallback.

---

## Quick Start & Documentation Index

| Entry File | Type | Description |
| :--- | :--- | :--- |
| [**`ocean_park_dashboard.html`**](./ocean_park_dashboard.html) | Main Interactive App | Double-click to open directly in Chrome / Edge / Safari; includes 6 analytical views, 5-page Executive Briefing, 12-page Technical Briefing, and Methodology Audit Drawer |
| [**`docs/TECHNICAL_DOCUMENTATION.md`**](./docs/TECHNICAL_DOCUMENTATION.md) | System Whitepaper | End-to-end specification covering data governance, M1–M4 mathematical formulations, production Antigravity prompts, data schemas, `unslop` 9-pass UI refactor, and peer-reviewed references |
| [**`docs/technical_briefing_slides.html`**](./docs/technical_briefing_slides.html) | Standalone Tech Deck | Standalone 12-sheet `16:9` HTML technical deck synced with the dashboard's built-in Technical Briefing View (supports arrow navigation, `G` overview, `N` speaker notes, `E` inline edit, and vector PDF print) |
| [**`docs/winter_festival_benchmark_2026.md`**](./docs/winter_festival_benchmark_2026.md) | Seasonal Dossier | Verified 2026 winter campaign schedule comparing HKTB WinterFest districts, major commercial landmarks, and competing theme parks |

---

## Five-Layer Deterministic Architecture

```mermaid
flowchart LR
    A["Layer 1: Acquisition<br/>MediaCrawler Xiaohongshu<br/>Auth Baidu Index · HKO/Queue APIs"] --> B["Layer 2: ETL & M1/M2<br/>Schema Alignment · MECE Personas<br/>Inquiry Funnel & 0-100 Search Heat"]
    B --> C["Layer 3: M3 Semantic Engine<br/>Antigravity Scoring & Noise Filter<br/>ECB WP 3276 Weighting · Entity Tags"]
    C --> D["Layer 4: M4 Forecasting<br/>First-Entry Multiplicative Model<br/>HKO 5-Tier Rain & Temp Attenuation"]
    D --> E["Layer 5: Single-File Delivery<br/>Python Exact-Anchor Injection<br/>6,580-LOC HTML + Dual 16:9 Decks"]
```

---

## Four-Park Empirical Benchmark Summary (`n = 17,890` Valid Records)

100-point sentiment mapping equation:

$$
\mathrm{Score}_{100} = 60.0 + 40.0 \times W_{\mathrm{avg}}, \qquad W_{\mathrm{avg}} \in [-1.00,\, +1.00]
$$

> Where `W_avg` denotes the ECB log-damped interaction-weighted average score, and `60.0` marks the neutral pass/fail threshold (`W_avg = 0.00`).

| Park | Valid Posts / Comments | Expectation Score (Posts) | Reality Score (Comments) | Dimensions Below 60.0 | Pre-Visit Inquiry Rate | Key Diagnostic Takeaway |
| :--- | ---: | ---: | ---: | :--- | ---: | :--- |
| **Ocean Park Hong Kong** | 455 / 2,943 | 82.3 | **69.0 (#1)** | **0 (Only All-Pass Park)** | 32.8% | Leads in attractions (`72.5`, giant pandas & coastal cable car); prioritize wayfinding gap (`-20.6`) and F&B pricing (`62.4`, 4th) |
| **Hong Kong Disneyland** | 520 / 2,640 | 76.8 | **66.0 (#2)** | 2 (Queue `58.9` / Weather `58.2`) | **39.2%** | Ranks #1 in F&B (`66.5`) and routing (`67.3`); peak wait times and summer heat/storms fall below redline |
| **Chimelong Resort** | 431 / 4,313 | 80.2 | **65.0 (#3)** | 2 (Queue `58.8` / Weather `58.0`) | 25.1% | Strong family hotel-ticket bundling; vulnerable to school-break crowding spikes and F&B expectation drop (`-21.5`) |
| **Universal Studios (USB/USJ)** | 496 / 6,092 | 69.9 | **63.2 (#4)** | 2 (Queue `59.0` / Weather `58.0`) | 18.2% | High IP pull offset by multi-hour standby queues and extreme winter/rain exposure |

---

## Repository Structure

```text
Ocean_Park_Dashboard/
├── ocean_park_dashboard.html                    # Self-contained main dashboard (6,580 LOC deliverable)
├── README.md                                    # Documentation (Simplified Chinese)
├── README.zh-HK.md                              # Documentation (Traditional Chinese)
├── README.en.md                                 # Documentation (English)
├── docs/
│   ├── assets/                                  # High-DPI Retina screenshots of views & slide stages
│   ├── TECHNICAL_DOCUMENTATION.md               # End-to-end system specification & maintenance whitepaper
│   ├── technical_briefing_slides.html           # Standalone 12-sheet 16:9 technical briefing deck
│   └── winter_festival_benchmark_2026.md        # Verified 2026 HK urban & theme park winter schedule dossier
├── m3_sentiment_pipeline/                       # Module 3 LLM scoring & ECB log-damped weighting pipeline
│   ├── prepare_dataset.py                       # Cross-park CSV normalization & JSONL builder
│   ├── llm_score_workflow.py                    # Antigravity batch scorer with checkpoint & half-split retry
│   ├── aggregate_and_weight.py                  # ECB log-damped aggregation & 100-point scale exporter
│   ├── update_dashboard_html.py                 # Idempotent exact-anchor HTML synchronizer
│   ├── m3_llm_scored_all_20229.csv              # Full 20,229-row scored & weighted dataset
│   └── m3_aggregated_summary.json               # Aggregated 4-park × 5-dimension metrics & monthly series
├── search_index/                                # Verified Baidu Search Index package & builder
│   ├── config/keyword_registry.csv              # Core brand & 8 disambiguated ticket/guide intent keywords
│   ├── templates/                               # 180-day daily index, 34-region shares, TGI & 20-province breaks
│   └── scripts/build_search_index.py            # Rebuilds snapshot & syncs SEARCH_INDEX_SNAPSHOT in main HTML
├── ocean_park/                                  # Ocean Park Hong Kong cleaned CSVs & Excel workbooks
├── disneyland_hk/                               # Hong Kong Disneyland cleaned CSVs, lexicon & summary script
├── universal_studios/                           # Universal Studios ETL pipeline, bilingual boards & prompts
└── chimelong/                                   # Chimelong deduplicated workbooks, cleaned CSVs & scripts
```

---

## Incremental Data Refresh & Reproduction

Viewing the dashboard requires zero code execution. To incorporate new quarterly social media crawls or updated search index exports from the repository root (Python 3.9+):

### 1. Recompute Module 3 Weighted Sentiment & Sync Main Dashboard

```bash
# Normalize 4-park cleaned CSVs into unified JSONL input
python3 m3_sentiment_pipeline/prepare_dataset.py

# (If new unscored records exist, run m3_sentiment_pipeline/llm_score_workflow.py first)

# Recompute ECB log-damped weights and idempotently update ocean_park_dashboard.html
python3 m3_sentiment_pipeline/aggregate_and_weight.py
python3 m3_sentiment_pipeline/update_dashboard_html.py
```

### 2. Refresh Baidu Search Index & Seasonal Observation Windows

```bash
# After appending new rows to search_index/templates/*.csv:
python3 search_index/scripts/build_search_index.py
```

---

## Data Governance & Compliance Notes

- **Verified-Only Policy**: Facebook and Instagram were excluded after empirical sampling showed insufficient long-form visitor reviews to support statistically valid 5-dimension monthly breakdowns; Google Trends (`geo=HK`) encountered upstream `HTTP 429` rate limiting and is left transparently blank via the reserved `gtrends_hk` column—zero synthetic or interpolated values are used.
- **Privacy & Calibration**: All author nicknames and user hashes are stripped prior to ingestion. The 7-day crowding multipliers and percentile anchors represent initial public-data baselines; production deployment should calibrate natural-exponential elasticities against `≥ 2` years of first-entry gate turnstile counts via Poisson Pseudo-Maximum Likelihood (PPML).
- **License**: All source code, scripts, standalone HTML deliverables, and documentation are released under the [MIT License](./LICENSE); bundled de-identified datasets are provided strictly for academic research and internal operational benchmarking subject to upstream platform terms of service.
