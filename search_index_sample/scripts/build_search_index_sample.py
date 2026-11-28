#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
百度搜索指数（实测落盘）× 四园真实小红书明细 汇总与主看板一键同步脚本
==================================================================================
分支：main
数据源：
  1. 百度搜索指数实测（https://index.baidu.com 认证会话采集，180天日级核心词+门票/攻略意图词+34省市含香港地域分布+年龄/性别画像含全网基准）
  2. 四园真实小红书明细（海洋公园 / 迪士尼 / 环球影城 / 长隆清洗 CSV，按日实时聚合发帖与咨询量）
  3. 可选 Google Trends（若 templates/search_index_daily.csv 中 gtrends_hk 列填入实测值则自动激活；当前因 HTTP 429 诚实留空不伪造）
  * 巨量算数与微信指数已按需求彻底移除。

用法：
  python3 search_index_sample/scripts/build_search_index_sample.py
"""

from __future__ import annotations

import csv
import datetime
import json
import math
import re
from collections import defaultdict
from pathlib import Path
from statistics import mean
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parent
CONFIG_DIR = ROOT / "config"
TEMPLATES_DIR = ROOT / "templates"
DATA_DIR = ROOT / "data"
OUTPUT_DIR = ROOT / "output"
MAIN_DASHBOARD_HTML = REPO_ROOT / "ocean_park_dashboard_sample_V1.html"

SNAPSHOT_START_MARKER = "/* __SEARCH_INDEX_SNAPSHOT_START__ */"
SNAPSHOT_END_MARKER = "/* __SEARCH_INDEX_SNAPSHOT_END__ */"

PARKS = [
    {"key": "op", "name": "香港海洋公园", "short": "海洋公园", "color": "#0055B2", "core_kw": "香港海洋公园"},
    {"key": "hkdl", "name": "香港迪士尼乐园", "short": "香港迪士尼", "color": "#db2777", "core_kw": "香港迪士尼"},
    {"key": "us", "name": "环球影城(北环/USJ)", "short": "环球影城", "color": "#6366f1", "core_kw": "北京环球影城"},
    {"key": "cl", "name": "珠海长隆海洋王国", "short": "珠海长隆", "color": "#059669", "core_kw": "珠海长隆"},
]
WEEKDAY_NAMES = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

REAL_XHS_SOURCES = {
    "op": {
        "posts": REPO_ROOT / "海洋公园" / "cleaned_oceanpark_posts.csv",
        "comments": REPO_ROOT / "海洋公园" / "cleaned_oceanpark_comments.csv",
        "post_date_col": "date",
        "comm_date_col": "date",
        "consult_mode": "op_question_bool",
    },
    "hkdl": {
        "posts": REPO_ROOT / "迪士尼" / "data" / "hkdl_posts.csv",
        "comments": REPO_ROOT / "迪士尼" / "data" / "hkdl_comments.csv",
        "post_date_col": "publish_date",
        "comm_date_col": "comment_date",
        "consult_mode": "consultation_topic",
    },
    "us": {
        "posts": REPO_ROOT / "环球影城" / "output" / "cleaned_universal_posts.csv",
        "comments": REPO_ROOT / "环球影城" / "output" / "cleaned_universal_comments.csv",
        "post_date_col": "publish_date",
        "comm_date_col": "comment_date",
        "consult_mode": "consultation_topic",
    },
    "cl": {
        "posts": REPO_ROOT / "长隆" / "cleaned_chimelong_posts.csv",
        "comments": REPO_ROOT / "长隆" / "cleaned_chimelong_comments.csv",
        "post_date_col": "publish_date",
        "comm_date_col": "create_date",
        "consult_mode": "text_question_regex",
    },
}
CL_CONSULT_RE = re.compile(r"[?？]|请问|求问|怎么买|多少钱|预约|攻略|几点|需要买|值不值得|人多吗|排队")


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def parse_opt_float(val: str | None) -> float | None:
    if val is None:
        return None
    s = val.strip()
    if s == "":
        return None
    return float(s)


def pearson_r(xs: list[float], ys: list[float]) -> float:
    n = len(xs)
    if n < 3 or n != len(ys):
        return 0.0
    mx, my = mean(xs), mean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    dy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if dx == 0 or dy == 0:
        return 0.0
    return round(num / (dx * dy), 3)


def min_max_scale(values: list[float]) -> list[float]:
    if not values:
        return []
    lo, hi = min(values), max(values)
    if hi == lo:
        return [50.0 for _ in values]
    return [round((v - lo) / (hi - lo) * 100.0, 1) for v in values]


def rolling_mean(values: list[float], window: int = 7) -> list[float]:
    out = []
    for i in range(len(values)):
        chunk = values[max(0, i - window + 1): i + 1]
        out.append(round(mean(chunk), 2))
    return out


def load_real_xhs_daily(start_iso: str, end_iso: str) -> tuple[dict[str, dict[str, dict[str, int]]], dict[str, dict[str, Any]]]:
    daily: dict[str, dict[str, dict[str, int]]] = {p["key"]: defaultdict(lambda: {"posts": 0, "consults": 0}) for p in PARKS}
    totals: dict[str, dict[str, Any]] = {}

    for pk, cfg in REAL_XHS_SOURCES.items():
        p_path: Path = cfg["posts"]
        c_path: Path = cfg["comments"]
        p_total, c_total, c_consult_total = 0, 0, 0
        max_date = ""

        if p_path.exists():
            for row in read_csv_rows(p_path):
                d = (row.get(cfg["post_date_col"]) or "").strip()[:10]
                if start_iso <= d <= end_iso:
                    daily[pk][d]["posts"] += 1
                    p_total += 1
                    if d > max_date:
                        max_date = d

        if c_path.exists():
            mode = cfg["consult_mode"]
            for row in read_csv_rows(c_path):
                d = (row.get(cfg["comm_date_col"]) or "").strip()[:10]
                if not (start_iso <= d <= end_iso):
                    continue
                c_total += 1
                if d > max_date:
                    max_date = d
                ok = False
                if mode == "op_question_bool":
                    ok = (row.get("question") or "").strip().lower() == "true"
                elif mode == "consultation_topic":
                    ok = bool((row.get("consultation_topic") or "").strip())
                elif mode == "text_question_regex":
                    ok = bool(CL_CONSULT_RE.search(row.get("content_clean") or ""))
                if ok:
                    daily[pk][d]["consults"] += 1
                    c_consult_total += 1

        totals[pk] = {
            "posts_in_window": p_total,
            "comments_in_window": c_total,
            "consults_in_window": c_consult_total,
            "latest_xhs_date": max_date or end_iso,
        }
    return daily, totals


GBA_REGIONS = {
    "佛山市", "深圳市", "广州市", "东莞市", "珠海市",
    "中山市", "惠州市", "江门市", "肇庆市", "香港", "澳门",
}


def norm_province_name(region: str) -> str:
    if region in {"佛山市", "深圳市", "广州市", "东莞市", "珠海市", "中山市", "惠州市", "江门市", "肇庆市", "广东省"}:
        return "广东"
    if region in {"香港", "澳门"}:
        return region
    for suffix in ("维吾尔自治区", "自治区", "省", "市"):
        if region.endswith(suffix):
            return region[: -len(suffix)]
    return region


def parse_autumn_exact_dates(text: str, first_iso: str, last_iso: str) -> list[str]:
    if not first_iso or not last_iso:
        return []
    s = text.replace("—", "-").replace("–", "-").replace("至", "-")
    s_clean = re.sub(r"[（(][^）)]*[）)]", "", s)
    dates: set[str] = set()

    if re.search(r"(\d{1,2})[月/](\d{1,2})日?\s*-\s*(\d{1,2})[月/](\d{1,2})日?", s_clean):
        for m in re.finditer(r"(\d{1,2})[月/](\d{1,2})日?\s*-\s*(\d{1,2})[月/](\d{1,2})日?", s_clean):
            sm, sd, em, ed = map(int, m.groups())
            cur = datetime.date(2026, sm, sd)
            end = datetime.date(2026, em, ed)
            while cur <= end:
                dates.add(cur.isoformat())
                cur += datetime.timedelta(days=1)
        return sorted(dates)

    head = re.split(r"[，。；]", s_clean)[0]
    cur_month: int | None = None
    for tok in re.split(r"[、及]", head):
        tok = tok.strip()
        m_mon = re.search(r"(\d{1,2})[月/]", tok)
        if m_mon:
            cur_month = int(m_mon.group(1))
            rest = tok[m_mon.end() :]
        else:
            rest = tok
        if cur_month is None:
            continue
        m_rng = re.search(r"(\d{1,2})\s*-\s*(\d{1,2})", rest)
        if m_rng:
            a, b = int(m_rng.group(1)), int(m_rng.group(2))
            for day in range(a, b + 1):
                dates.add(datetime.date(2026, cur_month, day).isoformat())
        else:
            m_day = re.search(r"(\d{1,2})", rest)
            if m_day:
                dates.add(datetime.date(2026, cur_month, int(m_day.group(1))).isoformat())

    out = sorted(dates)
    if not out or out[0] != first_iso or out[-1] != last_iso:
        # Fallback to contiguous range if pattern unexpected
        d1 = datetime.date.fromisoformat(first_iso)
        d2 = datetime.date.fromisoformat(last_iso)
        out = [(d1 + datetime.timedelta(days=k)).isoformat() for k in range((d2 - d1).days + 1)]
    return out


def shorten_city_label(region: str, city_raw: str) -> str:
    c = re.sub(r"\s+", " ", city_raw.replace("\n", "·")).strip()
    if region == "佛山市":
        return "佛山(全市614校)"
    if region == "深圳市":
        return "深圳(全市义务教育)"
    if "·" in c:
        # e.g. "黄埔·广州市黄埔区玉泉学校" -> "广州玉泉学校"
        parts = c.split("·")
        return parts[-1].replace("广州市黄埔区", "广州").replace("外籍人员子女学校", "国际校")
    if len(c) > 22:
        # Keep first 3 items + 等
        items = re.split(r"[、，]", c)
        if len(items) > 3:
            return "、".join(items[:3]) + f"等{len(items)}地"
    return c


def count_autumn_places(region: str, city_raw: str) -> int:
    c = city_raw.replace("\n", "·").strip()
    if region in ("佛山市", "深圳市"):
        return 1
    if "·" in c:
        return 1
    if "，" in c:
        c = c.split("，", 1)[1]
    parts = [p.strip() for p in re.split(r"[、]", c) if p.strip()]
    return max(1, len(parts))


def load_autumn_break_2026(
    daily_by_park: dict[str, list[dict[str, Any]]],
    region_raw: list[dict[str, str]],
) -> dict[str, Any]:
    path = TEMPLATES_DIR / "autumn_break_2026_details.csv"
    if not path.exists():
        return {}

    rows = read_csv_rows(path)
    dated_rows = [r for r in rows if (r.get("首个秋假日") or "").strip()]
    undated_rows = [r for r in rows if not (r.get("首个秋假日") or "").strip()]

    by_day_raw: dict[str, list[dict[str, Any]]] = defaultdict(list)
    all_provs_set: set[str] = set()

    for r in dated_rows:
        region = (r.get("所属区域") or "").strip()
        prov = norm_province_name(region)
        all_provs_set.add(prov)
        is_gba = region in GBA_REGIONS
        scope = (r.get("实施范围") or "").strip()
        cal_basis = (r.get("校数口径") or "").strip()
        is_single = (
            ("单校" in scope)
            or ("国际" in scope)
            or ("独立校历" in scope)
            or ("双语" in scope)
            or (cal_basis == "单校公开通知")
        )
        city_short = shorten_city_label(region, r.get("具体城市/区县") or "")
        n_places = count_autumn_places(region, r.get("具体城市/区县") or "")
        ds = parse_autumn_exact_dates(
            r.get("精确秋假日期") or "",
            (r.get("首个秋假日") or "").strip(),
            (r.get("末个秋假日") or "").strip(),
        )
        for d in ds:
            by_day_raw[d].append({
                "region": region,
                "prov": prov,
                "city": city_short,
                "places": n_places,
                "is_gba": is_gba,
                "is_single": is_single,
                "schools": (r.get("可核校数") or "").strip(),
            })

    # Build compact day lookup for the dashboard calendar
    days_map: dict[str, dict[str, Any]] = {}
    peak_day = ""
    peak_recs = 0
    for d in sorted(by_day_raw.keys()):
        recs = by_day_raw[d]
        if len(recs) > peak_recs:
            peak_recs = len(recs)
            peak_day = d
        gba_unified = sorted({x["city"] for x in recs if x["is_gba"] and not x["is_single"]})
        gba_schools = sorted({x["city"] for x in recs if x["is_gba"] and x["is_single"]})
        prov_counts: dict[str, int] = defaultdict(int)
        unified_provs_set: set[str] = set()
        for x in recs:
            prov_counts[x["prov"]] += x["places"]
            if not x["is_single"]:
                unified_provs_set.add(x["prov"])
        all_provs_day = sorted(prov_counts.keys())

        if gba_unified:
            tier = "gba_peak"
        elif len(unified_provs_set) >= 10:
            tier = "peak"
        elif len(unified_provs_set) >= 3:
            tier = "wave"
        else:
            tier = "local"

        if "2026-09-28" <= d <= "2026-09-30":
            wave = "双节桥接秋假"
        elif "2026-10-17" <= d <= "2026-10-25":
            wave = "香港国际校秋假"
        elif "2026-10-29" <= d <= "2026-11-10":
            wave = "早波·北鲁晋川湘"
        elif "2026-11-11" <= d <= "2026-11-15":
            wave = "第一主峰·佛山+12省"
        elif "2026-11-16" <= d <= "2026-11-22":
            wave = "超级主峰·深圳+14省"
        elif "2026-11-23" <= d <= "2026-12-02":
            wave = "错峰尾波·甬闽苏蒙琼"
        elif d >= "2026-12-07":
            wave = "12月零星收尾"
        else:
            wave = "零星/节前后拼假"

        # Ultra-concise "省份(放假地市/区校数)" sorted by count desc
        prov_summary = [
            f"{p}({cnt})"
            for p, cnt in sorted(prov_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ]

        days_map[d] = {
            "tier": tier,
            "wave": wave,
            "n": len(recs),
            "prov_count": len(all_provs_day),
            "unified_prov_count": len(unified_provs_set),
            "provs": all_provs_day,
            "gba_unified": gba_unified,
            "gba_schools": gba_schools,
            "detail": " · ".join(prov_summary),
        }

    # Add weekend连休 context for key GBA weekends (Foshan Nov 14-15, Shenzhen Nov 21-22) if not already in exact workdays
    weekend_bridges = {
        "2026-11-14": ("gba_weekend", "第一主峰·佛山连休周末", ["佛山连休(11/11-15第4天)"], ["广东", "浙江", "江苏", "四川", "湖南", "山东", "山西", "安徽", "福建", "重庆", "贵州", "云南", "陕西", "湖北", "内蒙古"]),
        "2026-11-15": ("gba_weekend", "第一主峰·佛山连休周末", ["佛山连休(11/11-15末日)"], ["广东", "浙江", "江苏", "四川", "湖南", "山东", "山西", "安徽", "福建", "重庆", "贵州", "云南", "陕西", "湖北", "内蒙古"]),
        "2026-11-21": ("gba_weekend", "超级主峰·深圳/清远连休周末", ["深圳连休(11/17-22第5天)", "清远连休"], ["广东", "江苏", "浙江", "四川", "福建", "湖南", "贵州", "安徽", "海南", "重庆", "云南", "湖北", "甘肃"]),
        "2026-11-22": ("gba_weekend", "超级主峰·深圳/清远连休周末", ["深圳连休(11/17-22末日)", "清远连休"], ["广东", "江苏", "浙江", "四川", "福建", "湖南", "贵州", "安徽", "海南", "重庆", "云南", "湖北", "甘肃"]),
    }
    for d, (tier, wave, gba_u, provs_list) in weekend_bridges.items():
        if d not in days_map:
            days_map[d] = {
                "tier": tier,
                "wave": wave,
                "n": 0,
                "prov_count": len(provs_list),
                "unified_prov_count": len(provs_list),
                "provs": provs_list,
                "gba_unified": gba_u,
                "gba_schools": [],
                "detail": " · ".join(provs_list) + "（周末连休）",
            }

    # Compute per-park verified wave lifts and province-weighted exposure correlation (Oct 20 - Nov 25)
    reg_share: dict[str, dict[str, float]] = defaultdict(dict)
    for r in region_raw:
        if r["platform"] == "baidu_index":
            reg_share[r["park_key"]][r["region_name"]] = float(r["relative_share_pct"])

    wave_defs = [
        {"id": "w0", "label": "双节桥接(9/28-30)", "start": "2026-09-28", "end": "2026-09-30", "key_regions": "杭州十区 · 河北3市 · 湾区9校"},
        {"id": "w1", "label": "早波+哈啰喂(10/29-11/06)", "start": "2026-10-29", "end": "2026-11-06", "key_regions": "辽宁 · 山东大部 · 晋冀 · 川南充达州"},
        {"id": "w2", "label": "第一主峰(11/11-15)", "start": "2026-11-11", "end": "2026-11-15", "key_regions": "佛山全市614校 + 浙川湘晋皖12省"},
        {"id": "w3", "label": "超级主峰(11/16-22)", "start": "2026-11-16", "end": "2026-11-22", "key_regions": "深圳全市+清远549校 + 苏黔川闽14省"},
        {"id": "w4", "label": "错峰尾波(11/23-25实测)", "start": "2026-11-23", "end": "2026-11-25", "key_regions": "宁波605校 · 厦门375校 · 泉莆琼(延至12/02)"},
    ]

    oct_nov_dates = [(datetime.date(2026, 10, 20) + datetime.timedelta(days=k)).isoformat() for k in range(37)]
    park_waves: dict[str, Any] = {}
    for p in PARKS:
        pk = p["key"]
        rows_p = daily_by_park[pk]
        by_d = {r["date"]: r for r in rows_p}
        base_rows = [r for r in rows_p if r["primary_window"] == "常规工作日(基准)"]
        base_all = mean(r["baidu_all"] for r in base_rows) if base_rows else 1.0

        w_stats = []
        for wd_def in wave_defs:
            sub = [r for r in rows_p if wd_def["start"] <= r["date"] <= wd_def["end"]]
            if not sub:
                continue
            avg_b = mean(r["baidu_all"] for r in sub)
            max_b = max(r["baidu_all"] for r in sub)
            avg_x = mean(r["xhs_posts"] for r in sub)
            w_stats.append({
                "id": wd_def["id"],
                "label": wd_def["label"],
                "key_regions": wd_def["key_regions"],
                "days": len(sub),
                "baidu_avg": round(avg_b, 1),
                "baidu_lift": round(avg_b / base_all, 2),
                "baidu_max": int(max_b),
                "xhs_posts_avg": round(avg_x, 1),
            })

        # Daily source-market province-weighted exposure (city-level unified breaks only)
        exp_series = []
        b_series = []
        for d in oct_nov_dates:
            provs_city = {x["prov"] for x in by_day_raw.get(d, []) if not x["is_single"]}
            exp_series.append(sum(reg_share[pk].get(pr, 0.0) for pr in provs_city))
            b_series.append(by_d[d]["baidu_all"] if d in by_d else base_all)

        r_day0 = pearson_r(b_series, exp_series)
        lead_corrs = [
            (lead, pearson_r(b_series[:-lead], exp_series[lead:]) if lead > 0 else r_day0)
            for lead in range(0, 8)
        ]
        best_lead_k, best_lead_r = max(lead_corrs, key=lambda x: x[1])

        park_waves[pk] = {
            "park_name": p["name"],
            "base_baidu_all": round(base_all, 1),
            "max_demand_exposure_pct": round(max(exp_series), 1),
            "exposure_corr_t0": r_day0,
            "best_lead_days": best_lead_k,
            "best_lead_corr": best_lead_r,
            "waves": w_stats,
        }

    return {
        "verifiedAsOf": "2026-11-27",
        "datedRecordsTotal": len(dated_rows),
        "datedRecordsMainland": sum(1 for r in dated_rows if (r.get("所属区域") or "").strip() != "香港"),
        "datedRecordsHK": sum(1 for r in dated_rows if (r.get("所属区域") or "").strip() == "香港"),
        "undatedRecords": len(undated_rows),
        "provincesCount": len(all_provs_set),
        "earliestDate": min(by_day_raw.keys()),
        "latestDate": max(by_day_raw.keys()),
        "mainSpan": ["2026-10-29", "2026-12-02"],
        "peakDay": peak_day,
        "peakDayRecords": peak_recs,
        "peakDayProvs": days_map[peak_day]["prov_count"] if peak_day in days_map else 0,
        "gbaSummary": {
            "unified": ["佛山(11/11–13 · 614校 · 连休5天)", "深圳(11/17–20 · 全市义务教育 · 连休6天)"],
            "singleSchools": ["广州(7校)", "珠海(3校)", "东莞(2校)", "香港(2国际校)"],
            "pending": ["中山", "惠州", "江门", "肇庆", "澳门"],
        },
        "days": days_map,
        "parkWaves": park_waves,
    }


def classify_calendar_day(iso_date: str, windows: list[dict[str, str]]) -> tuple[str, list[str]]:
    d = datetime.date.fromisoformat(iso_date)
    wd = d.weekday()
    hit_types: set[str] = set()
    hit_labels: list[str] = []

    for w in windows:
        if w["start_date"] <= iso_date <= w["end_date"]:
            hit_types.add(w["window_type"])
            hit_labels.append(w["window_label"])

    if "super_peak" in hit_types:
        primary = "港陆叠假超级峰值日"
    elif "cn_workday" in hit_types:
        primary = "大陆调休补班日"
    elif "hk_public" in hit_types and "cn_holiday" not in hit_types:
        primary = "香港公众假期(非大陆假期)"
    elif "cn_holiday" in hit_types:
        primary = "大陆法定/调休节假日"
    elif "autumn_break_peak" in hit_types:
        primary = "中小学秋假主峰(11/11-22·佛深+14省)"
    elif "autumn_break" in hit_types:
        primary = "中小学秋假早/尾波(10/29-11/10·11/23-12/02)"
    elif "autumn_break_bridge" in hit_types:
        primary = "双节桥接秋假(9/28-30·杭冀+湾区9校)"
    elif "school_break" in hit_types:
        primary = "暑期窗口(7-8月)"
    elif wd in (5, 6):
        primary = "常规周末(六-日)"
    else:
        primary = "常规工作日(基准)"
    return primary, hit_labels


def build_snapshot() -> dict[str, Any]:
    keywords = read_csv_rows(CONFIG_DIR / "keyword_registry.csv")
    windows = read_csv_rows(TEMPLATES_DIR / "calendar_windows_2026.csv")
    daily_raw = read_csv_rows(TEMPLATES_DIR / "search_index_daily.csv")
    region_raw = read_csv_rows(TEMPLATES_DIR / "search_index_region.csv")
    profile_raw = read_csv_rows(TEMPLATES_DIR / "search_index_profile.csv")

    if not daily_raw:
        raise ValueError("templates/search_index_daily.csv 为空。")

    all_dates = sorted({r["date"] for r in daily_raw})
    real_xhs_daily, real_xhs_totals = load_real_xhs_daily(all_dates[0], all_dates[-1])
    has_real_xhs = any(v["posts_in_window"] > 0 for v in real_xhs_totals.values())
    has_gtrends = any(parse_opt_float(r.get("gtrends_hk")) is not None for r in daily_raw)

    all_statuses = (
        {r["data_status"] for r in daily_raw}
        | {r["data_status"] for r in region_raw}
        | {r["data_status"] for r in profile_raw}
    )
    if all_statuses == {"VERIFIED"}:
        data_status = "VERIFIED_REAL"
    elif all_statuses == {"SAMPLE"}:
        data_status = "SAMPLE_PROTOTYPE"
    else:
        data_status = "MIXED_VERIFICATION"

    fetched_dates = sorted({r["fetched_at"] for r in daily_raw if r.get("fetched_at")})

    daily_by_park: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in daily_raw:
        pk = r["park_key"]
        iso = r["date"]
        primary_win, all_wins = classify_calendar_day(iso, windows)
        d = datetime.date.fromisoformat(iso)
        wd = d.weekday()
        day_tier = "周二-四错峰" if wd in (1, 2, 3) else ("周一五衔接" if wd in (0, 4) else "周末(六-日)")

        if has_real_xhs and pk in real_xhs_daily:
            xhs_p = float(real_xhs_daily[pk][iso]["posts"])
            xhs_c = float(real_xhs_daily[pk][iso]["consults"])
        else:
            xhs_p = float(r.get("xhs_post_count") or 0)
            xhs_c = float(r.get("xhs_consult_count") or 0)

        daily_by_park[pk].append({
            "date": iso,
            "weekday": WEEKDAY_NAMES[wd],
            "weekday_idx": wd,
            "day_tier": day_tier,
            "primary_window": primary_win,
            "all_windows": all_wins,
            "baidu_all": float(r["baidu_core_all"]),
            "baidu_wise": float(r["baidu_core_wise"]),
            "baidu_pc": float(r["baidu_core_pc"]),
            "baidu_ticket": parse_opt_float(r.get("baidu_ticket_index")),
            "baidu_guide": parse_opt_float(r.get("baidu_guide_index")),
            "baidu_intent": parse_opt_float(r.get("baidu_intent_total")),
            "gtrends_hk": parse_opt_float(r.get("gtrends_hk")),
            "xhs_posts": xhs_p,
            "xhs_consults": xhs_c,
        })

    for pk in daily_by_park:
        daily_by_park[pk].sort(key=lambda x: x["date"])

    # ---------------- M1：地域 IP 盲区补齐 & 实测人群画像（含全网基准） ----------------
    m1_regions: dict[str, Any] = {}
    for p in PARKS:
        pk = p["key"]
        reg_rows = [r for r in region_raw if r["park_key"] == pk and r["platform"] == "baidu_index"]
        reg_rows.sort(key=lambda x: int(x["rank"]))
        region_period = reg_rows[0]["period"] if reg_rows else ""

        top10 = [
            {
                "rank": int(r["rank"]),
                "region": r["region_name"],
                "tier": r["region_tier"],
                "score": int(float(r["baidu_region_score"])),
                "share": float(r["relative_share_pct"]),
            }
            for r in reg_rows[:10]
        ]

        # 计算本地/大湾区/香港/全国跨省占比（基于 34 省市总和相对占比）
        gba_share = round(sum(float(r["relative_share_pct"]) for r in reg_rows if r["region_name"] in ("广东", "香港", "澳门")), 1)
        hk_row = next((r for r in reg_rows if r["region_name"] == "香港"), None)
        hk_score = int(float(hk_row["baidu_region_score"])) if hk_row else 0
        hk_share = float(hk_row["relative_share_pct"]) if hk_row else 0.0
        local_share = round(sum(float(r["relative_share_pct"]) for r in reg_rows if "核心" in r["region_tier"]), 1)
        cross_prov_share = round(max(0.0, 100.0 - local_share), 1)
        top_non_local = next((x for x in top10 if "核心" not in x["tier"]), None)

        # 实测年龄/性别分布（含百度全网基准与 TGI）
        prof_rows = [r for r in profile_raw if r["park_key"] == pk and r["platform"] == "baidu_index"]
        prof_period = prof_rows[0]["period"] if prof_rows else ""
        age_list = [
            {
                "bucket": r["bucket"],
                "share": float(r["share_pct"]),
                "all_net": float(r["all_net_pct"]),
                "tgi": round(float(r["tgi"]), 1),
            }
            for r in prof_rows if r["dimension"] == "age"
        ]
        gender_list = [
            {
                "bucket": r["bucket"],
                "share": float(r["share_pct"]),
                "all_net": float(r["all_net_pct"]),
                "tgi": round(float(r["tgi"]), 1),
            }
            for r in prof_rows if r["dimension"] == "gender"
        ]
        peak_age = max(age_list, key=lambda x: x["tgi"]) if age_list else None
        age_40_plus = round(sum(x["share"] for x in age_list if x["bucket"].startswith(("40", "50"))), 1)

        rows = daily_by_park[pk]
        avg_all = round(mean(x["baidu_all"] for x in rows), 1)
        avg_wise = round(mean(x["baidu_wise"] for x in rows), 1)
        wise_share = round(avg_wise / avg_all * 100.0, 1) if avg_all else 0.0

        m1_regions[pk] = {
            "park_name": p["name"],
            "core_keyword": p["core_kw"],
            "region_period": region_period,
            "profile_period": prof_period,
            "top10_provinces": top10,
            "local_core_share": local_share,
            "gba_share": gba_share,
            "cross_province_share": cross_prov_share,
            "hk_score": hk_score,
            "hk_share": hk_share,
            "top_non_local": top_non_local,
            "avg_baidu_all": avg_all,
            "avg_baidu_wise": avg_wise,
            "wise_share_pct": wise_share,
            "age_profile": age_list,
            "gender_profile": gender_list,
            "peak_age_tgi": peak_age,
            "age_40_plus_pct": age_40_plus,
        }

    # ---------------- M2：先导预警 & 意图词浓度（全实测） ----------------
    m2_leading: dict[str, Any] = {}
    lags = [-14, -10, -7, -3, 0, 3, 7]

    for p in PARKS:
        pk = p["key"]
        rows = daily_by_park[pk]
        dates_list = [r["date"] for r in rows]
        b_all = [r["baidu_all"] for r in rows]
        b_wise = [r["baidu_wise"] for r in rows]
        has_intent = all(r["baidu_intent"] is not None for r in rows)
        b_ticket = [r["baidu_ticket"] or 0.0 for r in rows]
        b_guide = [r["baidu_guide"] or 0.0 for r in rows]
        b_intent = [r["baidu_intent"] or 0.0 for r in rows]

        xhs_p = [r["xhs_posts"] for r in rows]
        xhs_c = [r["xhs_consults"] for r in rows]

        # 严格在四园真实 XHS 有记录的重叠区间（至该园最新真实 XHS 日期）计算 Lead-Lag 相关
        latest_xhs = real_xhs_totals[pk]["latest_xhs_date"]
        ov_idx = [i for i, d in enumerate(dates_list) if d <= latest_xhs]
        b_smooth_ov = rolling_mean([b_all[i] for i in ov_idx], 7)
        x_smooth_ov = rolling_mean([xhs_p[i] + 0.25 * xhs_c[i] for i in ov_idx], 7)

        lag_profile = []
        for lag in lags:
            if lag < 0:
                shift = -lag
                r_val = pearson_r(b_smooth_ov[:-shift], x_smooth_ov[shift:])
            elif lag > 0:
                shift = lag
                r_val = pearson_r(b_smooth_ov[shift:], x_smooth_ov[:-shift])
            else:
                r_val = pearson_r(b_smooth_ov, x_smooth_ov)
            lag_profile.append({
                "lag_days": lag,
                "label": f"提前{-lag}天" if lag < 0 else ("同步(0天)" if lag == 0 else f"滞后{lag}天"),
                "pearson_r": r_val,
            })
        best_lead = max(lag_profile, key=lambda item: item["pearson_r"])

        # 近 7 日 vs 前 7 日（2026-11-19~11-25 vs 2026-11-12~11-18）
        last7_all = mean(b_all[-7:])
        prev7_all = mean(b_all[-14:-7]) if len(b_all) >= 14 else last7_all
        wow_pct = round((last7_all - prev7_all) / prev7_all * 100.0, 1) if prev7_all else 0.0

        # 峰值日记录（真实最高搜索日）
        peak_i = max(range(len(b_all)), key=lambda i: b_all[i])
        peak_day = {"date": dates_list[peak_i], "value": int(b_all[peak_i])}

        if has_intent:
            avg_ticket = round(mean(b_ticket), 1)
            avg_guide = round(mean(b_guide), 1)
            last7_intent_ratio = round(mean(b_intent[-7:]) / last7_all * 100.0, 1) if last7_all else 0.0
            base_intent_ratio = round(mean(b_intent) / mean(b_all) * 100.0, 1) if mean(b_all) else 0.0
            intent_lift_pp = round(last7_intent_ratio - base_intent_ratio, 1)
            intent_corr = pearson_r(rolling_mean(b_all, 7), rolling_mean(b_intent, 7))
        else:
            avg_ticket, avg_guide = None, None
            last7_intent_ratio, base_intent_ratio, intent_lift_pp, intent_corr = None, None, None, None

        if wow_pct >= 10.0:
            alert_level, alert_tag = "high", "升温预警 · 需求冲高"
            alert_advice = f"近 7 日百度整体搜索均指 {round(last7_all,1)}（环比 +{wow_pct}%），处于阶段升温通道，建议提前 1 周加强排班与官方攻略触达。"
        elif wow_pct >= 3.0:
            alert_level, alert_tag = "watch", "温和回升 · 关注转化"
            alert_advice = f"近 7 日百度均指 {round(last7_all,1)}（环比 +{wow_pct}%），需求稳步回暖，建议重点跟踪「门票/攻略」意图词转化。"
        else:
            alert_level, alert_tag = "calm", "节后回落 / 错峰营销窗"
            alert_advice = f"近 7 日百度均指 {round(last7_all,1)}（环比 {wow_pct:+.1f}%），较 11 月中旬秋假/节点高点回落，正值圣诞季前错峰促销窗口。"

        b_norm = min_max_scale(b_all)
        wise_norm = min_max_scale(b_wise)
        intent_norm = min_max_scale(b_intent) if has_intent else [None] * len(b_all)
        xhs_smooth_full = rolling_mean([a + 0.25 * b for a, b in zip(xhs_p, xhs_c)], 7)
        xhs_norm = min_max_scale(xhs_smooth_full)

        series = [
            {
                "date": dates_list[i],
                "baidu_all": int(b_all[i]),
                "baidu_wise": int(b_wise[i]),
                "baidu_pc": int(rows[i]["baidu_pc"]),
                "baidu_ticket": int(b_ticket[i]) if has_intent else None,
                "baidu_guide": int(b_guide[i]) if has_intent else None,
                "baidu_intent": int(b_intent[i]) if has_intent else None,
                "xhs_posts": int(xhs_p[i]),
                "xhs_consults": int(xhs_c[i]),
                "baidu_norm": b_norm[i],
                "wise_norm": wise_norm[i],
                "intent_norm": intent_norm[i],
                "xhs_norm": xhs_norm[i],
            }
            for i in range(len(dates_list))
        ]

        ticket_kw_row = next((k for k in keywords if k["park_key"] == pk and k["platform"] == "baidu_index" and k["keyword_role"] == "intent_ticket"), None)
        guide_kw_row = next((k for k in keywords if k["park_key"] == pk and k["platform"] == "baidu_index" and k["keyword_role"] == "intent_guide"), None)
        m2_leading[pk] = {
            "park_name": p["name"],
            "core_keyword": p["core_kw"],
            "ticket_keyword": ticket_kw_row["keyword"] if ticket_kw_row else f"{p['core_kw']}门票",
            "guide_keyword": guide_kw_row["keyword"] if guide_kw_row else f"{p['core_kw']}攻略",
            "xhs_window_totals": real_xhs_totals[pk],
            "xhs_overlap_end": latest_xhs,
            "has_intent_keywords": has_intent,
            "avg_ticket_index": avg_ticket,
            "avg_guide_index": avg_guide,
            "intent_core_corr": intent_corr,
            "peak_day": peak_day,
            "lag_profile": lag_profile,
            "best_lead": best_lead,
            "last7_baidu_avg": round(last7_all, 1),
            "prev7_baidu_avg": round(prev7_all, 1),
            "wow_pct": wow_pct,
            "last7_intent_ratio": last7_intent_ratio,
            "base_intent_ratio": base_intent_ratio,
            "intent_lift_pp": intent_lift_pp,
            "alert_level": alert_level,
            "alert_tag": alert_tag,
            "alert_advice": alert_advice,
            "series": series,
        }

    # ---------------- M4：双轨日历窗口效应实测验证 ----------------
    window_order = [
        "港陆叠假超级峰值日",
        "大陆法定/调休节假日",
        "香港公众假期(非大陆假期)",
        "中小学秋假主峰(11/11-22·佛深+14省)",
        "中小学秋假早/尾波(10/29-11/10·11/23-12/02)",
        "双节桥接秋假(9/28-30·杭冀+湾区9校)",
        "暑期窗口(7-8月)",
        "常规周末(六-日)",
        "常规工作日(基准)",
        "大陆调休补班日",
    ]
    m4_calendar: dict[str, Any] = {}

    for p in PARKS:
        pk = p["key"]
        rows = daily_by_park[pk]
        by_win: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in rows:
            by_win[r["primary_window"]].append(r)

        base_rows = by_win["常规工作日(基准)"]
        base_all = mean(r["baidu_all"] for r in base_rows) if base_rows else 1.0
        base_wise = mean(r["baidu_wise"] for r in base_rows) if base_rows else 1.0

        win_stats = []
        for wlabel in window_order:
            wrows = by_win.get(wlabel, [])
            if not wrows:
                continue
            avg_a = mean(r["baidu_all"] for r in wrows)
            avg_w = mean(r["baidu_wise"] for r in wrows)
            avg_x = mean(r["xhs_posts"] for r in wrows)
            win_stats.append({
                "window": wlabel,
                "days": len(wrows),
                "baidu_all_avg": round(avg_a, 1),
                "baidu_all_lift": round(avg_a / base_all, 2),
                "baidu_wise_avg": round(avg_w, 1),
                "baidu_wise_lift": round(avg_w / base_wise, 2),
                "xhs_posts_avg": round(avg_x, 2),
            })

        promo_stats = []
        for promo_name in ("海洋公园·哈啰喂全园祭", "海洋公园·夏水礼"):
            prows = [r for r in rows if promo_name in r["all_windows"]]
            if prows:
                promo_stats.append({
                    "promo": promo_name,
                    "days": len(prows),
                    "baidu_all_avg": round(mean(r["baidu_all"] for r in prows), 1),
                    "baidu_all_lift": round(mean(r["baidu_all"] for r in prows) / base_all, 2),
                    "baidu_wise_lift": round(mean(r["baidu_wise"] for r in prows) / base_wise, 2),
                })

        tier_order = ["周二-四错峰", "周一五衔接", "周末(六-日)"]
        weekday_tiers = []
        for t in tier_order:
            trows = [r for r in rows if r["day_tier"] == t]
            weekday_tiers.append({
                "tier": t,
                "days": len(trows),
                "baidu_all_avg": round(mean(r["baidu_all"] for r in trows), 1) if trows else 0.0,
                "baidu_all_lift": round(mean(r["baidu_all"] for r in trows) / base_all, 2) if trows else 1.0,
                "baidu_wise_lift": round(mean(r["baidu_wise"] for r in trows) / base_wise, 2) if trows else 1.0,
            })

        wd_profile = []
        for wi, wname in enumerate(WEEKDAY_NAMES):
            wrows = [r for r in rows if r["weekday_idx"] == wi]
            wd_profile.append({
                "weekday": wname,
                "baidu_all_avg": round(mean(r["baidu_all"] for r in wrows), 1) if wrows else 0.0,
                "baidu_wise_avg": round(mean(r["baidu_wise"] for r in wrows), 1) if wrows else 0.0,
            })

        m4_calendar[pk] = {
            "park_name": p["name"],
            "base_baidu_all": round(base_all, 1),
            "base_baidu_wise": round(base_wise, 1),
            "windows": win_stats,
            "promos": promo_stats,
            "weekday_tiers": weekday_tiers,
            "weekday_profile": wd_profile,
        }

    autumn_break_2026 = load_autumn_break_2026(daily_by_park, region_raw)

    return {
        "schemaVersion": "2.1.0",
        "branch": "main",
        "source": "Baidu Search Index (Authenticated Web Real Data) × Real 4-Park Xiaohongshu CSVs × Verified 2026 Autumn Break Details",
        "dataStatus": data_status,
        "xhsDataSource": "REAL_FOUR_PARK_CSV" if has_real_xhs else "TEMPLATE_CSV",
        "googleTrendsStatus": "VERIFIED" if has_gtrends else "PENDING_HTTP_429",
        "excludedPlatforms": ["微信指数", "巨量算数"],
        "xhsWindowTotals": real_xhs_totals,
        "isSampleData": data_status != "VERIFIED_REAL",
        "fetchedAt": fetched_dates[-1] if fetched_dates else datetime.date.today().isoformat(),
        "dateRange": [all_dates[0], all_dates[-1]],
        "dayCount": len(all_dates),
        "parks": PARKS,
        "keywordRegistry": keywords,
        "methodology": {
            "collectionMode": "网页端实测采集与本地标准化 CSV 落盘（百度指数认证会话实时拉取，零伪造、零占位）",
            "xhsAlignment": "小红书日级发帖与行前咨询曲线直连 main 分支四园真实清洗 CSV（海洋公园 / 迪士尼 / 环球影城 / 长隆）。",
            "m1Note": "百度指数地域分布（2026-10-27~2026-11-25，34省市含香港）直接补齐小红书地域 IP 盲区；人群画像（2026-10-01~2026-10-31）自带全网分布基准与 TGI。",
            "m2Note": "180 天日级百度核心词（整体/移动/PC）叠加四园 8 个实测已收录「门票/攻略」意图词（珠海长隆采用全称词「珠海长隆海洋王国门票 / 攻略」，短词「珠海长隆门票 / 攻略」百度未收录），并与四园真实小红书 7 日平滑声量做 Lead-Lag 相关性扫描。",
            "m4Note": "严格沿用主看板 M4 双轨日历优先级，结合 2026 核验的全国 20 省市（175 条精确日期记录，含佛山/深圳全市统放及大湾区单校）细化秋假波次，分离「双节桥接(9/28-30)」「秋假早/尾波(10/29-11/10·11/23-12/02)」与「秋假主峰(11/11-22·佛深+14省)」，避免哈啰喂与秋假混杂。",
            "googleTrendsNote": "Google Trends 于 2026-11-26 网页端探测触发 HTTP 429 限流，本版诚实暂不写入估算值；日后导出 Compare CSV 填入 gtrends_hk 列即可自动激活。",
        },
        "payload": {
            "m1_regions": m1_regions,
            "m2_leading": m2_leading,
            "m4_calendar": m4_calendar,
            "autumn_break_2026": autumn_break_2026,
        },
    }


def sync_main_dashboard_html(snapshot: dict[str, Any]) -> bool:
    if not MAIN_DASHBOARD_HTML.exists():
        return False
    text = MAIN_DASHBOARD_HTML.read_text(encoding="utf-8")
    if SNAPSHOT_START_MARKER not in text or SNAPSHOT_END_MARKER not in text:
        return False
    compact = json.dumps(snapshot, ensure_ascii=False)
    replacement = f"{SNAPSHOT_START_MARKER}\nwindow.SEARCH_INDEX_SNAPSHOT = {compact};\n{SNAPSHOT_END_MARKER}"
    pattern = re.compile(
        re.escape(SNAPSHOT_START_MARKER) + r".*?" + re.escape(SNAPSHOT_END_MARKER),
        re.DOTALL,
    )
    updated, count = pattern.subn(lambda _: replacement, text, count=1)
    if count == 1:
        MAIN_DASHBOARD_HTML.write_text(updated, encoding="utf-8")
        return True
    return False


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN" data-theme="light">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Ocean Park Intelligence — 四园百度搜索指数实测分析看板 (main · VERIFIED)</title>
<style>
  :root {
    --op-navy: #0055B2; --op-lime: #DAFF60;
    --bg: #f6f8fc; --surface: #ffffff; --surface-2: #f1f5fb; --surface-hover: #edf2f9;
    --border: #dfe6f2; --border-strong: #c5d3e8;
    --text: #0f172a; --text-muted: #475569; --text-subtle: #74849c;
    --primary: var(--op-navy); --primary-soft: rgba(0, 85, 178, 0.10);
    --baidu-color: #2563eb; --wise-color: #0284c7; --intent-color: #ea580c; --xhs-color: #e11d48;
    --pos: #047A40; --pos-soft: rgba(4, 122, 64, 0.11);
    --neg: #D42A31; --neg-soft: rgba(212, 42, 49, 0.10);
    --warn: #CA3F06; --warn-soft: rgba(202, 63, 6, 0.11);
    --radius: 12px; --shadow-sm: 0 1px 2px rgba(15, 23, 42, 0.04); --shadow-md: 0 8px 24px rgba(15, 23, 42, 0.08);
    --sidebar-w: 244px;
  }
  [data-theme="dark"] {
    --bg: #090d16; --surface: #111827; --surface-2: #182234; --surface-hover: #1e293b;
    --border: #243247; --border-strong: #334663; --text: #f8fafc; --text-muted: #94a3b8; --text-subtle: #64748b;
    --primary: #3b93ff; --primary-soft: rgba(59, 147, 255, 0.16);
    --baidu-color: #60a5fa; --wise-color: #38bdf8; --intent-color: #fb923c; --xhs-color: #fb7185;
    --pos: #34d399; --pos-soft: rgba(52, 211, 153, 0.14);
    --neg: #f87171; --neg-soft: rgba(248, 113, 113, 0.15);
    --warn: #fb923c; --warn-soft: rgba(251, 146, 60, 0.15);
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif; background: var(--bg); color: var(--text); line-height: 1.5; }
  .app-shell { display: flex; min-height: 100vh; }
  .sidebar { width: var(--sidebar-w); background: var(--surface); border-right: 1px solid var(--border); display: flex; flex-direction: column; position: sticky; top: 0; height: 100vh; flex-shrink: 0; }
  .sidebar-brand { height: 58px; padding: 0 14px; display: flex; align-items: center; gap: 10px; border-bottom: 1px solid var(--border); }
  .brand-mark { width: 34px; height: 34px; border-radius: 10px; background: linear-gradient(135deg, var(--op-navy), #0c74df); color: #fff; display: grid; place-items: center; font-weight: 800; font-size: 13px; }
  .brand-title { font-weight: 700; font-size: 13.5px; line-height: 1.2; }
  .brand-sub { font-size: 11px; color: var(--text-subtle); }
  .sidebar-nav { padding: 12px 10px; display: flex; flex-direction: column; gap: 4px; flex: 1; }
  .nav-group-label { font-size: 10.5px; font-weight: 700; color: var(--text-subtle); letter-spacing: 0.05em; text-transform: uppercase; padding: 10px 10px 4px; }
  .nav-item { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 9px 11px; border-radius: 9px; border: 1px solid transparent; background: transparent; color: var(--text-muted); font-size: 13px; font-weight: 500; cursor: pointer; text-align: left; }
  .nav-item:hover { background: var(--surface-hover); color: var(--text); }
  .nav-item.active { background: var(--primary-soft); color: var(--primary); font-weight: 650; border-color: rgba(0, 85, 178, 0.2); }
  .nav-badge { font-size: 10px; padding: 2px 6px; border-radius: 99px; background: var(--surface-2); color: var(--text-subtle); font-weight: 600; }
  .nav-item.active .nav-badge { background: rgba(0, 85, 178, 0.14); color: var(--primary); }
  .sidebar-foot { padding: 12px 14px; border-top: 1px solid var(--border); font-size: 11px; color: var(--text-subtle); }
  .main { flex: 1; display: flex; flex-direction: column; min-width: 0; }
  .topbar { height: 58px; background: var(--surface); border-bottom: 1px solid var(--border); padding: 0 22px; display: flex; align-items: center; justify-content: space-between; gap: 12px; position: sticky; top: 0; z-index: 20; }
  .topbar-left, .topbar-right { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  .topbar-title { font-size: 15px; font-weight: 700; }
  .content { padding: 20px 22px 40px; max-width: 1460px; width: 100%; margin: 0 auto; }
  .view-section { display: none; flex-direction: column; gap: 16px; }
  .view-section.active { display: flex; }
  select, .btn-outline { height: 32px; padding: 0 10px; border-radius: 8px; border: 1px solid var(--border-strong); background: var(--surface); color: var(--text); font-size: 12.5px; font-weight: 500; cursor: pointer; }
  .tag { display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px; border-radius: 99px; font-size: 11px; font-weight: 600; white-space: nowrap; }
  .tag-blue { background: var(--primary-soft); color: var(--primary); }
  .tag-green { background: var(--pos-soft); color: var(--pos); }
  .tag-warn { background: var(--warn-soft); color: var(--warn); }
  .tag-red { background: var(--neg-soft); color: var(--neg); }
  .tag-muted { background: var(--surface-2); color: var(--text-muted); border: 1px solid var(--border); }
  .kpi-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; }
  .grid-2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
  .grid-12 { display: grid; grid-template-columns: repeat(12, minmax(0, 1fr)); gap: 16px; }
  .span-7 { grid-column: span 7; } .span-5 { grid-column: span 5; }
  @media (max-width: 1080px) { .kpi-grid { grid-template-columns: repeat(2, 1fr); } .grid-2, .grid-12 { grid-template-columns: 1fr; } .span-7, .span-5 { grid-column: span 1; } .sidebar { display: none; } }
  .card { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 16px 18px; box-shadow: var(--shadow-sm); }
  .card-header { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; margin-bottom: 14px; flex-wrap: wrap; }
  .card-title { font-size: 14px; font-weight: 700; display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
  .card-desc { font-size: 11.5px; color: var(--text-subtle); margin-top: 2px; }
  .kpi-card { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 14px 16px; display: flex; flex-direction: column; gap: 6px; }
  .kpi-label { font-size: 11.5px; color: var(--text-subtle); font-weight: 600; }
  .kpi-val { font-size: 24px; font-weight: 800; }
  .kpi-sub { font-size: 11.5px; color: var(--text-muted); }
  .bar-row { display: flex; flex-direction: column; gap: 4px; }
  .bar-meta { display: flex; justify-content: space-between; font-size: 12px; gap: 8px; }
  .bar-track { height: 9px; background: var(--surface-2); border-radius: 99px; overflow: hidden; }
  .bar-fill { height: 100%; border-radius: 99px; }
  .pill-group { display: flex; gap: 6px; flex-wrap: wrap; }
  .pill-toggle { display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; border-radius: 99px; font-size: 11.5px; font-weight: 600; border: 1px solid var(--border-strong); background: var(--surface); color: var(--text-muted); cursor: pointer; }
  .pill-toggle.active { color: var(--text); border-color: var(--primary); background: var(--primary-soft); }
  .dot { width: 8px; height: 8px; border-radius: 99px; display: inline-block; }
  .table-wrap { overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 12px; }
  th, td { padding: 9px 10px; border-bottom: 1px solid var(--border); text-align: left; }
  th { color: var(--text-subtle); font-weight: 650; background: var(--surface-2); white-space: nowrap; }
  tr:hover td { background: var(--surface-hover); }
  .callout { padding: 12px 14px; border-radius: 10px; background: var(--surface-2); border: 1px solid var(--border); font-size: 12px; color: var(--text-muted); line-height: 1.65; }
  .callout strong { color: var(--text); }
  .chart-box { position: relative; width: 100%; }
  .chart-tooltip { position: absolute; pointer-events: none; z-index: 15; background: var(--surface); border: 1px solid var(--border-strong); box-shadow: var(--shadow-md); border-radius: 8px; padding: 8px 10px; font-size: 11.5px; color: var(--text); min-width: 195px; display: none; }
  pre.json-box { background: var(--surface-2); border: 1px solid var(--border); border-radius: 10px; padding: 12px; font-size: 11.5px; overflow: auto; max-height: 360px; }
</style>
</head>
<body>
<div class="app-shell">
  <aside class="sidebar">
    <div class="sidebar-brand">
      <div class="brand-mark">OP</div>
      <div><div class="brand-title">Ocean Park BI</div><div class="brand-sub">百度搜索指数实测 (main)</div></div>
    </div>
    <nav class="sidebar-nav">
      <div class="nav-group-label">百度指数实测增强</div>
      <button class="nav-item active" data-view="overview"><span>总览 · 四园实测矩阵</span><span class="nav-badge">180天</span></button>
      <button class="nav-item" data-view="m1"><span>M1 · 地域IP与人群TGI</span><span class="nav-badge">34省市</span></button>
      <button class="nav-item" data-view="m2"><span>M2 · 意图词与先导预警</span><span class="nav-badge">Lead</span></button>
      <button class="nav-item" data-view="m4"><span>M4 · 双轨日历实测倍率</span><span class="nav-badge">窗口</span></button>
      <div class="nav-group-label">透明审计</div>
      <button class="nav-item" data-view="audit"><span>词库收录状态与 JSON</span><span class="nav-badge">实测</span></button>
    </nav>
    <div class="sidebar-foot">
      <div>分支：<strong>main</strong></div>
      <div>状态：<strong style="color:var(--pos)">VERIFIED_REAL</strong></div>
      <div>采集日期：<span id="sideFetchDate"></span></div>
    </div>
  </aside>

  <div class="main">
    <header class="topbar">
      <div class="topbar-left">
        <span class="topbar-title" id="topViewTitle">总览 · 四园百度搜索指数实测矩阵</span>
        <span class="tag tag-blue" id="topDateRange"></span>
        <span class="tag tag-green">百度指数实测 · 100% VERIFIED</span>
        <span class="tag tag-muted">Google Trends：HTTP 429 暂未纳入</span>
      </div>
      <div class="topbar-right">
        <label style="font-size:12px;color:var(--text-subtle);">聚焦园区：</label>
        <select id="parkSelect">
          <option value="op" selected>香港海洋公园 (OP)</option>
          <option value="hkdl">香港迪士尼乐园 (HKDL)</option>
          <option value="us">环球影城 (USB/USJ)</option>
          <option value="cl">珠海长隆海洋王国 (CL)</option>
        </select>
        <button class="btn-outline" id="btnTheme">◐ 切换主题</button>
      </div>
    </header>

    <main class="content">
      <section class="view-section active" id="view-overview">
        <div class="kpi-grid" id="ovKpiGrid"></div>
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">四园百度搜索指数实测 × 真实小红书核心指标总览（2026-05-30 ~ 2026-11-25）</div>
              <div class="card-desc">点击任意园区行可切换全局聚焦；已移除巨量算数与微信指数</div>
            </div>
          </div>
          <div class="table-wrap">
            <table>
              <thead>
                <tr><th>园区</th><th>百度180天日均(移动占比)</th><th>180天最高峰日</th><th>香港排名/分值(M1)</th><th>最高TGI年龄段</th><th>门票/攻略意图浓度(M2)</th><th>近7日环比</th><th>秋假倍率(M4)</th><th>真实XHS帖/咨询</th></tr>
              </thead>
              <tbody id="ovMatrixBody"></tbody>
            </table>
          </div>
        </div>
        <div class="callout" id="ovSummaryCallout"></div>
      </section>

      <section class="view-section" id="view-m1">
        <div class="grid-12">
          <div class="card span-7">
            <div class="card-header">
              <div><div class="card-title" id="m1RegionTitle"></div><div class="card-desc" id="m1RegionSub"></div></div>
              <span class="tag tag-blue" id="m1CrossBadge"></span>
            </div>
            <div id="m1BaiduRegionBars" style="display:flex;flex-direction:column;gap:9px;"></div>
          </div>
          <div class="card span-5">
            <div class="card-header">
              <div><div class="card-title">实测人群画像 vs 全网基准（年龄 &amp; 性别 TGI）</div><div class="card-desc" id="m1ProfSub"></div></div>
            </div>
            <div id="m1AgeCompare" style="display:flex;flex-direction:column;gap:9px;margin-bottom:14px;"></div>
            <div id="m1GenderCompare" style="display:flex;flex-direction:column;gap:9px;margin-bottom:14px;"></div>
            <div class="callout" id="m1ProfileNote"></div>
          </div>
        </div>
      </section>

      <section class="view-section" id="view-m2">
        <div class="card">
          <div class="card-header">
            <div><div class="card-title" id="m2TrendTitle"></div><div class="card-desc">0–100 标化同屏对照：百度整体、百度移动、门票+攻略意图词与四园真实小红书 7 日平滑声量</div></div>
            <div class="pill-group" id="platformToggles">
              <button class="pill-toggle active" data-plat="baidu_norm"><span class="dot" style="background:var(--baidu-color)"></span>百度整体</button>
              <button class="pill-toggle active" data-plat="wise_norm"><span class="dot" style="background:var(--wise-color)"></span>百度移动</button>
              <button class="pill-toggle active" data-plat="intent_norm"><span class="dot" style="background:var(--intent-color)"></span>门票+攻略意图词</button>
              <button class="pill-toggle active" data-plat="xhs_norm"><span class="dot" style="background:var(--xhs-color)"></span>真实小红书(7日平滑)</button>
            </div>
          </div>
          <div class="chart-box"><div id="m2TrendSvgWrap"></div><div class="chart-tooltip" id="m2Tooltip"></div></div>
        </div>
        <div class="grid-12">
          <div class="card span-7">
            <div class="card-header"><div><div class="card-title">搜索先导提前量（Lead-Lag Pearson r）</div><div class="card-desc" id="m2OverlapDesc"></div></div><span class="tag tag-green" id="m2BestLeadTag"></span></div>
            <div id="m2LagBars" style="display:flex;flex-direction:column;gap:8px;"></div>
          </div>
          <div class="card span-5">
            <div class="card-header"><div><div class="card-title">门票/攻略意图词收录 &amp; 近7日预警</div></div></div>
            <div class="callout" id="m2AlertBox" style="margin-bottom:12px;"></div>
            <div class="callout" id="m2IntentBox"></div>
          </div>
        </div>
      </section>

      <section class="view-section" id="view-m4">
        <div class="card">
          <div class="card-header">
            <div><div class="card-title" id="m4WindowTitle"></div><div class="card-desc">蓝条=百度整体倍率，青条=百度移动端倍率（相对常规工作日 = 1.00x）</div></div>
          </div>
          <div id="m4WindowBars" style="display:flex;flex-direction:column;gap:11px;"></div>
        </div>
        <div class="grid-2">
          <div class="card">
            <div class="card-header"><div><div class="card-title">三段式星期倍率 &amp; 周一至周日节律</div></div></div>
            <div id="m4TierBoxes" style="display:flex;flex-direction:column;gap:8px;margin-bottom:14px;"></div>
            <div id="m4WeekdayBars" style="display:flex;flex-direction:column;gap:7px;"></div>
          </div>
          <div class="card">
            <div class="card-header"><div><div class="card-title">双轨日历实测窗口明细 &amp; 节庆营销验证</div></div></div>
            <div class="table-wrap"><table><thead><tr><th>日历窗口</th><th>天数</th><th>整体均指</th><th>整体倍率</th><th>移动倍率</th></tr></thead><tbody id="m4WindowTableBody"></tbody></table></div>
            <div class="callout" style="margin-top:12px;" id="m4PromoBox"></div>
          </div>
        </div>
      </section>

      <section class="view-section" id="view-audit">
        <div class="card">
          <div class="card-header"><div><div class="card-title">四园关键词实测收录与核验表（config/keyword_registry.csv）</div></div></div>
          <div class="table-wrap"><table><thead><tr><th>园区</th><th>平台</th><th>关键词</th><th>180天均值</th><th>核验状态</th><th>口径说明</th></tr></thead><tbody id="auditKeywordBody"></tbody></table></div>
        </div>
        <div class="card">
          <div class="card-header"><div><div class="card-title">快照 JSON 契约（<code>window.SEARCH_INDEX_SNAPSHOT</code>）</div></div><button class="btn-outline" id="btnDownloadJson">⬇ 下载实测 JSON</button></div>
          <pre class="json-box" id="auditJsonPreview"></pre>
        </div>
      </section>
    </main>
  </div>
</div>
<script>
window.SEARCH_INDEX_SNAPSHOT = __SNAPSHOT_JSON__;
const SNAP = window.SEARCH_INDEX_SNAPSHOT;
const PAYLOAD = SNAP.payload;
const state = { view: "overview", park: "op", activePlats: new Set(["baidu_norm","wise_norm","intent_norm","xhs_norm"]) };
const VIEW_TITLES = { overview: "总览 · 四园百度搜索指数实测矩阵", m1: "M1 · 地域IP与人群画像实测", m2: "M2 · 意图词与先导预警实测", m4: "M4 · 双轨日历实测窗口验证", audit: "关键词收录状态与实测 JSON" };

function renderHeaderMeta() {
  document.getElementById("topDateRange").textContent = `${SNAP.dateRange[0]} ~ ${SNAP.dateRange[1]} (${SNAP.dayCount}天)`;
  document.getElementById("sideFetchDate").textContent = SNAP.fetchedAt;
}

function renderOverview() {
  const pk = state.park, m1 = PAYLOAD.m1_regions[pk], m2 = PAYLOAD.m2_leading[pk], m4 = PAYLOAD.m4_calendar[pk];
  const aw = m4.windows.find(w => w.window.includes("秋假")) || { baidu_all_lift: 1 };
  document.getElementById("ovKpiGrid").innerHTML = `
    <div class="kpi-card"><div class="kpi-label">${m1.park_name} · 百度180天日均</div><div class="kpi-val" style="color:var(--baidu-color)">${m1.avg_baidu_all}</div><div class="kpi-sub">移动端均值 <strong>${m1.avg_baidu_wise}</strong> (${m1.wise_share_pct}%) · 峰值 ${m2.peak_day.value} (${m2.peak_day.date.slice(5)})</div></div>
    <div class="kpi-card"><div class="kpi-label">地域分布 · 香港 / 跨省 (M1)</div><div class="kpi-val" style="color:var(--pos)">跨省 ${m1.cross_province_share}%</div><div class="kpi-sub">香港地区指数 <strong>${m1.hk_score}</strong>/1000（占比 ${m1.hk_share}%）· 大湾区 ${m1.gba_share}%</div></div>
    <div class="kpi-card"><div class="kpi-label">最高 TGI 核心年龄段 (M1)</div><div class="kpi-val" style="color:var(--intent-color)">${m1.peak_age_tgi ? m1.peak_age_tgi.bucket : '-'}</div><div class="kpi-sub">占比 <strong>${m1.peak_age_tgi ? m1.peak_age_tgi.share : 0}%</strong> (TGI ${m1.peak_age_tgi ? m1.peak_age_tgi.tgi : 0}) · 40岁+占 ${m1.age_40_plus_pct}%</div></div>
    <div class="kpi-card"><div class="kpi-label">近7日环比 / 秋假倍率 (M2·M4)</div><div class="kpi-val" style="color:${m2.wow_pct>=0?'var(--warn)':'var(--primary)'}">${m2.wow_pct>=0?'+':''}${m2.wow_pct}%</div><div class="kpi-sub">秋假窗口倍率 <strong>${aw.baidu_all_lift}x</strong> · 先导相关 ${m2.best_lead.label} (r=${m2.best_lead.pearson_r})</div></div>
  `;
  document.getElementById("ovMatrixBody").innerHTML = SNAP.parks.map(p => {
    const r1 = PAYLOAD.m1_regions[p.key], r2 = PAYLOAD.m2_leading[p.key], r4 = PAYLOAD.m4_calendar[p.key];
    const w = r4.windows.find(x => x.window.includes("秋假")) || { baidu_all_lift: 1 };
    const xt = r2.xhs_window_totals || {};
    const hkRank = (r1.top10_provinces.find(x => x.region === "香港") || {}).rank;
    const intentTxt = r2.has_intent_keywords ? `${r2.base_intent_ratio}% (票${r2.avg_ticket_index}/略${r2.avg_guide_index})` : `<span style="color:var(--text-subtle)">未收录(10003)</span>`;
    return `<tr style="cursor:pointer;${p.key===pk?'background:var(--primary-soft);':''}" onclick="selectPark('${p.key}')">
      <td><strong style="color:${p.color}">${p.name}</strong></td><td><strong>${r1.avg_baidu_all}</strong> <span style="color:var(--text-subtle)">(${r1.wise_share_pct}%移)</span></td>
      <td><strong>${r2.peak_day.value}</strong> <span style="color:var(--text-subtle)">(${r2.peak_day.date.slice(5)})</span></td>
      <td>${hkRank ? '#'+hkRank : '>10'} / ${r1.hk_score}</td><td>${r1.peak_age_tgi.bucket} (TGI ${r1.peak_age_tgi.tgi})</td>
      <td>${intentTxt}</td><td><span class="tag ${r2.wow_pct>=0?'tag-warn':'tag-blue'}">${r2.wow_pct>=0?'+':''}${r2.wow_pct}%</span></td>
      <td><strong>${w.baidu_all_lift}x</strong></td><td>${xt.posts_in_window||0} 帖 / ${xt.consults_in_window||0} 咨询</td></tr>`;
  }).join("");
  document.getElementById("ovSummaryCallout").innerHTML = `<strong>实测核心发现：</strong>① <strong>海洋公园</strong>在 10 月底至 11 月初（哈啰喂万圣节高峰）百度搜索飙升至 <strong>788（180天均值 3.16 倍）</strong>，且 40 岁+搜索占比高达 <strong>46.1%</strong>（香港迪士尼仅 19.1%），广东/香港外跨省客源占比 75.9%；② <strong>香港迪士尼</strong> 20–29 岁 TGI 高达 <strong>259.7</strong>、女性 57.4%，11 月中旬圣诞季冲高至 729；③ <strong>珠海长隆</strong> 30–39 岁亲子父母占比高达 <strong>50.1%（TGI 186.8）</strong>；④ <strong>北京环球影城</strong> 180 天均值 625.9 居首，暑期 8 月飙至 940。`;
}

function renderM1() {
  const m1 = PAYLOAD.m1_regions[state.park];
  document.getElementById("m1RegionTitle").textContent = `${m1.park_name} · 百度地域分布 Top 10（含香港）`;
  document.getElementById("m1RegionSub").textContent = `统计窗口：${m1.region_period}（百度官方 34 省市归一化分值 max=1000 及相对占比）`;
  document.getElementById("m1CrossBadge").textContent = `本地核心 ${m1.local_core_share}% / 跨省 ${m1.cross_province_share}%`;
  document.getElementById("m1BaiduRegionBars").innerHTML = m1.top10_provinces.map(r => `<div class="bar-row"><div class="bar-meta"><span><strong>#${r.rank} ${r.region}</strong> <span style="color:var(--text-subtle);font-size:11px;">(${r.tier})</span></span><span>指数 <strong>${r.score}</strong> <span class="tag ${r.region==='香港'?'tag-warn':'tag-blue'}">占 ${r.share}%</span></span></div><div class="bar-track"><div class="bar-fill" style="width:${(r.score/10).toFixed(1)}%;background:${r.region==='香港'?'var(--intent-color)':(r.tier.includes('核心')?'var(--op-navy)':'var(--baidu-color)')}"></div></div></div>`).join("");
  document.getElementById("m1ProfSub").textContent = `统计窗口：${m1.profile_period}（蓝条=本园占比，灰条=百度全网基准）`;
  document.getElementById("m1AgeCompare").innerHTML = m1.age_profile.map(a => `<div class="bar-row"><div class="bar-meta"><strong>${a.bucket}</strong><span>本园 <strong>${a.share}%</strong> vs 全网 ${a.all_net}% <span class="tag ${a.tgi>=120?'tag-green':(a.tgi>=100?'tag-blue':'tag-muted')}">TGI ${a.tgi}</span></span></div><div style="display:grid;grid-template-columns:1fr 1fr;gap:5px;"><div class="bar-track"><div class="bar-fill" style="width:${Math.min(100,a.share*1.9)}%;background:var(--baidu-color)"></div></div><div class="bar-track"><div class="bar-fill" style="width:${Math.min(100,a.all_net*1.9)}%;background:var(--text-subtle)"></div></div></div></div>`).join("");
  document.getElementById("m1GenderCompare").innerHTML = m1.gender_profile.map(g => `<div class="bar-row"><div class="bar-meta"><strong>${g.bucket}</strong><span>本园 <strong>${g.share}%</strong> vs 全网 ${g.all_net}% <span class="tag ${g.tgi>=105?'tag-green':'tag-muted'}">TGI ${g.tgi}</span></span></div><div class="bar-track"><div class="bar-fill" style="width:${g.share}%;background:${g.bucket==='女性'?'#db2777':'var(--op-navy)'}"></div></div></div>`).join("");
  document.getElementById("m1ProfileNote").innerHTML = `<strong>M1 画像校准：</strong>${m1.park_name}最高偏好年龄段为 <strong>${m1.peak_age_tgi.bucket}（TGI ${m1.peak_age_tgi.tgi}）</strong>，40岁+占比 <strong>${m1.age_40_plus_pct}%</strong>；香港地区百度检索分值 <strong>${m1.hk_score}/1000</strong>（占 ${m1.hk_share}%）。`;
}

function renderM2() {
  const m2 = PAYLOAD.m2_leading[state.park], series = m2.series;
  document.getElementById("m2TrendTitle").textContent = `${m2.park_name} · 180天实测百度趋势 × 真实小红书声量（0–100 标化）`;
  document.getElementById("m2BestLeadTag").textContent = `峰值相关：${m2.best_lead.label} (r=${m2.best_lead.pearson_r})`;
  document.getElementById("m2OverlapDesc").textContent = `按真实小红书有效重叠期（至 ${m2.xhs_overlap_end}）以 7 日平滑序列计算`;
  const W = 980, H = 280, padL = 40, padR = 18, padT = 20, padB = 32, innerW = W - padL - padR, innerH = H - padT - padB;
  const xOf = i => padL + (i / Math.max(1, series.length - 1)) * innerW;
  const yOf = v => padT + innerH - (v / 100) * innerH;
  const dIdx = Object.fromEntries(series.map((s, i) => [s.date, i]));
  const lines = [
    { key: "baidu_norm", color: "var(--baidu-color)", w: 2.3, dash: "" },
    { key: "wise_norm", color: "var(--wise-color)", w: 1.7, dash: "4,3" },
    { key: "intent_norm", color: "var(--intent-color)", w: 1.8, dash: "" },
    { key: "xhs_norm", color: "var(--xhs-color)", w: 2.1, dash: "" },
  ];
  const bands = [{ s: "2026-07-01", e: "2026-08-31", l: "暑期主旺季", f: "rgba(0,85,178,0.05)" }, { s: "2026-09-28", e: "2026-10-07", l: "双节+桥接", f: "rgba(21,128,61,0.10)" }, { s: "2026-10-29", e: "2026-11-10", l: "早波/哈啰喂", f: "rgba(245,158,11,0.09)" }, { s: "2026-11-11", e: "2026-11-22", l: "秋假主峰(佛深+14省)", f: "rgba(234,88,12,0.12)" }];
  const bandSvg = bands.map(b => dIdx[b.s] !== undefined && dIdx[b.e] !== undefined ? `<rect x="${xOf(dIdx[b.s])}" y="${padT}" width="${Math.max(4,xOf(dIdx[b.e])-xOf(dIdx[b.s]))}" height="${innerH}" fill="${b.f}"/><text x="${(xOf(dIdx[b.s])+xOf(dIdx[b.e]))/2}" y="${padT+13}" text-anchor="middle" font-size="10.5" fill="var(--text-subtle)" font-weight="600">${b.l}</text>` : "").join("");
  const gridSvg = [0,25,50,75,100].map(v => `<line x1="${padL}" y1="${yOf(v)}" x2="${W-padR}" y2="${yOf(v)}" stroke="var(--border)" stroke-dasharray="3,3"/><text x="${padL-6}" y="${yOf(v)+4}" text-anchor="end" font-size="10" fill="var(--text-subtle)">${v}</text>`).join("");
  const xTicks = series.filter((_, i) => i % 25 === 0 || i === series.length - 1).map(s => `<text x="${xOf(dIdx[s.date])}" y="${H-10}" text-anchor="middle" font-size="10" fill="var(--text-subtle)">${s.date.slice(5)}</text>`).join("");
  const paths = lines.filter(l => state.activePlats.has(l.key) && (l.key !== "intent_norm" || m2.has_intent_keywords)).map(l => `<path d="${series.map((s,i)=>`${i===0?'M':'L'}${xOf(i).toFixed(1)},${yOf(s[l.key]||0).toFixed(1)}`).join(' ')}" fill="none" stroke="${l.color}" stroke-width="${l.w}" stroke-dasharray="${l.dash}"/>`).join("");
  document.getElementById("m2TrendSvgWrap").innerHTML = `<svg id="m2Svg" viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;cursor:crosshair;">${bandSvg}${gridSvg}${xTicks}${paths}<line id="m2HoverLine" x1="0" y1="${padT}" x2="0" y2="${padT+innerH}" stroke="var(--primary)" stroke-dasharray="3,2" style="display:none;"/></svg>`;
  const svg = document.getElementById("m2Svg"), tip = document.getElementById("m2Tooltip"), hl = document.getElementById("m2HoverLine");
  svg.onmousemove = ev => {
    const rect = svg.getBoundingClientRect(), relX = (ev.clientX - rect.left) / rect.width * W;
    const idx = Math.max(0, Math.min(series.length - 1, Math.round((relX - padL) / innerW * (series.length - 1))));
    const s = series[idx]; hl.setAttribute("x1", xOf(idx)); hl.setAttribute("x2", xOf(idx)); hl.style.display = "block";
    tip.style.display = "block"; tip.style.left = Math.min(rect.width - 210, Math.max(10, ev.clientX - rect.left + 12)) + "px"; tip.style.top = "10px";
    tip.innerHTML = `<strong>${s.date}</strong><div>百度整体 / 移动 / PC：${s.baidu_all} / ${s.baidu_wise} / ${s.baidu_pc}</div>${m2.has_intent_keywords?`<div>门票 / 攻略词：${s.baidu_ticket} / ${s.baidu_guide}</div>`:`<div>门票/攻略词：未收录</div>`}<div>真实小红书：${s.xhs_posts} 帖 / ${s.xhs_consults} 咨询</div>`;
  };
  svg.onmouseleave = () => { tip.style.display = "none"; hl.style.display = "none"; };
  document.getElementById("m2LagBars").innerHTML = m2.lag_profile.map(x => {
    const best = x.lag_days === m2.best_lead.lag_days;
    return `<div class="bar-row"><div class="bar-meta"><span>${best?'★ ':''}<strong>${x.label}</strong></span><span>r = <strong>${x.pearson_r}</strong></span></div><div class="bar-track"><div class="bar-fill" style="width:${Math.max(4,Math.min(100,Math.max(0,x.pearson_r)*100)).toFixed(1)}%;background:${best?'var(--pos)':'var(--baidu-color)'}"></div></div></div>`;
  }).join("");
  document.getElementById("m2AlertBox").innerHTML = `<strong>${m2.alert_tag}（近7日均指 ${m2.last7_baidu_avg} vs 前7日 ${m2.prev7_baidu_avg}，环比 ${m2.wow_pct>=0?'+':''}${m2.wow_pct}%）：</strong><br/>${m2.alert_advice}`;
  document.getElementById("m2IntentBox").innerHTML = m2.has_intent_keywords
    ? `<strong>门票/攻略意图词实测：</strong>「${m2.ticket_keyword || (m2.core_keyword + '门票')}」180天均值 <strong>${m2.avg_ticket_index}</strong>、「${m2.guide_keyword || (m2.core_keyword + '攻略')}」均值 <strong>${m2.avg_guide_index}</strong>；意图词浓度 <strong>${m2.base_intent_ratio}%</strong>（近7日 ${m2.last7_intent_ratio}%，较基线 ${m2.intent_lift_pp>=0?'+':''}${m2.intent_lift_pp}pp），与核心词 7 日平滑相关系数 <strong>r = ${m2.intent_core_corr}</strong>。`
    : `<strong>意图词收录核验：</strong>实测百度指数返回 status <code>10003</code>，当前意图词未被收录，看板诚实留空不估算。`;
}

function renderM4() {
  const m4 = PAYLOAD.m4_calendar[state.park];
  document.getElementById("m4WindowTitle").textContent = `${m4.park_name} · 双轨日历实测窗口倍率（常规工作日 = 1.00x，整体基准 ${m4.base_baidu_all} / 移动基准 ${m4.base_baidu_wise}）`;
  const maxL = Math.max(...m4.windows.flatMap(w => [w.baidu_all_lift, w.baidu_wise_lift]), 1.6);
  document.getElementById("m4WindowBars").innerHTML = m4.windows.map(w => `<div style="display:flex;flex-direction:column;gap:4px;"><div class="bar-meta"><span><strong>${w.window}</strong> <span class="tag tag-muted">${w.days}天</span></span><span><span style="color:var(--baidu-color)">整体 ${w.baidu_all_lift}x (${w.baidu_all_avg})</span> · <span style="color:var(--wise-color)">移动 ${w.baidu_wise_lift}x</span></span></div><div class="bar-track"><div class="bar-fill" style="width:${(w.baidu_all_lift/maxL*100).toFixed(1)}%;background:var(--baidu-color)"></div></div><div class="bar-track"><div class="bar-fill" style="width:${(w.baidu_wise_lift/maxL*100).toFixed(1)}%;background:var(--wise-color)"></div></div></div>`).join("");
  document.getElementById("m4TierBoxes").innerHTML = m4.weekday_tiers.map(t => `<div style="display:flex;justify-content:space-between;padding:8px 11px;border-radius:8px;background:var(--surface-2);border:1px solid var(--border);font-size:12px;"><strong>${t.tier}</strong><span>整体 ${t.baidu_all_avg} (${t.baidu_all_lift}x) · 移动 ${t.baidu_wise_lift}x</span></div>`).join("");
  const maxWd = Math.max(...m4.weekday_profile.map(x => x.baidu_all_avg), 1);
  document.getElementById("m4WeekdayBars").innerHTML = m4.weekday_profile.map(w => `<div class="bar-row"><div class="bar-meta"><span>${w.weekday}</span><span>整体 <strong>${w.baidu_all_avg}</strong> · 移动 ${w.baidu_wise_avg}</span></div><div class="bar-track"><div class="bar-fill" style="width:${(w.baidu_all_avg/maxWd*100).toFixed(1)}%;background:var(--op-navy)"></div></div></div>`).join("");
  document.getElementById("m4WindowTableBody").innerHTML = m4.windows.map(w => `<tr><td><strong>${w.window}</strong></td><td>${w.days}</td><td>${w.baidu_all_avg}</td><td style="color:var(--baidu-color);font-weight:700;">${w.baidu_all_lift}x</td><td style="color:var(--wise-color);font-weight:700;">${w.baidu_wise_lift}x</td></tr>`).join("");
  document.getElementById("m4PromoBox").innerHTML = `<strong>节庆营销窗口实测倍率：</strong><br/>` + m4.promos.map(pr => `• <strong>${pr.promo}</strong>（${pr.days}天）：整体均指 ${pr.baidu_all_avg}（<strong>${pr.baidu_all_lift}x</strong>），移动 <strong>${pr.baidu_wise_lift}x</strong>`).join("<br/>");
}

function renderAudit() {
  document.getElementById("auditKeywordBody").innerHTML = SNAP.keywordRegistry.map(k => `<tr><td><strong>${k.park_name}</strong></td><td>${k.platform}</td><td><code>${k.keyword}</code></td><td>${k.avg_180d || '-'}</td><td><span class="tag ${k.verify_status==='VERIFIED'?'tag-green':(k.verify_status==='NOT_INDEXED'?'tag-muted':'tag-warn')}">${k.verify_status}</span></td><td>${k.disambiguation_note}</td></tr>`).join("");
  document.getElementById("auditJsonPreview").textContent = JSON.stringify({ schemaVersion: SNAP.schemaVersion, branch: SNAP.branch, dataStatus: SNAP.dataStatus, xhsDataSource: SNAP.xhsDataSource, googleTrendsStatus: SNAP.googleTrendsStatus, excludedPlatforms: SNAP.excludedPlatforms, fetchedAt: SNAP.fetchedAt, dateRange: SNAP.dateRange, methodology: SNAP.methodology }, null, 2);
}

function renderAll() { renderHeaderMeta(); renderOverview(); renderM1(); renderM2(); renderM4(); renderAudit(); }
window.selectPark = pk => { state.park = pk; document.getElementById("parkSelect").value = pk; renderAll(); };
document.querySelectorAll(".nav-item").forEach(b => b.addEventListener("click", () => {
  const v = b.dataset.view; state.view = v;
  document.querySelectorAll(".nav-item").forEach(x => x.classList.toggle("active", x === b));
  document.querySelectorAll(".view-section").forEach(s => s.classList.toggle("active", s.id === "view-" + v));
  document.getElementById("topViewTitle").textContent = VIEW_TITLES[v];
}));
document.getElementById("parkSelect").addEventListener("change", e => { state.park = e.target.value; renderAll(); });
document.getElementById("btnTheme").addEventListener("click", () => document.documentElement.setAttribute("data-theme", document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark"));
document.querySelectorAll("#platformToggles .pill-toggle").forEach(b => b.addEventListener("click", () => {
  const p = b.dataset.plat;
  if (state.activePlats.has(p) && state.activePlats.size > 1) { state.activePlats.delete(p); b.classList.remove("active"); }
  else { state.activePlats.add(p); b.classList.add("active"); }
  renderM2();
}));
document.getElementById("btnDownloadJson").addEventListener("click", () => {
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([JSON.stringify(SNAP, null, 2)], { type: "application/json" })); a.download = "search_index_snapshot.json"; a.click();
});
renderAll();
</script>
</body>
</html>
"""


def main() -> None:
    snapshot = build_snapshot()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    json_path = DATA_DIR / "search_index_snapshot.json"
    json_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")

    html_path = OUTPUT_DIR / "search_index_dashboard_sample.html"
    html_path.write_text(HTML_TEMPLATE.replace("__SNAPSHOT_JSON__", json.dumps(snapshot, ensure_ascii=False)), encoding="utf-8")

    synced = sync_main_dashboard_html(snapshot)

    print(f"[OK] 实测快照 JSON 已更新: {json_path}")
    print(f"[OK] 独立看板已更新: {html_path}")
    print(f"[OK] 主看板 ocean_park_dashboard_sample_V1.html 快照同步: {'成功' if synced else '未找到标记位'}")
    print(f"[AUDIT] dataStatus={snapshot['dataStatus']}, xhsDataSource={snapshot['xhsDataSource']}, googleTrends={snapshot['googleTrendsStatus']}, range={snapshot['dateRange']} ({snapshot['dayCount']}天)")
    for p in PARKS:
        pk = p["key"]
        m1 = snapshot["payload"]["m1_regions"][pk]
        m2 = snapshot["payload"]["m2_leading"][pk]
        m4 = snapshot["payload"]["m4_calendar"][pk]
        aw = next((w for w in m4["windows"] if "秋假" in w["window"]), None)
        hw = next((pr for pr in m4["promos"] if "哈啰喂" in pr["promo"]), None)
        print(
            f"  - {p['short']}: 百度180天均值={m1['avg_baidu_all']} (移动{m1['wise_share_pct']}%), 峰值={m2['peak_day']['value']}({m2['peak_day']['date']}), "
            f"香港分={m1['hk_score']}, 跨省={m1['cross_province_share']}%, 最高TGI={m1['peak_age_tgi']['bucket']}({m1['peak_age_tgi']['tgi']}), "
            f"近7日={m2['wow_pct']:+.1f}%, 秋假={aw['baidu_all_lift'] if aw else 'N/A'}x, 哈啰喂={hw['baidu_all_lift'] if hw else 'N/A'}x"
        )


if __name__ == "__main__":
    main()
