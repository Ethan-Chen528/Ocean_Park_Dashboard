#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Idempotently synchronize ocean_park_dashboard.html with Module 3 LLM-scored
and ECB log-interaction-weighted outputs:
  - EXP_DATA (pWScore, cWScore, pN, cN, weighted pos/neu/neg, negCnt, negLikes, voice pills)
  - RAW_POSTS & RAW_COMMENTS (LLM sentiment, aspect, base_score, weight, off-topic flag, reason)
  - Voice Table negative comment counter badge
  - Dynamic corpus totals in Scope Banner & Methodology/Audit Drawer
"""
import csv
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PIPE_DIR = os.path.join(ROOT, "m3_sentiment_pipeline")
HTML_PATH = os.path.join(ROOT, "ocean_park_dashboard.html")
SUMMARY_PATH = os.path.join(PIPE_DIR, "m3_aggregated_summary.json")
SCORED_CSV_PATH = os.path.join(PIPE_DIR, "m3_llm_scored_all_20229.csv")


VOICE_PILLS = {
    "op": {
        "1. 排队体验与预约效率": (
            "生日免票/逆向动线排队少 / 买快证省心",
            "电子票兑换受阻 / 突发安检清场 / 鬼屋排久",
        ),
        "2. 热门项目与演艺体验": (
            "大熊猫双胞胎治愈 / 山海美景出片 / 万圣节氛围",
            "动物表演争议 / 摩天塔曾故障 / 部分旧设施老化",
        ),
        "3. 餐饮/纪念品服务定价": (
            "熊猫周边可爱 / 半价门票羊毛 / 港风老大街",
            "餐饮定价高 / 万圣节鬼屋套票贵 / 过年涨价吐槽",
        ),
        "4. 游园路线规划": (
            "一日游路线顺畅 / 南港岛线直达 / 攻略抄作业",
            "园区大暴走累 / 动线绕远难找剧场 / 跟团时间紧",
        ),
        "5. 天气与季节影响": (
            "淡季晴好海景绝美 / 室内展馆避雨空调足",
            "台风强风停运 / 室外排队闷热 / 漂流遇冷湿透",
        ),
    },
    "hkdl": {
        "1. 排队体验与预约效率": (
            "早享卡少排队 / 不拼座规则赞 / 20分钟内刷完",
            "排队2小时清场 / 官网购票故障 / 安检暴晒",
        ),
        "2. 热门项目与演艺体验": (
            "万圣节NPC互动 / 灰熊矿车王牌 / 城堡烟花秀",
            "星战太晕眩 / 城堡合影树挡视线 / 低龄被吓哭",
        ),
        "3. 餐饮/纪念品服务定价": (
            "探索家餐厅惊艳 / 毛绒周边萌 / 圣诞限定美食",
            "雨具物价极高 / 餐饮又贵又难吃 / 三合一吃不完",
        ),
        "4. 游园路线规划": (
            "高清地图抄作业 / 晚10点顺滑回深 / 省钱交通",
            "末班车时间紧 / 园外还车点远 / 换乘易走反",
        ),
        "5. 天气与季节影响": (
            "雨天人少排队短 / 阴凉体感舒适",
            "夏季暴晒闷热崩溃 / 雷雨影响烟花与体验",
        ),
    },
    "us": {
        "1. 排队体验与预约效率": (
            "优速通畅通无阻 / 整理券绑票攻略 / 错峰佛系玩",
            "排队4小时崩溃 / 优速通售罄 / 不文明插队",
        ),
        "2. 热门项目与演艺体验": (
            "马里奥园区震撼 / 伏地魔NPC互动 / 万圣节演艺",
            "马里奥人挤人小 / 英文指引缺失 / 部分项目平淡",
        ),
        "3. 餐饮/纪念品服务定价": (
            "主题餐厅口味赞 / 188餐饮券划算 / 扭蛋周边好逛",
            "餐饮物价太贵 / 租借魔法袍异味 / 第三方改票踩雷",
        ),
        "4. 游园路线规划": (
            "一天15项目硬核动线 / 开园顶门攻略 / 保姆级路线",
            "园区大项目分散 / 流水线暴走累 / 缺休闲缓冲区",
        ),
        "5. 天气与季节影响": (
            "雪中环球出片 / 雨转晴人少 / 春季3-4月舒适",
            "严寒冻僵室外全关 / 雨天体验骤降 / 大雾限流",
        ),
    },
    "cl": {
        "1. 排队体验与预约效率": (
            "清远长隆人少排队快 / 极速达高效 / 秋冬错峰",
            "秋假人流暴涨排2小时 / 缆车转场拥挤 / 管理吐槽",
        ),
        "2. 热门项目与演艺体验": (
            "鲸鲨馆巨幕震撼 / 野生动物互动 / 水獭与烟花秀",
            "动物表演争议 / 部分项目头晕 / 设施热且累",
        ),
        "3. 餐饮/纪念品服务定价": (
            "淡季3.6折酒景套票 / 跟拍明码标价 / 性价比高",
            "动物喂食太贵 / 3岁儿童票价争议 / 园内物价偏高",
        ),
        "4. 游园路线规划": (
            "亲子游天花板 / 不走回头路动线 / 3天2晚联游",
            "不做攻略易踩坑 / 导航绕路 / 园区太大带娃累",
        ),
        "5. 天气与季节影响": (
            "9月错峰天气舒适 / 降雨回酒店休整方便",
            "高温暴晒像融化 / 降雨停燃烟花 / 秋假暴走热",
        ),
    },
}


def replace_exact(src: str, old: str, new: str, label: str) -> str:
    if old not in src:
        raise RuntimeError(f"Failed to find exact target block: {label}")
    count = src.count(old)
    if count != 1:
        raise RuntimeError(f"Target block '{label}' matched {count} times (expected 1)")
    return src.replace(old, new, 1)


def replace_regex(src: str, pattern: str, replacement: str, label: str) -> str:
    matches = list(re.finditer(pattern, src, flags=re.DOTALL))
    if len(matches) != 1:
        raise RuntimeError(f"Regex '{label}' matched {len(matches)} times (expected 1)")
    m = matches[0]
    return src[: m.start()] + replacement + src[m.end() :]


def build_exp_data_js(summary: dict) -> str:
    out = {}
    for pk in ("op", "hkdl", "us", "cl"):
        rows = []
        for item in summary["exp_data"][pk]:
            pos_v, neg_v = VOICE_PILLS[pk][item["name"]]
            rows.append({
                "name": item["name"],
                "pN": item["pN"],
                "cN": item["cN"],
                "pPos": item["pPos"],
                "pNeu": item["pNeu"],
                "pNeg": item["pNeg"],
                "cPos": item["cPos"],
                "cNeu": item["cNeu"],
                "cNeg": item["cNeg"],
                "pWScore": round(item["pWScore"], 3),
                "cWScore": round(item["cWScore"], 3),
                "pScore": item["pScore"],
                "cScore": item["cScore"],
                "negCnt": item["negCnt"],
                "negLikes": item["negLikes"],
                "pos": pos_v,
                "neg": neg_v,
            })
        out[pk] = rows
    lines = ["const EXP_DATA = {"]
    for idx, pk in enumerate(("op", "hkdl", "us", "cl")):
        comma = "," if idx < 3 else ""
        lines.append(f"  {pk}: {json.dumps(out[pk], ensure_ascii=False)}{comma}")
    lines.append("};")
    return "\n".join(lines)


def norm_cmt_key(s: str) -> str:
    s = re.sub(r"\s+\[[^\]]+\]$", "", str(s or "").strip())
    s = re.sub(r"\s+", "", s)
    return s[:36]


def sync_raw_arrays(html: str, scored_rows: list):
    # Index scored rows for fast matching
    post_by_pk_nid = {}
    cmt_by_pk_nid_txt = {}
    cmt_by_pk_txt = {}
    for r in scored_rows:
        pk = r["park_key"]
        if r["record_type"] == "post":
            post_by_pk_nid[(pk, r["note_id"])] = r
            post_by_pk_nid[(pk, r["raw_id"])] = r
        else:
            txt_key = norm_cmt_key(r["text"])
            cmt_by_pk_nid_txt[(pk, r["note_id"], txt_key)] = r
            cmt_by_pk_txt[(pk, txt_key)] = r

    m_p = re.search(r"const RAW_POSTS = (\[.*?\]);", html)
    m_c = re.search(r"const RAW_COMMENTS = (\[.*?\]);", html)
    if not m_p or not m_c:
        raise RuntimeError("Could not locate RAW_POSTS or RAW_COMMENTS in HTML")

    raw_posts = json.loads(m_p.group(1))
    raw_comments = json.loads(m_c.group(1))

    # Update RAW_POSTS:
    # Base shape: [parkKey, park, date, title, persona, sentiment, aspect, likes, collects, comments, noteId]
    # Extended shape: [..., baseScore, weightedScore, isOffTopic, reason] (indices 11..14)
    p_matched = 0
    new_posts = []
    for row in raw_posts:
        pk = row[0]
        nid = str(row[10]) if len(row) > 10 else ""
        rec = post_by_pk_nid.get((pk, nid))
        base = list(row[:11])
        if rec:
            p_matched += 1
            base[5] = rec["sentiment_cn"]
            base[6] = f"{rec['aspect']}（无关）" if rec["is_off_topic"] else rec["aspect"]
            base[7] = int(round(float(rec["like_count"])))
            base[8] = int(round(float(rec["collect_count"])))
            base.extend([
                round(float(rec["base_score"]), 2),
                round(float(rec["weighted_score"]), 2),
                1 if rec["is_off_topic"] else 0,
                rec["reason"][:30],
            ])
        else:
            base.extend([0.0, 0.0, 0, ""])
        new_posts.append(base)

    # Update RAW_COMMENTS:
    # Base shape: [parkKey, park, date, text, aspect, sentiment, likes, noteId]
    # Extended shape: [..., baseScore, weightedScore, isOffTopic, reason] (indices 8..11)
    c_matched = 0
    new_comments = []
    for row in raw_comments:
        pk = row[0]
        txt_key = norm_cmt_key(row[3])
        nid = str(row[7]) if len(row) > 7 else ""
        rec = cmt_by_pk_nid_txt.get((pk, nid, txt_key)) or cmt_by_pk_txt.get((pk, txt_key))
        base = list(row[:8])
        if rec:
            c_matched += 1
            base[4] = f"{rec['aspect']}（无关）" if rec["is_off_topic"] else rec["aspect"]
            base[5] = rec["sentiment_cn"]
            base[6] = int(round(float(rec["like_count"])))
            base.extend([
                round(float(rec["base_score"]), 2),
                round(float(rec["weighted_score"]), 2),
                1 if rec["is_off_topic"] else 0,
                rec["reason"][:30],
            ])
        else:
            base.extend([0.0, 0.0, 0, ""])
        new_comments.append(base)

    neg_cmt_cnt = sum(1 for r in new_comments if r[5] == "负面")
    print(f"Synced RAW_POSTS: {p_matched}/{len(raw_posts)} matched")
    print(f"Synced RAW_COMMENTS: {c_matched}/{len(raw_comments)} matched (neg comments in table={neg_cmt_cnt})")

    html = replace_exact(
        html,
        m_p.group(0),
        f"const RAW_POSTS = {json.dumps(new_posts, ensure_ascii=False, separators=(',', ':'))};",
        "RAW_POSTS",
    )
    html = replace_exact(
        html,
        m_c.group(0),
        f"const RAW_COMMENTS = {json.dumps(new_comments, ensure_ascii=False, separators=(',', ':'))};",
        "RAW_COMMENTS",
    )
    return html, neg_cmt_cnt


def main():
    summary = json.load(open(SUMMARY_PATH, "r", encoding="utf-8"))
    scored_rows = []
    with open(SCORED_CSV_PATH, "r", encoding="utf-8-sig") as fp:
        for r in csv.DictReader(fp):
            r["is_off_topic"] = str(r["is_off_topic"]).lower() == "true"
            scored_rows.append(r)

    html = open(HTML_PATH, "r", encoding="utf-8").read()

    # 1. Idempotently update EXP_DATA (5 dimensions × 4 parks)
    html = replace_regex(
        html,
        r"const EXP_DATA = \{.*?\n\};",
        build_exp_data_js(summary),
        "EXP_DATA",
    )

    # 2. Idempotently sync RAW_POSTS & RAW_COMMENTS with LLM scores, weights & reasons
    html, neg_cmt_cnt = sync_raw_arrays(html, scored_rows)

    # 3. Sync Voice Table negative comment counter badge (supports half/full-width parens)
    html = replace_regex(
        html,
        r'<button class="seg-btn" data-vtype="neg">高赞吐槽/负面[（(]\d+[)）]</button>',
        f'<button class="seg-btn" data-vtype="neg">高赞吐槽/负面（{neg_cmt_cnt}）</button>',
        "voiceTypeSwitcher neg count",
    )

    # 4. Sync dynamic corpus totals in Scope Banner & Audit Drawer Section 2 Step 1
    total_rec = summary["total_records"]
    on_rec = summary["total_on_topic"]
    off_rec = summary["total_off_topic"]
    off_pct = (off_rec / total_rec * 100.0) if total_rec else 0.0
    p_on = sum(summary["parks"][pk]["posts_on_topic"] for pk in ("op", "hkdl", "us", "cl"))
    c_on = sum(summary["parks"][pk]["comments_on_topic"] for pk in ("op", "hkdl", "us", "cl"))

    html = replace_regex(
        html,
        r'<span class="scope-item">[\d,]+ 有效帖评</span>',
        f'<span class="scope-item">{on_rec:,} 有效帖评</span>',
        "Scope banner valid count",
    )

    html = replace_regex(
        html,
        r'<div><strong>1\. 数据预处理：</strong>汇总四园原始样本 <strong>[\d,]+ 条</strong>，剔除 <strong>[\d,]+ 条</strong>广告/代购/无关噪音（[\d.]+%），保留 <strong>[\d,]+ 条</strong>有效样本（[\d,]+ 帖 = 种草预期；[\d,]+ 评 = 入园实测）。</div>',
        f'<div><strong>1. 数据预处理：</strong>汇总四园原始样本 <strong>{total_rec:,} 条</strong>，剔除 <strong>{off_rec:,} 条</strong>广告/代购/无关噪音（{off_pct:.1f}%），保留 <strong>{on_rec:,} 条</strong>有效样本（{p_on:,} 帖 = 种草预期；{c_on:,} 评 = 入园实测）。</div>',
        "Audit drawer section 2 step 1 counts",
    )

    with open(HTML_PATH, "w", encoding="utf-8") as fp:
        fp.write(html)
    print(f"Successfully synced {HTML_PATH} ({len(html):,} chars)")


if __name__ == "__main__":
    main()
