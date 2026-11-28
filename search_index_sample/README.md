# 四园百度搜索指数实测数据包（`main` · 已核验上线）

> **当前状态**：**100% 网页端实测数据（`dataStatus=VERIFIED_REAL`）**，已同步写入主看板 [ocean_park_dashboard_sample_V1.html](../ocean_park_dashboard_sample_V1.html) 与独立看板 [search_index_dashboard_sample.html](output/search_index_dashboard_sample.html)。
> - **百度搜索指数**：2026-11-26 于认证会话实时采集（日级趋势 `2026-05-30 ~ 2026-11-25` 共 180 天；34 省市含香港地域分布 `2026-10-27 ~ 2026-11-25`；年龄/性别画像含全网基准 `2026-10-01 ~ 2026-10-31`）。
> - **四园小红书明细**：实时读取 `main` 分支四园真实清洗 CSV（海洋公园 / 迪士尼 / 环球影城 / 长隆）。
> - **透明排除说明**：按需求已彻底移除「巨量算数」与「微信指数」；Google Trends 于 2026-11-26 网页端探测返回 `HTTP 429` 限流，本版诚实留空不伪造，待后续手动导出 CSV 填入 `gtrends_hk` 列后重跑脚本即可自动激活。

---

## 一、核心文件清单

| 文件 | 说明 |
| :--- | :--- |
| `config/keyword_registry.csv` | 四园核心词 + 8 个门票/攻略意图词收录核验状态（8 个全部实测已收录；珠海长隆采用全称词 `珠海长隆海洋王国门票`/`珠海长隆海洋王国攻略`，短词 `珠海长隆门票`/`珠海长隆攻略` 百度返回 `status 10003` 未收录） |
| `templates/search_index_daily.csv` | 720 行（180 天 × 四园）实测百度整体/移动/PC + 门票/攻略意图词 + 四园真实小红书日发帖与咨询数 |
| `templates/search_index_region.csv` | 四园 34 省市（含香港/澳门/台湾）实测百度地域分值（max=1000）与相对占比 |
| `templates/search_index_profile.csv` | 四园实测年龄段（0-19 / 20-29 / 30-39 / 40-49 / 50+）与性别占比、全网基准占比及 TGI |
| `templates/calendar_windows_2026.csv` | 对齐主看板 M4 的双轨日历窗口配置（含端午、暑期、中秋、国庆、调休补班、重阳、哈啰喂，及 2026 分波次核验秋假窗 `9/11–12/22`） |
| `templates/autumn_break_2026_details.csv` | 截至 2026-11-27 核验的全国 20 省市（含香港）中小学秋假明细表（214 行，含 175 条精确日期记录与大湾区 9+2 城市核查） |
| `data/baidu_index_raw_20261126.json` | 原始实测归档 JSON（供复核审计） |
| `data/autumn-break-2026.xlsx` | 2026 年中小学秋假核查原始底稿归档（含原文链接与格式，供审计查阅） |
| `scripts/build_search_index_sample.py` | 一键聚合重算并自动同步主看板 `ocean_park_dashboard_sample_V1.html` |

---

## 二、后续增量更新

每次在 `templates/*.csv` 增补最新日期实测行（或补入 Google Trends CSV）后，执行一次：

```bash
python3 search_index_sample/scripts/build_search_index_sample.py
```

脚本会自动重算四园 M1 / M2 / M4 全部指标并同步刷新主看板 `ocean_park_dashboard_sample_V1.html`。
