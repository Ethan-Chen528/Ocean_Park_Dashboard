# Ocean Park Intelligence — 香港海洋公園四園競爭情報與營運看板

<p align="center">
  <a href="./README.md">简体中文</a> · <strong>繁體中文</strong> · <a href="./README.en.md">English</a>
</p>

基於 **100% 實測社媒數據（20,229 條小紅書筆記與評論）**、**認證端百度搜索指數（180 天趨勢 + 34 省地域 + TGI）**、**Antigravity 雙階段語義計算模型** 與 **香港天文台（HKO）／實時排隊開放介面** 構建的四園橫向對標與日常營運輔助系統。

對標範圍涵蓋：**香港海洋公園（Ocean Park）** × **香港迪士尼樂園（HKDL）** × **環球影城（北京 USB／大阪 USJ）** × **長隆度假區（珠海海洋王國／廣州／清遠）**。

---

## 看板功能與互動快照導覽

### 1. 管理總覽（四園橫向對標、月度口碑走勢與左側雙匯報入口）

![管理總覽與雙匯報入口](./docs/assets/01_overview_benchmark.png)

> 左側導航欄統一承載六大業務診斷模組，並在「匯報與口徑」分組下並列內嵌 **管理層匯報視圖（5 頁）** 與 **技術匯報視圖（12 頁）**，頂部支援一鍵切換單園／四園對標、簡體／繁體粵語及深淺色主題。

### 2. 核心業務模組與內置雙軌 16:9 匯報舞台

| 模組一：正交雙軸客群畫像 × 百度 34 省地域與 TGI | 模組二：行前顧慮雙分母漏斗 × 百度三曲線熱搜 |
| :---: | :---: |
| ![模組一：客群畫像與客源地 TGI](./docs/assets/m1_persona_origin_tgi.png) | ![模組二：行前顧慮與百度熱搜](./docs/assets/02_previsit_search_heat.png) |
| 採用 MECE 互斥主客群歸類（合計 100%）疊加跨境旅居與三段星期熱力矩陣，並聯動百度搜索 34 省市客源排名與年齡／性別偏好度（TGI）。 | 嚴格區分帖文提及率、評論整體提問率與細分問題佔比，聯動百度品牌詞、行動端及「門票+攻略」意圖詞 180 天 `0–100` 區間走勢與節假色帶。 |

| 模組三：五維及格線速覽熱力表 × 實測口碑雷達 | 模組四：港陸雙軌節慶日曆 × 7 日擠迫度與實時排隊 |
| :---: | :---: |
| ![模組三：五維及格線速覽表](./docs/assets/03_experience_gap_matrix.png) | ![模組四：雙軌日曆與擠迫度推算](./docs/assets/04_calendar_crowd_forecast.png) |
| 解耦種草預期（帖）與入園實測（評），直觀標示四園五大維度「領先」項與低於 `60 分`「預警」紅線及心理落差。 | 疊加香港公眾假期、內地調休與 20 省市秋假圖層，結合 HKO 天氣修正推算未來 7 日首次過閘擠迫度，並實時監控纜車與熱門項目輪候分鐘數。 |

| 內置管理層匯報視圖（5 頁 · 1920×1080 舞台） | 內置技術匯報視圖（12 頁 · Swiss Blueprint 舞台） |
| :---: | :---: |
| ![管理層匯報視圖](./docs/assets/05_exec_briefing_stage.png) | ![技術匯報視圖](./docs/assets/06_tech_briefing_stage.png) |
| 濃縮經營診斷金字塔報告（執行摘要 → 客群跨境 → 行前套票 → 五維落差 → 90 天路線圖），支援 `N` 鍵演講備註與 PDF 列印。 | 內聚五層架構、M1–M4 數學模型、Antigravity 雙階段 Prompt 與資料字典，支援方向鍵翻頁、`G` 12 頁總覽網格、`N` 口播提示與簡繁粵切換。 |

---

## 核心特性與工程亮點

- **零依賴單檔案即開即用（Zero-Build Single HTML）**：主看板 [`ocean_park_dashboard.html`](./ocean_park_dashboard.html)（6,580 行）內聚全部樣式、原生 SVG 圖表、核驗快照與雙套匯報簡報，無需啟動後端或安裝依賴，瀏覽器雙擊即可離線執行。
- **宣傳預期 vs 入園實測雙軌解耦**：將小紅書遊記（行前種草預期，1,902 有效帖）與評論區（入園實測口碑，15,988 有效評）在五大核心體驗維度上逐項對標，精準量化心理落差（Gap）。
- **Antigravity 雙階段語義引擎 + ECB 對數阻尼加權**：
  - 逐條識別粵語口語（如「唔掂」「中伏」「抵玩」「排到傻」）、反諷調侃與「先誇後貶（但是／但係）」轉折結構，自動剝離 **2,339 條（11.6%）** 代購、拼車與換票雜訊；
  - 參考歐洲央行（ECB Working Paper No. 3276）反應度對數阻尼加權法平衡社媒長尾極值，映射 `60 分` 合格紅線，並透過二級同義歸併提取各維 **Top 2–3 具體設施／觸點歸因標籤**。
- **未來 7 日擠迫度推算與雙源實時排隊容災**：
  - 採用「先估每日首次過閘人次，再按歷史 P10／P50／P80／P95 百分位標尺換分」的兩步乘性模型，支援切換香港天文台實時預報、聖誕／夏季模擬情景及迪士尼分流／聯遊敏感度（`×0.92 / ×1.00 / ×1.08`），一鍵匯出 35 欄全因子拆解 CSV；
  - 串聯 `ParkQueueTimes` 與 `ThemeParks.wiki` 實時監控四園設施輪候分鐘數，具備上游停更與離線快照自動降級保護。

---

## 快速體驗與文件導航

| 入口檔案 | 類型 | 說明 |
| :--- | :--- | :--- |
| [**`ocean_park_dashboard.html`**](./ocean_park_dashboard.html) | 主互動看板 | 現代瀏覽器（Chrome／Edge／Safari）直接雙擊開啟；整合六大業務模組、5 頁管理層匯報視圖、12 頁技術匯報視圖與口徑審計抽屜 |
| [**`docs/TECHNICAL_DOCUMENTATION.md`**](./docs/TECHNICAL_DOCUMENTATION.md) | 系統技術白皮書 | 詳述數據採集與渠道治理、M1–M4 數學公式、Antigravity 生產級雙階段 Prompt、資料字典（Schema）、`unslop` 九輪視覺重構與學術文獻索引 |
| [**`docs/technical_briefing_slides.html`**](./docs/technical_briefing_slides.html) | 獨立技術簡報 | 與主看板「技術匯報視圖」同源的 12 頁 16:9 獨立 HTML 簡報（支援方向鍵翻頁、`G` 頁面總覽、`N` 口播提示、`E` 內聯改字與向量 PDF 列印） |
| [**`docs/winter_festival_benchmark_2026.md`**](./docs/winter_festival_benchmark_2026.md) | 專項研究底稿 | 香港旅發局三大冬日小鎮、核心商圈裝置及四園 2026 已公佈冬季檔期核驗對照 |

---

## 系統五層數據與前端架構

```mermaid
flowchart LR
    A["多源實測採集<br/>MediaCrawler 小紅書<br/>認證百度指數 · HKO/排隊API"] --> B["標準化清洗與 M1/M2<br/>異構表對齊 · MECE 客群<br/>行前提問漏斗與百度熱搜"]
    B --> C["M3 語義與對數加權<br/>Antigravity 逐條打分降噪<br/>ECB WP 3276 阻尼 · 設施歸因"]
    C --> D["M4 營運預測與日曆<br/>首次過閘人次乘性模型<br/>HKO 五檔降雨與高低溫修正"]
    D --> E["零依賴單檔案交付<br/>Python 唯一錨點斷言注入<br/>6,580 行 HTML + 雙軌簡報"]
```

---

## 四園實測核心基準速覽（n = 17,890 有效樣本）

百分制評分映射公式：

$$
\mathrm{Score}_{100} = 60.0 + 40.0 \times W_{\mathrm{avg}}, \qquad W_{\mathrm{avg}} \in [-1.00,\, +1.00]
$$

> 其中 `W_avg` 為歐洲央行反應度對數阻尼加權均分，`60.0 分` 對應中立及格紅線（`W_avg = 0.00`）。

| 園區 | 有效帖 / 有效評 | 帖文種草預期分 | 評論入園實測分 | 低於 60 分紅線項 | 行前提問率 | 核心診斷結論 |
| :--- | ---: | ---: | ---: | :--- | ---: | :--- |
| **香港海洋公園** | 455 / 2,943 | 82.3 | **69.0 (#1)** | **0 項（唯一全達標）** | 32.8% | 大熊貓與山海纜車領跑（`72.5`）；需重點治理路線落差（`-20.6`）與餐飲定價（`62.4` 墊底） |
| **香港迪士尼樂園** | 520 / 2,640 | 76.8 | **66.0 (#2)** | 2 項（排隊 `58.9` / 天氣 `58.2`） | **39.2%** | 餐飲（`66.5`）與路線（`67.3`）四園領先；高峰期排隊與暑熱雷雨失守及格線 |
| **長隆度假區** | 431 / 4,313 | 80.2 | **65.0 (#3)** | 2 項（排隊 `58.8` / 天氣 `58.0`） | 25.1% | 親子酒景聯動強；假期客流脈衝與餐飲預期落差（`-21.5`）明顯 |
| **環球影城 (USB/USJ)** | 496 / 6,092 | 69.9 | **63.2 (#4)** | 2 項（排隊 `59.0` / 天氣 `58.0`） | 18.2% | 獨家 IP 號召力強，惟超長排隊與極端天氣顯著拉低實測體驗 |

---

## 倉庫目錄結構

```text
Ocean_Park_Dashboard/
├── ocean_park_dashboard.html                    # 單檔案自包含主看板（6,580 行核心交付件）
├── README.md                                    # 專案說明文件（简体中文）
├── README.zh-HK.md                              # 專案說明文件（繁體中文）
├── README.en.md                                 # Project Documentation (English)
├── docs/
│   ├── assets/                                  # 主看板核心功能與雙匯報視圖高清快照
│   ├── TECHNICAL_DOCUMENTATION.md               # 系統技術規格與工程維護白皮書
│   ├── technical_briefing_slides.html           # 12 頁 16:9 獨立互動式技術架構簡報
│   └── winter_festival_benchmark_2026.md        # 2026 香港商圈與競品樂園冬季檔期考證
├── m3_sentiment_pipeline/                       # 模組三併發語義評估與對數加權流水線
│   ├── prepare_dataset.py                       # 四園異構清洗表對齊與標準化 JSONL 生成
│   ├── llm_score_workflow.py                    # Antigravity 批量打標、斷點快取與折半重試
│   ├── aggregate_and_weight.py                  # ECB 對數阻尼加權、百分制映射與匯總匯出
│   ├── update_dashboard_html.py                 # 唯一塊斷言注入主看板 HTML 常數與審計口徑
│   ├── m3_llm_scored_all_20229.csv              # 20,229 條全量帶標與加權明細表
│   └── m3_aggregated_summary.json               # 四園五維聚合指標與月度趨勢交換件
├── search_index/                                # 百度搜索指數實測資料包與同步腳本
│   ├── config/keyword_registry.csv              # 四園核心詞與 8 個門票/攻略意圖詞核驗清單
│   ├── templates/                               # 180天日級指數、34省地域、TGI 及 20省秋假明細
│   └── scripts/build_search_index.py            # 一鍵重算並重新整理主看板 SEARCH_INDEX_SNAPSHOT
├── ocean_park/                                  # 香港海洋公園清洗資料集與 Excel 分析底稿
├── disneyland_hk/                               # 香港迪士尼清洗資料集、詞庫與匯總腳本
├── universal_studios/                           # 環球影城清洗分析管線、雙語看板與標準 Prompt
└── chimelong/                                   # 長隆去重原表、清洗資料集與雙語看板腳本
```

---

## 數據增量更新與重現指南

日常瀏覽看板無需執行任何程式碼。當後續季度接入新一輪社媒採集數據或更新搜索指數時，在倉庫根目錄按需執行以下腳本（Python 3.9+）：

### 1. 重算模組三情緒加權指標並同步主看板

```bash
# 統一四園清洗 CSV 生成標準輸入集
python3 m3_sentiment_pipeline/prepare_dataset.py

# （若有新增未評樣本，先在工作流環境執行 m3_sentiment_pipeline/llm_score_workflow.py）

# 執行 ECB 對數阻尼加權聚合並透過唯一性斷言回寫主看板 HTML
python3 m3_sentiment_pipeline/aggregate_and_weight.py
python3 m3_sentiment_pipeline/update_dashboard_html.py
```

### 2. 更新百度搜索指數與日曆視窗快照

```bash
# 在 search_index/templates/*.csv 增補最新實測行後執行：
python3 search_index/scripts/build_search_index.py
```

---

## 數據口徑與合規聲明

- **實測透明原則**：Facebook／Instagram 因清洗後有效長文本遊客評價不足以支撐五維月度細分而暫不納入；Google Trends 香港區因 `HTTP 429` 限流在範本中誠實留空（預留 `gtrends_hk` 熱插拔欄），絕不使用估算或隨機數據填充。
- **私隱與研究聲明**：所有入庫社媒文本均已移除用戶暱稱與作者雜湊；未來 7 日擠迫度倍率與百分位錨點為公開資料初始基準配置，正式投產須結合園區歷史首次過閘數據進行 PPML 迴歸校準。
- **授權協議**：本倉庫原始碼、腳本、單檔案看板與技術文件遵循 [MIT License](./LICENSE) 開源協議；內附去識別化聚合資料集僅供學術研究與內部營運對標，衍生使用須遵守各原始數據平台服務條款。
