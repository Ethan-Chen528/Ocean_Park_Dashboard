# Ocean Park Intelligence — 香港海洋公园四园竞争情报与运营看板

<p align="center">
  <strong>简体中文</strong> · <a href="./README.zh-HK.md">繁體中文</a> · <a href="./README.en.md">English</a>
</p>

基于 **100% 实测社媒数据（20,229 条小红书笔记与评论）**、**认证端百度搜索指数（180 天趋势 + 34 省地域 + TGI）**、**Antigravity 双阶段语义计算模型** 与 **香港天文台（HKO）/ 实时排队开放接口** 构建的四园横向对标与日常运营辅助系统。

对标范围覆盖：**香港海洋公园（Ocean Park）** × **香港迪士尼乐园（HKDL）** × **环球影城（北京 USB / 大阪 USJ）** × **长隆度假区（珠海海洋王国 / 广州 / 清远）**。

---

## 看板功能与交互快照导览

### 1. 管理总览（四园横向对标、月度口碑走势与左侧双汇报入口）

![管理总览与双汇报入口](./docs/assets/01_overview_benchmark.png)

> 左侧导航栏统一承载六大业务诊断模块，并在「汇报与口径」分组下并列内嵌 **管理层汇报视图（5 页）** 与 **技术汇报视图（12 页）**，顶部支持一键切换单园/四园对标、简体/繁体粤语及深浅色主题。

### 2. 核心业务模块与内置双轨 16:9 汇报舞台

| 模块一：正交双轴客群画像 × 百度 34 省地域与 TGI | 模块二：行前顾虑双分母漏斗 × 百度三曲线热搜 |
| :---: | :---: |
| ![模块一：客群画像与客源地 TGI](./docs/assets/m1_persona_origin_tgi.png) | ![模块二：行前顾虑与百度热搜](./docs/assets/02_previsit_search_heat.png) |
| 采用 MECE 互斥主客群归类（合计 100%）叠加跨境旅居与三段星期热力矩阵，并联动百度搜索 34 省市客源排名与年龄/性别偏好度（TGI）。 | 严格区分帖文提及率、评论整体提问率与细分问题占比，联动百度品牌词、移动端及「门票+攻略」意图词 180 天 `0–100` 区间走势与节假色带。 |

| 模块三：五维及格线速览热力表 × 实测口碑雷达 | 模块四：港陆双轨节庆日历 × 7 日挤迫度与实时排队 |
| :---: | :---: |
| ![模块三：五维及格线速览表](./docs/assets/03_experience_gap_matrix.png) | ![模块四：双轨日历与挤迫度推算](./docs/assets/04_calendar_crowd_forecast.png) |
| 解耦种草预期（帖）与入园实测（评），直观标示四园五大维度「领先」项与低于 `60 分`「预警」红线及心理落差。 | 叠加香港公假、内地调休与 20 省市秋假图层，结合 HKO 天气修正推算未来 7 日首次过闸挤迫度，并实时监控缆车与热门项目轮候分钟数。 |

| 内置管理层汇报视图（5 页 · 1920×1080 舞台） | 内置技术汇报视图（12 页 · Swiss Blueprint 舞台） |
| :---: | :---: |
| ![管理层汇报视图](./docs/assets/05_exec_briefing_stage.png) | ![技术汇报视图](./docs/assets/06_tech_briefing_stage.png) |
| 浓缩经营诊断金字塔报告（执行摘要 → 客群跨境 → 行前套票 → 五维落差 → 90 天路线图），支持 `N` 键演讲备注与 PDF 打印。 | 内聚五层架构、M1–M4 数学模型、Antigravity 双阶段 Prompt 与数据字典，支持方向键翻页、`G` 12 页总览网格、`N` 口播提示与简繁粤切换。 |

---

## 核心特性与工程亮点

- **零依赖单文件即开即用（Zero-Build Single HTML）**：主看板 [`ocean_park_dashboard.html`](./ocean_park_dashboard.html)（6,580 行）内聚全部样式、原生 SVG 图表、核验快照与双套汇报简报，无需启动后端或安装依赖，浏览器双击即可离线运行。
- **宣传预期 vs 入园实测双轨解耦**：将小红书游记（行前种草预期，1,902 有效帖）与评论区（入园实测口碑，15,988 有效评）在五大核心体验维度上逐项对标，精准量化心理落差（Gap）。
- **Antigravity 双阶段语义引擎 + ECB 对数阻尼加权**：
  - 逐条识别粤语口语、阴阳怪气反讽与“先夸后贬（但是/但係）”转折结构，自动剥离 **2,339 条（11.6%）** 代购、拼车与换票噪声；
  - 参考欧洲央行（ECB Working Paper No. 3276）反应度对数阻尼加权法平衡社媒长尾极值，映射 `60 分` 合格红线，并通过二级同义归并提取各维 **Top 2–3 具体设施/触点归因标签**。
- **未来 7 日挤迫度推算与双源实时排队容灾**：
  - 采用“先估每日首次过闸人次，再按历史 P10 / P50 / P80 / P95 百分位标尺换分”的两步乘性模型，支持切换香港天文台实时预报、圣诞/夏季模拟情景及迪士尼分流/联游敏感度（`×0.92 / ×1.00 / ×1.08`），一键导出 35 列全因子拆解 CSV；
  - 串联 `ParkQueueTimes` 与 `ThemeParks.wiki` 实时监控四园设施轮候分钟数，具备上游停更与离线快照自动降级保护。

---

## 快速体验与文档导航

| 入口文件 | 类型 | 说明 |
| :--- | :--- | :--- |
| [**`ocean_park_dashboard.html`**](./ocean_park_dashboard.html) | 主交互看板 | 现代浏览器（Chrome / Edge / Safari）直接双击打开；集成六大业务模块、5 页管理层汇报视图、12 页技术汇报视图与口径审计抽屉 |
| [**`docs/TECHNICAL_DOCUMENTATION.md`**](./docs/TECHNICAL_DOCUMENTATION.md) | 系统技术白皮书 | 详述数据采集与渠道治理、M1–M4 数学公式、Antigravity 生产级双阶段 Prompt、数据字典（Schema）、`unslop` 九轮视觉重构与学术文献索引 |
| [**`docs/technical_briefing_slides.html`**](./docs/technical_briefing_slides.html) | 独立技术简报 | 与主看板「技术汇报视图」同源的 12 页 16:9 独立 HTML 简报（支持方向键翻页、`G` 页面总览、`N` 口播提示、`E` 内联改字与矢量 PDF 打印） |
| [**`docs/winter_festival_benchmark_2026.md`**](./docs/winter_festival_benchmark_2026.md) | 专项研究底稿 | 香港旅发局三大冬日小镇、核心商圈装置及四园 2026 已公布冬季档期核验对照 |

---

## 系统五层数据与前端架构

```mermaid
flowchart LR
    A["多源实测采集<br/>MediaCrawler 小红书<br/>认证百度指数 · HKO/排队API"] --> B["标准化清洗与 M1/M2<br/>异构表对齐 · MECE 客群<br/>行前提问漏斗与百度热搜"]
    B --> C["M3 语义与对数加权<br/>Antigravity 逐条打分降噪<br/>ECB WP 3276 阻尼 · 设施归因"]
    C --> D["M4 运营预测与日历<br/>首次过闸人次乘性模型<br/>HKO 五档降雨与高低温修正"]
    D --> E["零依赖单文件交付<br/>Python 唯一锚点断言注入<br/>6,580 行 HTML + 双轨简报"]
```

---

## 四园实测核心基准速览（n = 17,890 有效样本）

百分制评分映射公式：

$$
\mathrm{Score}_{100} = 60.0 + 40.0 \times W_{\mathrm{avg}}, \qquad W_{\mathrm{avg}} \in [-1.00,\, +1.00]
$$

> 其中 `W_avg` 为欧洲央行反应度对数阻尼加权均分，`60.0 分` 对应中立及格红线（`W_avg = 0.00`）。

| 园区 | 有效帖 / 有效评 | 帖文种草预期分 | 评论入园实测分 | 低于 60 分红线项 | 行前提问率 | 核心诊断结论 |
| :--- | ---: | ---: | ---: | :--- | ---: | :--- |
| **香港海洋公园** | 455 / 2,943 | 82.3 | **69.0 (#1)** | **0 项（唯一全达标）** | 32.8% | 大熊猫与山海缆车领跑（`72.5`）；需重点治理路线落差（`-20.6`）与餐饮定价（`62.4` 垫底） |
| **香港迪士尼乐园** | 520 / 2,640 | 76.8 | **66.0 (#2)** | 2 项（排队 `58.9` / 天气 `58.2`） | **39.2%** | 餐饮（`66.5`）与路线（`67.3`）四园领先；高峰期排队与暑热雷雨失守及格线 |
| **长隆度假区** | 431 / 4,313 | 80.2 | **65.0 (#3)** | 2 项（排队 `58.8` / 天气 `58.0`） | 25.1% | 亲子酒景联动强；假期客流脉冲与餐饮预期落差（`-21.5`）明显 |
| **环球影城 (USB/USJ)** | 496 / 6,092 | 69.9 | **63.2 (#4)** | 2 项（排队 `59.0` / 天气 `58.0`） | 18.2% | 独家 IP 号召力强，但超长排队与极端天气显著拉低实测体验 |

---

## 仓库目录结构

```text
Ocean_Park_Dashboard/
├── ocean_park_dashboard.html                    # 单文件自包含主看板（6,580 行核心交付件）
├── README.md                                    # 项目说明文档（简体中文）
├── README.zh-HK.md                              # 项目说明文档（繁體中文）
├── README.en.md                                 # Project Documentation (English)
├── docs/
│   ├── assets/                                  # 主看板核心功能与双汇报视图高清快照
│   ├── TECHNICAL_DOCUMENTATION.md               # 系统技术规格与工程维护白皮书
│   ├── technical_briefing_slides.html           # 12 页 16:9 独立交互式技术架构简报
│   └── winter_festival_benchmark_2026.md        # 2026 香港商圈与竞品乐园冬季档期考证
├── m3_sentiment_pipeline/                       # 模块三并发语义评估与对数加权流水线
│   ├── prepare_dataset.py                       # 四园异构清洗表对齐与标准化 JSONL 生成
│   ├── llm_score_workflow.py                    # Antigravity 批量打标、断点缓存与折半重试
│   ├── aggregate_and_weight.py                  # ECB 对数阻尼加权、百分制映射与汇总导出
│   ├── update_dashboard_html.py                 # 唯一块断言注入主看板 HTML 常量与审计口径
│   ├── m3_llm_scored_all_20229.csv              # 20,229 条全量带标与加权明细表
│   └── m3_aggregated_summary.json               # 四园五维聚合指标与月度趋势交换件
├── search_index/                                # 百度搜索指数实测数据包与同步脚本
│   ├── config/keyword_registry.csv              # 四园核心词与 8 个门票/攻略意图词核验清单
│   ├── templates/                               # 180天日级指数、34省地域、TGI 及 20省秋假明细
│   └── scripts/build_search_index.py            # 一键重算并刷新主看板 SEARCH_INDEX_SNAPSHOT
├── ocean_park/                                  # 香港海洋公园清洗数据集与 Excel 分析底稿
├── disneyland_hk/                               # 香港迪士尼清洗数据集、词库与汇总脚本
├── universal_studios/                           # 环球影城清洗分析管线、双语看板与标准 Prompt
└── chimelong/                                   # 长隆去重原表、清洗数据集与双语看板脚本
```

---

## 数据增量更新与复现指南

日常浏览看板无需运行任何代码。当后续季度接入新一轮社媒采集数据或更新搜索指数时，在仓库根目录按需执行以下脚本（Python 3.9+）：

### 1. 重算模块三情绪加权指标并同步主看板

```bash
# 统一四园清洗 CSV 生成标准输入集
python3 m3_sentiment_pipeline/prepare_dataset.py

# （若有新增未评样本，先在工作流环境执行 m3_sentiment_pipeline/llm_score_workflow.py）

# 执行 ECB 对数阻尼加权聚合并通过唯一性断言回写主看板 HTML
python3 m3_sentiment_pipeline/aggregate_and_weight.py
python3 m3_sentiment_pipeline/update_dashboard_html.py
```

### 2. 更新百度搜索指数与日历窗口快照

```bash
# 在 search_index/templates/*.csv 增补最新实测行后执行：
python3 search_index/scripts/build_search_index.py
```

---

## 数据口径与合规声明

- **实测透明原则**：Facebook / Instagram 因清洗后有效长文本游客评价不足以支撑五维月度细分而暂不纳入；Google Trends 香港区因 `HTTP 429` 限流在模板中诚实留空（预留 `gtrends_hk` 热插拔列），绝不使用估算或随机数据填充。
- **隐私与研究声明**：所有入库社媒文本均已移除用户昵称与作者哈希；未来 7 日挤迫度倍率与百分位锚点为公开资料初始基准配置，正式投产须结合园区历史首次过闸数据进行 PPML 回归校准。
- **许可协议**：本仓库源代码、脚本、单文件看板与技术文档遵循 [MIT License](./LICENSE) 开源协议；内附脱敏聚合数据集仅用于学术研究与内部运营对标，衍生使用须遵守各原始数据平台服务条款。
