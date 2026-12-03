#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Merge all 20,229 LLM sentiment scores with source records, apply the exact
Module 3 weighting formula (calc_sentiment_weights), export the full scored
CSV, and compute all Module 3 aggregated metrics for the 4-park HTML dashboard.
"""
import csv
import glob
import json
import math
import os
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PIPE_DIR = os.path.join(ROOT, "m3_sentiment_pipeline")
INPUT_JSONL = os.path.join(PIPE_DIR, "all_records_input.jsonl")
BATCH_DIRS = [
    os.path.join(PIPE_DIR, "batches"),
    os.path.join(PIPE_DIR, "batches_v2"),
]

ASPECT_ORDER = [
    ("1. 排队体验与预约效率", "排队体验与预约效率"),
    ("2. 热门项目与演艺体验", "热门项目与演艺体验"),
    ("3. 餐饮/纪念品服务定价", "餐饮/纪念品服务定价"),
    ("4. 游园路线规划", "游园路线规划"),
    ("5. 天气与季节影响", "天气与季节影响"),
]

PARK_KEYS = ["op", "hkdl", "us", "cl"]
PARK_LABELS = {
    "op": "香港海洋公园",
    "hkdl": "香港迪士尼",
    "us": "环球影城",
    "cl": "长隆",
}


def calc_weight(record_type: str, like_count: float, collect_count: float) -> float:
    likes = max(0.0, float(like_count or 0.0))
    collects = max(0.0, float(collect_count or 0.0))
    if record_type == "post":
        return 1.0 + math.log(1.0 + likes) + math.log(1.0 + 1.5 * collects)
    return 1.0 + math.log(1.0 + likes)


def map_score_100(w_avg: float) -> float:
    # A2 confirmed formula: -1 -> 20, 0 -> 60 (redline), +1 -> 100
    return round(60.0 + 40.0 * w_avg, 1)


def round_pct_triple(a: float, b: float, c: float):
    """Round three proportions summing to 1.0 into integers summing strictly to 100."""
    vals = [a * 100.0, b * 100.0, c * 100.0]
    floors = [int(math.floor(v)) for v in vals]
    rem = 100 - sum(floors)
    fracs = sorted(range(3), key=lambda i: vals[i] - floors[i], reverse=True)
    for i in range(rem):
        floors[fracs[i]] += 1
    return floors[0], floors[1], floors[2]


def main():
    # 1. Load all inputs
    inputs = []
    with open(INPUT_JSONL, "r", encoding="utf-8") as fp:
        for line in fp:
            if line.strip():
                inputs.append(json.loads(line))

    # 2. Load all scored items (batches_v2 overrides batches if duplicate)
    scored_map = {}
    for d in BATCH_DIRS:
        if not os.path.isdir(d):
            continue
        for p in sorted(glob.glob(os.path.join(d, "*.json"))):
            try:
                arr = json.load(open(p, "r", encoding="utf-8"))
                if isinstance(arr, list):
                    for obj in arr:
                        if isinstance(obj, dict) and obj.get("id"):
                            scored_map[obj["id"]] = obj
            except Exception as e:
                print("Warn reading", p, e)

    missing = [r["id"] for r in inputs if r["id"] not in scored_map]
    print(f"Total inputs: {len(inputs)} | Scored matched: {len(inputs) - len(missing)} | Missing: {len(missing)}")
    if missing:
        print("First 10 missing:", missing[:10])

    # 3. Join & calculate exact weights (matches pandas calc_sentiment_weights)
    merged = []
    for r in inputs:
        s = scored_map.get(r["id"])
        if not s:
            continue
        base_score = max(-1.0, min(1.0, float(s["base_score"])))
        w = calc_weight(r["record_type"], r["like_count"], r["collect_count"])
        ws = base_score * w
        row = {
            "id": r["id"],
            "raw_id": r["raw_id"],
            "note_id": r["note_id"],
            "park_key": r["park_key"],
            "source_park": r["source_park"],
            "llm_park": s["park"],
            "record_type": r["record_type"],
            "date": r["date"],
            "like_count": r["like_count"],
            "collect_count": r["collect_count"],
            "aspect": s["aspect"],
            "sentiment_label": s["sentiment_label"],
            "sentiment_cn": {"positive": "正面", "neutral": "中性", "negative": "负面"}[s["sentiment_label"]],
            "base_score": round(base_score, 2),
            "confidence": round(float(s["confidence"]), 2),
            "is_off_topic": bool(s["is_off_topic"]),
            "reason": s["reason"],
            "weight": round(w, 6),
            "weighted_score": round(ws, 6),
            "text": r["text"],
        }
        merged.append(row)

    # 4. Write full scored CSV (UTF-8-SIG for Excel compatibility)
    out_csv = os.path.join(PIPE_DIR, "m3_llm_scored_all_20229.csv")
    fieldnames = [
        "id", "raw_id", "note_id", "park_key", "source_park", "llm_park",
        "record_type", "date", "like_count", "collect_count", "aspect",
        "sentiment_label", "sentiment_cn", "base_score", "confidence",
        "is_off_topic", "reason", "weight", "weighted_score", "text"
    ]
    with open(out_csv, "w", encoding="utf-8-sig", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(merged)
    print(f"Wrote full scored CSV: {out_csv} ({len(merged)} rows)")

    # 5. Aggregate per park & aspect (excluding is_off_topic == True)
    summary = {
        "total_records": len(merged),
        "total_on_topic": sum(1 for x in merged if not x["is_off_topic"]),
        "total_off_topic": sum(1 for x in merged if x["is_off_topic"]),
        "parks": {},
        "exp_data": {},
    }

    print("\n" + "=" * 96)
    print("FOUR-PARK MODULE 3 LLM WEIGHTED SENTIMENT SUMMARY (excluding is_off_topic=True)")
    print("=" * 96)

    for pk in PARK_KEYS:
        all_p = [x for x in merged if x["park_key"] == pk and x["record_type"] == "post"]
        all_c = [x for x in merged if x["park_key"] == pk and x["record_type"] == "comment"]
        on_p = [x for x in all_p if not x["is_off_topic"]]
        on_c = [x for x in all_c if not x["is_off_topic"]]

        def agg_group(rows):
            n = len(rows)
            if n == 0:
                return {
                    "n": 0, "w_sum": 0.0, "ws_sum": 0.0, "w_avg": 0.0, "score_100": 60.0,
                    "pos_cnt": 0, "neu_cnt": 0, "neg_cnt": 0,
                    "pos_pct": 0, "neu_pct": 100, "neg_pct": 0,
                    "w_pos_pct": 0, "w_neu_pct": 100, "w_neg_pct": 0,
                    "neg_likes": 0, "avg_conf": 0.0,
                }
            w_sum = sum(x["weight"] for x in rows)
            ws_sum = sum(x["weighted_score"] for x in rows)
            w_avg = ws_sum / w_sum if w_sum > 0 else 0.0
            pos_cnt = sum(1 for x in rows if x["sentiment_label"] == "positive")
            neu_cnt = sum(1 for x in rows if x["sentiment_label"] == "neutral")
            neg_cnt = sum(1 for x in rows if x["sentiment_label"] == "negative")
            w_pos = sum(x["weight"] for x in rows if x["sentiment_label"] == "positive") / w_sum
            w_neu = sum(x["weight"] for x in rows if x["sentiment_label"] == "neutral") / w_sum
            w_neg = sum(x["weight"] for x in rows if x["sentiment_label"] == "negative") / w_sum
            p1, p2, p3 = round_pct_triple(pos_cnt / n, neu_cnt / n, neg_cnt / n)
            wp1, wp2, wp3 = round_pct_triple(w_pos, w_neu, w_neg)
            neg_likes = sum(x["like_count"] for x in rows if x["sentiment_label"] == "negative")
            avg_conf = sum(x["confidence"] for x in rows) / n
            return {
                "n": n,
                "w_sum": round(w_sum, 2),
                "ws_sum": round(ws_sum, 2),
                "w_avg": round(w_avg, 4),
                "score_100": map_score_100(w_avg),
                "pos_cnt": pos_cnt, "neu_cnt": neu_cnt, "neg_cnt": neg_cnt,
                "pos_pct": p1, "neu_pct": p2, "neg_pct": p3,
                "w_pos_pct": wp1, "w_neu_pct": wp2, "w_neg_pct": wp3,
                "neg_likes": neg_likes,
                "avg_conf": round(avg_conf, 3),
            }

        p_all_agg = agg_group(on_p)
        c_all_agg = agg_group(on_c)
        summary["parks"][pk] = {
            "label": PARK_LABELS[pk],
            "posts_total": len(all_p),
            "posts_on_topic": len(on_p),
            "posts_off_topic": len(all_p) - len(on_p),
            "comments_total": len(all_c),
            "comments_on_topic": len(on_c),
            "comments_off_topic": len(all_c) - len(on_c),
            "post_overall": p_all_agg,
            "comment_overall": c_all_agg,
        }

        print(
            f"\n[{pk.upper()}] {PARK_LABELS[pk]} | "
            f"Posts: {len(on_p)}/{len(all_p)} on-topic (off={len(all_p)-len(on_p)}) -> w_avg={p_all_agg['w_avg']:+.3f} ({p_all_agg['score_100']}分) | "
            f"Comments: {len(on_c)}/{len(all_c)} on-topic (off={len(all_c)-len(on_c)}) -> w_avg={c_all_agg['w_avg']:+.3f} ({c_all_agg['score_100']}分)"
        )

        exp_rows = []
        for disp_name, asp_key in ASPECT_ORDER:
            ps = [x for x in on_p if x["aspect"] == asp_key]
            cs = [x for x in on_c if x["aspect"] == asp_key]
            pa = agg_group(ps)
            ca = agg_group(cs)

            # Top positive & negative representative reasons (sorted by |weighted_score|)
            pos_items = sorted(
                [x for x in (ps + cs) if x["sentiment_label"] == "positive" and x["reason"]],
                key=lambda x: x["weighted_score"],
                reverse=True,
            )
            neg_items = sorted(
                [x for x in (ps + cs) if x["sentiment_label"] == "negative" and x["reason"]],
                key=lambda x: x["weighted_score"],
            )
            top_pos_reasons = [f"{x['reason']}({x['record_type'][0]},{x['base_score']:+.2f},L={x['like_count']})" for x in pos_items[:5]]
            top_neg_reasons = [f"{x['reason']}({x['record_type'][0]},{x['base_score']:+.2f},L={x['like_count']})" for x in neg_items[:5]]

            print(
                f"  {disp_name:16s} | "
                f"P(n={pa['n']:3d}): {pa['w_avg']:+.3f} ({pa['score_100']:5.1f}分) [{pa['w_pos_pct']:2d}/{pa['w_neu_pct']:2d}/{pa['w_neg_pct']:2d}%] -> "
                f"C(n={ca['n']:4d}): {ca['w_avg']:+.3f} ({ca['score_100']:5.1f}分) [{ca['w_pos_pct']:2d}/{ca['w_neu_pct']:2d}/{ca['w_neg_pct']:2d}%] | "
                f"neg={ca['neg_cnt']:4d} ({ca['neg_likes']:,}赞) | delta={ca['score_100']-pa['score_100']:+5.1f}"
            )
            exp_rows.append({
                "name": disp_name,
                "aspect_key": asp_key,
                "pN": pa["n"],
                "cN": ca["n"],
                "pPos": pa["w_pos_pct"], "pNeu": pa["w_neu_pct"], "pNeg": pa["w_neg_pct"],
                "cPos": ca["w_pos_pct"], "cNeu": ca["w_neu_pct"], "cNeg": ca["w_neg_pct"],
                "pPosCntPct": pa["pos_pct"], "pNeuCntPct": pa["neu_pct"], "pNegCntPct": pa["neg_pct"],
                "cPosCntPct": ca["pos_pct"], "cNeuCntPct": ca["neu_pct"], "cNegCntPct": ca["neg_pct"],
                "pWScore": round(pa["w_avg"], 3),
                "cWScore": round(ca["w_avg"], 3),
                "pScore": pa["score_100"],
                "cScore": ca["score_100"],
                "negCnt": ca["neg_cnt"],
                "negLikes": ca["neg_likes"],
                "pAvgConf": pa["avg_conf"],
                "cAvgConf": ca["avg_conf"],
                "top_pos_reasons": top_pos_reasons,
                "top_neg_reasons": top_neg_reasons,
            })
        summary["exp_data"][pk] = exp_rows

    # Overall 4-park comment composite
    all_on_c = [x for x in merged if x["record_type"] == "comment" and not x["is_off_topic"]]
    all_c_w_avg = sum(x["weighted_score"] for x in all_on_c) / sum(x["weight"] for x in all_on_c)
    summary["all_parks_comment_w_avg"] = round(all_c_w_avg, 4)
    summary["all_parks_comment_score_100"] = map_score_100(all_c_w_avg)

    # Monthly comment score series (2026-02 to 2026-11) per park for sparklines & CD13!
    months = [f"2026-{m:02d}" for m in range(2, 12)]
    monthly = {}
    for pk in ["all"] + PARK_KEYS:
        series = []
        for ym in months:
            sub = [
                x for x in merged
                if x["record_type"] == "comment"
                and not x["is_off_topic"]
                and (pk == "all" or x["park_key"] == pk)
                and x["date"].startswith(ym)
            ]
            if sub:
                wa = sum(x["weighted_score"] for x in sub) / sum(x["weight"] for x in sub)
                series.append(map_score_100(wa))
            else:
                series.append(None)
        monthly[pk] = series
    summary["monthly_comment_scores_2026"] = monthly

    out_json = os.path.join(PIPE_DIR, "m3_aggregated_summary.json")
    with open(out_json, "w", encoding="utf-8") as fp:
        json.dump(summary, fp, ensure_ascii=False, indent=2)
    print(f"\nAll-park on-topic comment composite: w_avg={all_c_w_avg:+.4f} -> {summary['all_parks_comment_score_100']}分")
    print(f"Saved aggregated summary to {out_json}")


if __name__ == "__main__":
    main()
