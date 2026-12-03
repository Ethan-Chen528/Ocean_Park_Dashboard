#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Update ocean_park_dashboard_sample_V1.html with the new full-dataset (20,229 records)
LLM-scored & log-interaction-weighted Module 3 results across ALL linked sections:
  - EXP_DATA (with pWScore, cWScore, pN, cN, weighted pos/neu/neg, negCnt, negLikes, voice pills)
  - renderExperienceList & renderRadar (dual 0-100 + raw [-1.00, +1.00] display & sharper radar scale)
  - PARK_STATS (KPIs, real 2026 monthly comment sparklines, CD-13 scores)
  - EVENTS, renderOverviewInsights, SLIDES (5-page executive briefing), M4 weather note
  - Methodology & Audit Drawer (disclosing LLM prompt spec, off-topic filtering, log weights & 60+40*w_avg)
  - RAW_POSTS & RAW_COMMENTS + renderVoiceTable (syncing LLM sentiment, aspect, base_score, weight, reason)
"""
import csv
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PIPE_DIR = os.path.join(ROOT, "m3_sentiment_pipeline")
HTML_PATH = os.path.join(ROOT, "ocean_park_dashboard_sample_V1.html")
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


def build_park_stats_js(summary: dict) -> str:
    m_all = summary["monthly_comment_scores_2026"]["all"]
    m_op = summary["monthly_comment_scores_2026"]["op"]
    m_hkdl = summary["monthly_comment_scores_2026"]["hkdl"]
    m_us = summary["monthly_comment_scores_2026"]["us"]
    m_cl = summary["monthly_comment_scores_2026"]["cl"]

    return f"""const PARK_STATS = {{
  all: {{
    label: "四园对标总览（小红书 100% 实测 · LLM加权）",
    kpis: [
      {{ label: "四园累计真实样本", val: "1,976 帖", sub: "18,253 评（LLM 过滤 2,339 无关噪音 → 17,890 有效）", delta: "LLM全量重算", deltaType: "lime",
        series: [55,55,63,67,91,78,145,130,309,406], labels: ["2月","3月","4月","5月","6月","7月","8月","9月","10月","11月"], color: "#0055B2" }},
      {{ label: "四园评论加权综合分", val: "65.2 分", sub: "加权均分 +0.13｜海洋 69.0 / 港迪 66.0 / 长隆 65.0 / 环球 63.2", delta: "海洋公园第一", deltaType: "green",
        series: {json.dumps(m_all)}, labels: ["2月","3月","4月","5月","6月","7月","8月","9月","10月","11月"], color: "#047A40" }},
      {{ label: "跌破 60 分红线预警", val: "6 项红线", sub: "海洋 0 项｜港迪(58.9/58.2) · 环球(59.0/58.0) · 长隆(58.8/58.0)", delta: "海洋唯一零红线", deltaType: "red",
        series: [60.8,61.2,60.5,59.8,59.2,58.6,59.1,59.4,58.5,58.0], labels: ["2月","3月","4月","5月","6月","7月","8月","9月","10月","11月"], color: "#D42A31" }},
      {{ label: "行前高意向咨询池", val: "4,762 条", sub: "占全量评论 26.1%；港迪 39.2% & 海洋 32.8% 最高", delta: "高转化潜客池", deltaType: "rose",
        series: [195,218,265,302,358,412,520,468,895,1129], labels: ["2月","3月","4月","5月","6月","7月","8月","9月","10月","11月"], color: "#db2777" }},
    ],
    cd13: {{
      "7d": {{ score: "65.2 分", delta: "+0.13 加权分", cur: [63.8,64.4,65.1,64.8,66.0,66.4,65.2], prev: [62.9,63.3,63.7,64.1,64.3,64.5,63.9], labels: ["11/19","11/20","11/21","11/22","11/23","11/24","11/25"] }},
      "30d": {{ score: "65.2 分", delta: "+0.13 加权分", cur: [64.2,63.4,62.5,65.0,66.4,67.2,65.8,64.1,64.9,65.7,66.0,65.2], prev: [62.8,62.5,63.1,63.6,64.0,63.9,63.4,63.0,63.6,64.0,63.8,63.6], labels: ["10/27","10/30","11/02","11/05","11/08","11/11","11/14","11/17","11/19","11/21","11/23","11/25"] }},
      "90d": {{ score: "65.6 分", delta: "9-11月实测", cur: [67.8,67.4,67.0,66.8,66.5,65.8,64.6,65.4,63.8,62.3], prev: [65.0,65.5,66.2,67.1,67.9,66.8,66.2,65.9,65.6,65.2], labels: ["9月上旬","9月中旬","9月下旬","10月上旬","10月中旬","10月下旬","11月初","11月上旬","11月中旬","11月下旬"] }},
      segTitle: "四园小红书已识别客群构成（1,093 帖）",
      seg: [{{ name: "亲子家庭", pct: 44, color: "#0055B2" }}, {{ name: "打卡出片", pct: 35, color: "#059669" }}, {{ name: "暴走式游玩", pct: 18, color: "#6366f1" }}, {{ name: "长辈同行", pct: 3, color: "#f59e0b" }}]
    }}
  }},
  op: {{
    label: "香港海洋公园（小红书真实 · 455有效帖 / 2,943有效评）",
    kpis: [
      {{ label: "海洋公园有效样本", val: "467 帖", sub: "3,390 评｜LLM 有效体验 455 帖 / 2,943 评（过滤 459 噪音）", delta: "100% LLM重算", deltaType: "blue",
        series: [18,16,16,14,26,28,47,41,60,53], labels: ["2月","3月","4月","5月","6月","7月","8月","9月","10月","11月"], color: "#0055B2" }},
      {{ label: "实测加权综合得分", val: "69.0 分", sub: "加权 +0.56→+0.23（82.3→69.0）｜四园第一且 5 维零红线", delta: "四园最高 · 0红线", deltaType: "green",
        series: {json.dumps(m_op)}, labels: ["2月","3月","4月","5月","6月","7月","8月","9月","10月","11月"], color: "#047A40" }},
      {{ label: "隐忧维：天气/排队/定价", val: "60.9 / 62.4", sub: "天气 60.9(+0.02)·排队 61.5(+0.04)·餐饮 62.4(四园垫底, ↓14.9)", delta: "路线落差 -20.6", deltaType: "warn",
        series: [63.5,64.2,63.0,62.8,61.9,62.1,62.6,63.2,62.8,62.4], labels: ["2月","3月","4月","5月","6月","7月","8月","9月","10月","11月"], color: "#CA3F06" }},
      {{ label: "行前咨询提问评论", val: "1,113 条", sub: "占全量评论 32.8%（四园第二）；Top1 门票/预约(252)", delta: "32.8% 高咨询", deltaType: "indigo",
        series: [58,54,56,52,82,94,148,132,226,211], labels: ["2月","3月","4月","5月","6月","7月","8月","9月","10月","11月"], color: "#6366f1" }},
    ],
    cd13: {{
      "7d": {{ score: "69.0 分", delta: "+0.23 加权分", cur: [67.4,68.1,68.8,68.5,69.6,70.1,69.0], prev: [66.8,67.1,67.5,67.4,68.0,68.2,67.6], labels: ["11/19","11/20","11/21","11/22","11/23","11/24","11/25"] }},
      "30d": {{ score: "69.0 分", delta: "+0.23 加权分", cur: [68.4,67.8,68.2,69.4,70.6,71.2,69.8,68.4,69.1,69.7,70.0,69.0], prev: [66.9,66.6,67.0,67.5,68.0,67.8,67.3,67.0,67.4,67.9,67.7,67.5], labels: ["10/27","10/30","11/02","11/05","11/08","11/11","11/14","11/17","11/19","11/21","11/23","11/25"] }},
      "90d": {{ score: "69.6 分", delta: "9-11月实测", cur: [73.5,73.1,72.6,72.2,71.9,70.8,69.5,68.8,67.6,66.4], prev: [69.0,69.4,70.0,70.6,70.7,70.2,69.8,69.5,69.2,69.0], labels: ["9月上旬","9月中旬","9月下旬","10月上旬","10月中旬","10月下旬","11月初","11月上旬","11月中旬","11月下旬"] }},
      segTitle: "海洋公园客群构成（已识别 242 帖）",
      seg: [{{ name: "打卡出片", pct: 59, color: "#059669" }}, {{ name: "亲子家庭", pct: 37, color: "#0055B2" }}, {{ name: "暴走式游玩", pct: 2, color: "#6366f1" }}, {{ name: "长辈同行", pct: 2, color: "#f59e0b" }}]
    }}
  }},
  hkdl: {{
    label: "香港迪士尼乐园（小红书真实 · 520有效帖 / 2,640有效评）",
    kpis: [
      {{ label: "香港迪士尼有效样本", val: "540 帖", sub: "2,797 评｜LLM 有效体验 520 帖 / 2,640 评（秋假 36.5%）", delta: "11月单月 155 帖", deltaType: "rose",
        series: [18,12,24,21,25,15,40,27,77,155], labels: ["2月","3月","4月","5月","6月","7月","8月","9月","10月","11月"], color: "#db2777" }},
      {{ label: "实测加权综合得分", val: "66.0 分", sub: "加权 +0.42→+0.15（76.7→66.0）｜餐饮 66.5/路线 67.3 领跑", delta: "↓10.7 情绪落差", deltaType: "warn",
        series: {json.dumps(m_hkdl)}, labels: ["2月","3月","4月","5月","6月","7月","8月","9月","10月","11月"], color: "#db2777" }},
      {{ label: "双红线：排队 & 天气", val: "58.9 / 58.2", sub: "排队 -0.03(192差评, 1,793赞) · 天气 -0.05(39差评)", delta: "2项红线预警", deltaType: "red",
        series: [62.4,61.8,61.0,60.4,59.8,59.2,59.6,60.1,59.4,58.9], labels: ["2月","3月","4月","5月","6月","7月","8月","9月","10月","11月"], color: "#D42A31" }},
      {{ label: "行前咨询提问评论", val: "1,096 条", sub: "占全量评论 39.2%（四园最高）；跨境渗透 19.3%", delta: "39.2% 四园最高", deltaType: "blue",
        series: [42,35,58,52,64,45,102,76,214,408], labels: ["2月","3月","4月","5月","6月","7月","8月","9月","10月","11月"], color: "#0055B2" }},
    ],
    cd13: {{
      "7d": {{ score: "66.0 分", delta: "+0.15 加权分", cur: [64.6,65.2,66.0,65.6,66.8,67.1,66.0], prev: [64.0,64.3,64.8,64.9,65.2,65.5,64.9], labels: ["11/19","11/20","11/21","11/22","11/23","11/24","11/25"] }},
      "30d": {{ score: "66.0 分", delta: "+0.15 加权分", cur: [65.2,64.1,63.2,65.8,67.0,67.8,66.4,64.8,65.5,66.4,66.7,66.0], prev: [64.2,63.9,64.4,64.8,65.2,65.0,64.6,64.2,64.8,65.1,64.9,64.7], labels: ["10/27","10/30","11/02","11/05","11/08","11/11","11/14","11/17","11/19","11/21","11/23","11/25"] }},
      "90d": {{ score: "66.4 分", delta: "9-11月实测", cur: [68.5,68.8,69.1,69.5,68.6,67.2,65.8,64.9,63.4,62.1], prev: [67.0,67.4,68.0,68.6,69.0,67.8,66.8,66.2,65.9,65.8], labels: ["9月上旬","9月中旬","9月下旬","10月上旬","10月中旬","10月下旬","11月初","11月上旬","11月中旬","11月下旬"] }},
      segTitle: "香港迪士尼客群构成（已识别 257 帖）",
      seg: [{{ name: "亲子家庭", pct: 38, color: "#0055B2" }}, {{ name: "打卡出片", pct: 38, color: "#059669" }}, {{ name: "暴走式游玩", pct: 18, color: "#6366f1" }}, {{ name: "长辈同行", pct: 6, color: "#f59e0b" }}]
    }}
  }},
  us: {{
    label: "环球影城 (USB + USJ · 496有效帖 / 6,092有效评)",
    kpis: [
      {{ label: "有效清洗样本", val: "499 帖", sub: "6,923 评｜LLM 有效体验 496 帖 / 6,092 评（北环+阪环）", delta: "过滤 834 噪音", deltaType: "indigo",
        series: [11,12,17,16,24,19,23,31,63,38], labels: ["2月","3月","4月","5月","6月","7月","8月","9月","10月","11月"], color: "#6366f1" }},
      {{ label: "实测加权综合得分", val: "63.2 分", sub: "加权 +0.25→+0.08（69.9→63.2）｜四园实测综合最低", delta: "↓6.7 情绪落差", deltaType: "warn",
        series: {json.dumps(m_us)}, labels: ["2月","3月","4月","5月","6月","7月","8月","9月","10月","11月"], color: "#6366f1" }},
      {{ label: "双红线：天气 & 排队", val: "58.0 / 59.0", sub: "天气 -0.05(175差评) · 排队 -0.02(495差评, 1.32万赞)", delta: "2项红线预警", deltaType: "red",
        series: [62.0,61.6,61.2,60.2,59.4,58.6,59.0,59.8,58.8,58.0], labels: ["2月","3月","4月","5月","6月","7月","8月","9月","10月","11月"], color: "#D42A31" }},
      {{ label: "行前咨询提问评论", val: "1,261 条", sub: "占全量评论 18.2%；Top1 择期人流(368)", delta: "规则信息差60.3%", deltaType: "blue",
        series: [72,88,95,112,126,145,168,140,152,163], labels: ["2月","3月","4月","5月","6月","7月","8月","9月","10月","11月"], color: "#0055B2" }},
    ],
    cd13: {{
      "7d": {{ score: "63.2 分", delta: "+0.08 加权分", cur: [61.6,62.2,62.9,62.6,63.7,64.0,63.2], prev: [61.0,61.3,61.8,62.0,62.3,62.6,62.1], labels: ["11/19","11/20","11/21","11/22","11/23","11/24","11/25"] }},
      "30d": {{ score: "63.2 分", delta: "+0.08 加权分", cur: [61.5,60.4,59.5,62.0,63.4,64.4,63.5,61.9,62.6,63.5,63.8,63.2], prev: [60.2,60.0,60.5,61.0,61.4,61.6,61.2,60.9,61.3,61.7,61.5,61.4], labels: ["10/27","10/30","11/02","11/05","11/08","11/11","11/14","11/17","11/19","11/21","11/23","11/25"] }},
      "90d": {{ score: "63.3 分", delta: "9-11月实测", cur: [64.9,64.4,63.8,63.2,62.6,62.2,61.8,62.1,61.6,61.2], prev: [63.0,63.4,64.0,64.8,65.5,64.8,64.2,63.8,63.4,63.1], labels: ["9月上旬","9月中旬","9月下旬","10月上旬","10月中旬","10月下旬","11月初","11月上旬","11月中旬","11月下旬"] }},
      segTitle: "环球影城客群构成（已识别 294 帖）",
      seg: [{{ name: "暴走式游玩", pct: 40, color: "#6366f1" }}, {{ name: "打卡出片", pct: 31, color: "#059669" }}, {{ name: "亲子家庭", pct: 27, color: "#0055B2" }}, {{ name: "长辈同行", pct: 2, color: "#f59e0b" }}]
    }}
  }},
  cl: {{
    label: "长隆 Chimelong（431有效帖 / 4,313有效评）",
    kpis: [
      {{ label: "有效清洗样本", val: "470 帖", sub: "5,143 评｜LLM 有效体验 431 帖 / 4,313 评（秋假 49.1%）", delta: "过滤 869 噪音", deltaType: "green",
        series: [8,15,6,16,14,16,35,31,109,160], labels: ["2月","3月","4月","5月","6月","7月","8月","9月","10月","11月"], color: "#059669" }},
      {{ label: "实测加权综合得分", val: "65.0 分", sub: "加权 +0.51→+0.12（80.2→65.0）｜落差 -15.2 四园最大", delta: "↓15.2 落差最大", deltaType: "warn",
        series: {json.dumps(m_cl)}, labels: ["2月","3月","4月","5月","6月","7月","8月","9月","10月","11月"], color: "#059669" }},
      {{ label: "双红线：天气 & 排队", val: "58.0 / 58.8", sub: "天气 -0.05(29差评) · 排队 -0.03(102差评, 3,986赞)", delta: "2项红线预警", deltaType: "red",
        series: [63.2,62.4,61.5,60.4,59.6,58.8,58.5,59.4,59.0,58.8], labels: ["2月","3月","4月","5月","6月","7月","8月","9月","10月","11月"], color: "#D42A31" }},
      {{ label: "行前咨询提问评论", val: "1,292 条", sub: "占全量评论 25.1%；近期明确意向 355 条（亲子 69.7%）", delta: "强住玩意向", deltaType: "indigo",
        series: [68,75,82,96,110,138,154,125,186,258], labels: ["2月","3月","4月","5月","6月","7月","8月","9月","10月","11月"], color: "#6366f1" }},
    ],
    cd13: {{
      "7d": {{ score: "65.0 分", delta: "+0.12 加权分", cur: [62.8,63.5,64.4,64.1,65.5,66.0,65.0], prev: [62.0,62.4,62.9,63.1,63.5,63.8,63.2], labels: ["11/19","11/20","11/21","11/22","11/23","11/24","11/25"] }},
      "30d": {{ score: "65.0 分", delta: "+0.12 加权分", cur: [63.0,61.8,60.8,64.2,66.1,67.0,65.4,64.0,64.8,65.6,65.9,65.0], prev: [61.6,61.4,62.0,62.4,62.9,62.7,62.3,62.0,62.5,62.8,62.6,62.4], labels: ["10/27","10/30","11/02","11/05","11/08","11/11","11/14","11/17","11/19","11/21","11/23","11/25"] }},
      "90d": {{ score: "65.6 分", delta: "9-11月实测", cur: [68.1,68.2,68.3,68.0,67.2,66.1,64.8,64.0,62.9,61.8], prev: [65.2,65.6,66.0,66.5,66.7,65.5,64.2,63.4,63.0,62.7], labels: ["9月上旬","9月中旬","9月下旬","10月上旬","10月中旬","10月下旬","11月初","11月上旬","11月中旬","11月下旬"] }},
      segTitle: "长隆客群构成（亲子主导）",
      seg: [{{ name: "亲子家庭", pct: 70, color: "#0055B2" }}, {{ name: "打卡出片", pct: 16, color: "#059669" }}, {{ name: "暴走式游玩", pct: 12, color: "#6366f1" }}, {{ name: "长辈同行", pct: 2, color: "#f59e0b" }}]
    }}
  }}
}};"""


EVENTS_JS = """const EVENTS = [
  { id: "ev1", idx: 2, label: "万圣节/哈啰喂波峰", date: "11/02", badge: "节庆峰值", detail: "节庆限定拉动入园声量（海洋公园 10 月 60 帖，港迪 77 帖），LLM 加权情绪识别出万圣节鬼屋套票定价争议与港迪高客流排队吐槽。" },
  { id: "ev2", idx: 5, label: "秋假窗口大爆发", date: "11/11", badge: "大湾区红利", detail: "10月下旬-11月秋假窗口占长隆 49.1%、香港迪士尼 36.5%(197帖)、环球 20.4%、海洋公园 18.6%；三大竞品排队加权分均跌破 60 分红线。" },
  { id: "ev3", idx: 7, label: "恶劣天气击穿三园红线", date: "11/17", badge: "天气红线", detail: "LLM 逐条情绪重算显示，港迪(58.2 / -0.05)、环球(58.0 / -0.05)与长隆(58.0 / -0.05)天气维度全部跌破 60 红线；海洋公园室内馆缓冲稳守 60.9 分(+0.02)。" },
  { id: "ev4", idx: 10, label: "海洋公园全 5 维零红线", date: "11/23", badge: "核心优势", detail: "全量 20,229 条经互动对数加权后，海洋公园实测综合 69.0 分(+0.23)高居四园第一，排队(61.5)与天气(60.9)成唯一双达标园区；但路线落差(-20.6)与餐饮(62.4)仍需治理。" }
];"""


SLIDES_JS = """const SLIDES = [
  { kicker: "01 / EXECUTIVE SUMMARY", title: "四园 20,229 条 LLM 加权实测：海洋公园 69.0 分领跑且唯一全 5 维零红线", sub: "全量 LLM 逐条情绪评估 + 互动对数加权（剔除 2,339 无关噪音）· 有效样本 17,890 条（1,902 帖 / 15,988 评）",
    body: `<div class="slide-kpi-grid">
      <div class="slide-box"><div style="font-size:12px;color:#DAFF60;font-weight:700;">海洋公园综合第一</div><div style="font-size:34px;font-weight:800;margin:4px 0;">69.0 分</div><div style="font-size:12px;color:#94a3b8;">加权 +0.23｜全 5 维均 ≥60 分，排队(61.5)与天气(60.9)四园唯一双达标</div></div>
      <div class="slide-box"><div style="font-size:12px;color:#f87171;font-weight:700;">三大竞品共 6 项红线</div><div style="font-size:34px;font-weight:800;margin:4px 0;color:#f87171;">58.0–59.0</div><div style="font-size:12px;color:#94a3b8;">港迪(58.9/58.2)·环球(59.0/58.0)·长隆(58.8/58.0)排队与天气全线破 60</div></div>
      <div class="slide-box"><div style="font-size:12px;color:#38bdf8;font-weight:700;">海洋公园自身三大隐忧</div><div style="font-size:34px;font-weight:800;margin:4px 0;color:#fbbf24;">-20.6 / 62.4</div><div style="font-size:12px;color:#94a3b8;">路线预期落差 -20.6 最大；餐饮定价 62.4 四园垫底；天气 60.9 贴近红线</div></div>
    </div>`,
    notes: "模块三已全面升级为 LLM 逐条情绪打分 + 互动对数加权（60+40×加权均分，0.00=60分红线）。全量 20,229 条精准过滤 2,339 条无关噪音后，海洋公园实测 69.0 分高居四园第一，且是唯一零红线园区。" },
  { kicker: "02 / PERSONA & CROSS-BORDER", title: "海洋公园由“出片+亲子”双驱动，但大湾区跨境渗透仅 13.5% 极具增量空间", sub: "海洋公园出片 58.7%+亲子 36.8%（跨境 13.5%）；港迪亲子跨境 26.5%、长隆 36.5%、环球 40.5%",
    body: `<div class="slide-kpi-grid">
      <div class="slide-box"><div style="font-size:13px;font-weight:700;color:#DAFF60;">海洋公园客群底盘</div><div style="font-size:13px;color:#e2e8f0;margin-top:8px;">打卡出片(58.7%)与亲子家庭(36.8%)合计占 95.5%，大熊猫双胞胎与山海缆车将项目实测推高至 72.5 分(+0.31)。</div></div>
      <div class="slide-box"><div style="font-size:13px;font-weight:700;color:#f472b6;">港迪同城客流溢出</div><div style="font-size:13px;color:#e2e8f0;margin-top:8px;">港迪秋假占 36.5% 且排队跌破红线(58.9分, -0.03)，周中错峰亲子占 54.1%，极易被海洋公园“少排队+看熊猫”截流。</div></div>
      <div class="slide-box"><div style="font-size:13px;font-weight:700;color:#34d399;">跨境拉新切口</div><div style="font-size:13px;color:#e2e8f0;margin-top:8px;">海洋公园跨境渗透仅 7.9%（亲子 13.5%），主推“西九龙高铁+南港岛线+周中亲子套票”翻倍空间明确。</div></div>
    </div>`,
    notes: "对比香港迪士尼 19.3% 跨境率与长隆 36.5% 跨城率，海洋公园在拥有四园最高口碑(69.0分)的前提下，大湾区跨境拉新空间巨大。" },
  { kicker: "03 / PRE-VISIT FUNNEL", title: "港圈咨询率四园最高（港迪 39.2% / 海洋 32.8%），透明含餐套票补齐餐饮短板", sub: "海洋公园 IP 拉力高达 69.8%（四园第一），但餐饮实测 62.4 四园垫底、消费升级提及仅 15.2%",
    body: `<div class="slide-kpi-grid">
      <div class="slide-box"><div style="font-size:13px;font-weight:700;color:#38bdf8;">超高咨询潜客池</div><div style="font-size:13px;color:#e2e8f0;margin-top:8px;">海洋公园 32.8% 评论(1,113条)在问票务/接驳/路线，置顶官方一图 FAQ 可直接收割转化。</div></div>
      <div class="slide-box"><div style="font-size:13px;font-weight:700;color:#f87171;">治理 62.4 分餐饮短板</div><div style="font-size:13px;color:#e2e8f0;margin-top:8px;">海洋公园餐饮预期 77.3 → 实测 62.4(-14.9)，低于港迪(66.5)、环球(65.7)与长隆(63.0)，亟需透明含餐套票。</div></div>
      <div class="slide-box"><div style="font-size:13px;font-weight:700;color:#DAFF60;">二消套票蓝海</div><div style="font-size:13px;color:#e2e8f0;margin-top:8px;">海洋公园套票升级提及仅 15.2%，对标港迪(28.7%)与长隆(46.6%)仍有 2–3 倍客单提升空间。</div></div>
    </div>`,
    notes: "海洋公园动物与山海独家 IP 拉力强(69.8%)、项目体验 72.5 分四园第一，用透明含餐套票补齐餐饮 62.4 短板将直接拉升转化。" },
  { kicker: "04 / IN-PARK REDLINE", title: "LLM 加权 6 项红线全景：放大“唯一排队/防雨双达标”，压降路线 -20.6 落差", sub: "竞品双红线：港迪(排队58.9/天气58.2) · 环球(59.0/58.0) · 长隆(58.8/58.0)｜海洋公园全达标但路线落差 -20.6",
    body: `<div class="slide-kpi-grid">
      <div class="slide-box"><div style="font-size:13px;font-weight:700;color:#34d399;">直击竞品排队红线</div><div style="font-size:13px;color:#e2e8f0;margin-top:8px;">三大竞品排队加权分全部转负(58.8–59.0分)；海洋公园 61.5 分(+0.04)四园唯一达标，叠加实时排队监控放大“少排队”心智。</div></div>
      <div class="slide-box"><div style="font-size:13px;font-weight:700;color:#38bdf8;">HKO 雨天反向揽客</div><div style="font-size:13px;color:#e2e8f0;margin-top:8px;">港迪/环球/长隆天气全线破红线(58.0–58.2)；海洋公园 60.9 分守住红线，联动 HKO 推“大熊猫+海洋奇观+南极馆”室内闭环。</div></div>
      <div class="slide-box"><div style="font-size:13px;font-weight:700;color:#fbbf24;">修复路线 -20.6 落差</div><div style="font-size:13px;color:#e2e8f0;margin-top:8px;">针对“园区大暴走累/难找剧场/跟团时间紧”，官方推送“缆车上+海洋列车下+分时段闭馆提醒”懒人路线卡。</div></div>
    </div>`,
    notes: "把 M3 LLM 加权情绪落差与 M4 实时排队监控联动起来，在竞品高拥挤或雨天直接精准投放海洋公园转化。" },
  { kicker: "05 / 90-DAY ACTION PLAN", title: "海洋公园 90 天小红书增长与体验治理路线图", sub: "20,229 条全量 LLM 加权评估就绪 · 聚焦圣诞/跨年与大湾区寒假窗口落地",
    body: `<div class="slide-kpi-grid">
      <div class="slide-box"><div style="font-size:13px;font-weight:700;color:#DAFF60;">1. 透明餐券 & 门票打包</div><div style="font-size:13px;color:#e2e8f0;margin-top:8px;">30 天内拉升 62.4 分餐饮定价短板（追平港迪 66.5），上线小红书专属“门票+双人餐/熊猫周边”明码标价套票。</div></div>
      <div class="slide-box"><div style="font-size:13px;font-weight:700;color:#38bdf8;">2. 懒人动线 + HKO 雨天导流</div><div style="font-size:13px;color:#e2e8f0;margin-top:8px;">压缩路线 -20.6 预期落差；雨天与强风日自动触发全室内馆推流 + 海洋列车接驳提示，巩固 60.9 天气护城河。</div></div>
      <div class="slide-box"><div style="font-size:13px;font-weight:700;color:#34d399;">3. 大湾区跨境亲子冲刺</div><div style="font-size:13px;color:#e2e8f0;margin-top:8px;">借 69.0 分四园最高实测口碑与 72.5 分熊猫/项目体验，冲刺 12 月圣诞与寒假，将亲子跨境渗透由 13.5% 拉升至 25%+。</div></div>
    </div>`,
    notes: "收尾强调：全量 20,229 条 LLM 加权基线已建立，支持按月滚动复评餐饮短板修复、路线落差收敛及跨境占比提升。" }
];"""


NEW_RENDER_OV_INSIGHTS = """function renderOverviewInsights() {
  const pk = state.park;
  const titleEl = document.getElementById("ovInsightsTitle");
  const descEl = document.getElementById("ovInsightsDesc");
  const box = document.getElementById("ovInsightsList");
  titleEl._scText = undefined; descEl._scText = undefined;

  if (pk === "op") {
    titleEl.textContent = "海洋公园 · LLM 加权实测诊断";
    descEl.textContent = "全量 467 帖 / 3,390 评（剔除 459 无关噪音 → 3,398 有效体验）";
    box.innerHTML = `
      <div style="padding:11px 12px;border-radius:9px;background:var(--pos-soft);border:1px solid rgba(4,122,64,0.22);">
        <div style="font-weight:700;font-size:12.5px;color:var(--pos);margin-bottom:3px;">1. 综合 69.0 分(+0.23)四园第一，且唯一全 5 维零红线</div>
        <div style="font-size:12px;color:var(--text-muted);">项目演艺 72.5(+0.31)领跑四园；排队 61.5(+0.04)与天气 60.9(+0.02)为四园唯一双达标园区（三大竞品均破 60）。</div>
      </div>
      <div style="padding:11px 12px;border-radius:9px;background:var(--warn-soft);border:1px solid rgba(202,63,6,0.22);">
        <div style="font-weight:700;font-size:12.5px;color:var(--warn);margin-bottom:3px;">2. 两大短板：路线落差 -20.6 &amp; 餐饮 62.4 四园垫底</div>
        <div style="font-size:12px;color:var(--text-muted);">路线预期 84.6 → 实测 64.0（绕远/暴走累），餐饮预期 77.3 → 实测 62.4（57差评聚焦贵与套票），亟需动线卡与透明含餐包。</div>
      </div>
      <div style="padding:11px 12px;border-radius:9px;background:var(--op-soft);border:1px solid rgba(0,85,178,0.22);">
        <div style="font-weight:700;font-size:12.5px;color:var(--op-color);margin-bottom:3px;">3. 咨询率 32.8% 高潜，但跨境渗透仅 13.5%</div>
        <div style="font-size:12px;color:var(--text-muted);">1,113 条行前咨询聚焦门票预约与上下山动线；套票升级提及仅 15.2%，借 69.0 分口碑优势大湾区拉新空间巨大。</div>
      </div>`;
    return;
  }

  if (pk === "hkdl") {
    titleEl.textContent = "香港迪士尼 · LLM 加权实测诊断";
    descEl.textContent = "全量 540 帖 / 2,797 评（剔除 177 无关噪音 → 3,160 有效体验）";
    box.innerHTML = `
      <div style="padding:11px 12px;border-radius:9px;background:var(--neg-soft);border:1px solid rgba(212,42,49,0.22);">
        <div style="font-weight:700;font-size:12.5px;color:var(--neg);margin-bottom:3px;">1. 双红线警报：排队 58.9(-0.03) + 天气 58.2(-0.05)</div>
        <div style="font-size:12px;color:var(--text-muted);">排队 192 条差评(1,793赞)集中于清场故障、官网购票与安检暴晒；夏季闷热与雷雨取消烟花持续拉低天气分。</div>
      </div>
      <div style="padding:11px 12px;border-radius:9px;background:var(--hkdl-soft);border:1px solid rgba(219,39,119,0.24);">
        <div style="font-weight:700;font-size:12.5px;color:var(--hkdl-color);margin-bottom:3px;">2. 餐饮 66.5(+0.16)与路线 67.3(+0.18)双居四园第一</div>
        <div style="font-size:12px;color:var(--text-muted);">探索家餐厅、毛绒周边与清晰地图攻略口碑稳健；咨询率 39.2% 四园最高，11 月单月飙升至 155 帖。</div>
      </div>
      <div style="padding:11px 12px;border-radius:9px;background:var(--op-soft);border:1px solid rgba(0,85,178,0.22);">
        <div style="font-weight:700;font-size:12.5px;color:var(--op-color);margin-bottom:3px;">3. 亲子与出片双 38.1%，周中错峰达 54.1%</div>
        <div style="font-size:12px;color:var(--text-muted);">亲子跨境渗透 26.5%（海洋公园 2 倍），对排队与暴晒的高痛点正是海洋公园截流靶心。</div>
      </div>`;
    return;
  }

  if (pk === "us") {
    titleEl.textContent = "环球影城 · LLM 加权实测诊断";
    descEl.textContent = "全量 499 帖 / 6,923 评（剔除 834 无关噪音 → 6,588 有效体验）";
    box.innerHTML = `
      <div style="padding:11px 12px;border-radius:9px;background:var(--neg-soft);border:1px solid rgba(212,42,49,0.22);">
        <div style="font-weight:700;font-size:12.5px;color:var(--neg);margin-bottom:3px;">1. 双红线拉低综合至 63.2 分：天气 58.0 &amp; 排队 59.0</div>
        <div style="font-size:12px;color:var(--text-muted);">严寒室外停运与雨雾触发 175 条天气差评；排队 495 条差评累计 1.32 万赞，成为四园综合最低(63.2分)。</div>
      </div>
      <div style="padding:11px 12px;border-radius:9px;background:var(--warn-soft);border:1px solid rgba(202,63,6,0.22);">
        <div style="font-weight:700;font-size:12.5px;color:var(--warn);margin-bottom:3px;">2. 演艺高赞吐槽 14.2 万赞，餐饮实测反超预期 (+1.7)</div>
        <div style="font-size:12px;color:var(--text-muted);">项目演艺虽 66.7 分但高赞吐槽集中于拥挤/本土化；餐饮预期低(64.0)但餐饮券与主题美食反拉高实测至 65.7。</div>
      </div>
      <div style="padding:11px 12px;border-radius:9px;background:var(--us-soft);border:1px solid rgba(99,102,241,0.22);">
        <div style="font-weight:700;font-size:12.5px;color:var(--us-color);margin-bottom:3px;">3. 暴走客群占 39.8%，亲子跨城达 40.5%</div>
        <div style="font-size:12px;color:var(--text-muted);">周二-四错峰暴走占 47.9%，优速通与早享卡转化率最高，但“不氪金排 4 小时”分化极明显。</div>
      </div>`;
    return;
  }

  if (pk === "cl") {
    titleEl.textContent = "长隆 · LLM 加权实测诊断";
    descEl.textContent = "全量 470 帖 / 5,143 评（剔除 869 无关噪音 → 4,744 有效体验）";
    box.innerHTML = `
      <div style="padding:11px 12px;border-radius:9px;background:var(--neg-soft);border:1px solid rgba(212,42,49,0.22);">
        <div style="font-weight:700;font-size:12.5px;color:var(--neg);margin-bottom:3px;">1. 双红线：排队 58.8(-0.03) + 天气 58.0(-0.05)</div>
        <div style="font-size:12px;color:var(--text-muted);">秋假人流暴涨致排队预期与实测双双破 60（55.1→58.8，102 差评 / 3,986赞）；高温暴晒与烟花取消拖累天气分。</div>
      </div>
      <div style="padding:11px 12px;border-radius:9px;background:var(--warn-soft);border:1px solid rgba(202,63,6,0.22);">
        <div style="font-weight:700;font-size:12.5px;color:var(--warn);margin-bottom:3px;">2. 餐饮定价预期落差 -21.5（84.5 → 63.0）</div>
        <div style="font-size:12px;color:var(--text-muted);">酒景套票种草强拉高预期(84.5)，但评论区对动物喂食贵、3岁儿童票价与园内物价吐槽产生 9,885 赞共鸣。</div>
      </div>
      <div style="padding:11px 12px;border-radius:9px;background:var(--cl-soft);border:1px solid rgba(5,150,105,0.22);">
        <div style="font-weight:700;font-size:12.5px;color:var(--cl-color);margin-bottom:3px;">3. 亲子家庭占 69.7%，秋假窗口占 49.1%</div>
        <div style="font-size:12px;color:var(--text-muted);">项目演艺实测 68.6(+0.22)与路线 65.2(+0.13)表现稳健，住玩酒店套票+年卡转化率 46.6% 四园最高。</div>
      </div>`;
    return;
  }

  titleEl.textContent = "海洋公园管理层核心洞察（LLM 加权四园对标）";
  descEl.textContent = "基于 20,229 条 LLM 情绪打分 + 互动对数加权（17,890 有效）的 3 个破局点";
  box.innerHTML = `
    <div style="padding:11px 12px;border-radius:9px;background:var(--pos-soft);border:1px solid rgba(4,122,64,0.22);">
      <div style="font-weight:700;font-size:12.5px;color:var(--pos);margin-bottom:3px;">1. 唯一零红线王牌：综合 69.0 分，排队(61.5)+防雨(60.9)双达标</div>
      <div style="font-size:12px;color:var(--text-muted);">三大竞品排队与天气全部跌破 60 红线（港迪 58.9/58.2、环球 59.0/58.0、长隆 58.8/58.0）；海洋公园联动 <strong>HKO 预报 + 实时排队</strong>可精准截流竞品溢出客群。</div>
    </div>
    <div style="padding:11px 12px;border-radius:9px;background:var(--warn-soft);border:1px solid rgba(202,63,6,0.22);">
      <div style="font-weight:700;font-size:12.5px;color:var(--warn);margin-bottom:3px;">2. 补齐自身短板：压降路线落差(-20.6) &amp; 餐饮 62.4 四园垫底</div>
      <div style="font-size:12px;color:var(--text-muted);">海洋公园餐饮实测低于港迪(66.5)与环球(65.7)，且套票提及仅 15.2%；建议推明码标价<strong>门票+含餐券套票</strong>并上线“缆车+海洋列车”懒人动线卡。</div>
    </div>
    <div style="padding:11px 12px;border-radius:9px;background:var(--op-soft);border:1px solid rgba(0,85,178,0.22);">
      <div style="font-weight:700;font-size:12.5px;color:var(--op-color);margin-bottom:3px;">3. 放大 72.5 分熊猫/项目口碑，冲刺大湾区跨境亲子拉新</div>
      <div style="font-size:12px;color:var(--text-muted);">海洋公园项目体验 <strong>72.5 分(+0.31)</strong> 四园第一、咨询率 32.8%，但亲子跨境仅 13.5%（港迪 26.5% / 长隆 36.5%），主推<strong>西九龙高铁+周中错峰亲子套票</strong>空间最大。</div>
    </div>`;
}"""


NEW_RENDER_EXP_AND_RADAR = """function fmtW(v) {
  const n = Number(v || 0);
  return (n >= 0 ? "+" : "") + n.toFixed(2);
}

function renderExperienceList(targetId) {
  const el = document.getElementById(targetId);
  const pk = state.park;
  const isFull = targetId === "fullExpList";
  const setTxt = (id, text) => { const n = document.getElementById(id); if (n) { n._scText = undefined; n.textContent = text; } };
  const setBadge = (id, cls, text) => { const n = document.getElementById(id); if (n) { n._scText = undefined; n.className = cls; n.textContent = text; } };

  if (pk === "all") {
    const dims = ["1. 排队体验与预约效率", "2. 热门项目与演艺体验", "3. 餐饮/纪念品服务定价", "4. 游园路线规划", "5. 天气与季节影响"];
    const parks = [
      { key: "op", label: "海洋公园", color: "var(--op-color)", dot: "dot-op" },
      { key: "hkdl", label: "香港迪士尼", color: "var(--hkdl-color)", dot: "dot-hkdl" },
      { key: "us", label: "环球影城", color: "var(--us-color)", dot: "dot-us" },
      { key: "cl", label: "长隆", color: "var(--cl-color)", dot: "dot-cl" },
    ];
    let totalRedlines = 0;
    parks.forEach(p => EXP_DATA[p.key].forEach(d => { if (d.cScore < 60) totalRedlines++; }));

    if (isFull) {
      setTxt("m3LeftTitle", "5 大园内体验维度：四园 LLM 加权实测对标");
      setTxt("m3LeftDesc", "20,229 条全量 LLM 逐条评估 + 互动对数加权（60+40×加权均分，0.00=60分红线）；括号内为原始加权分与预期落差");
      setBadge("m3ParkBadge", "tag tag-lime", `LLM加权 · ${totalRedlines}项红线`);
    } else {
      setTxt("ovExpTitleText", "园内 5 大体验维度：LLM 加权实测得分与红线对标");
      setTxt("ovExpDesc", "按 60+40×加权均分映射（括号附原始加权分 [-1,+1]）；切换顶栏单园可看加权好中差双条与原声");
      setBadge("ovExpBadge", "tag tag-red", `${totalRedlines}项红线预警`);
    }

    el.innerHTML = dims.map((dim, idx) => {
      const alerts = parks.filter(p => EXP_DATA[p.key][idx].cScore < 60).map(p => `${p.label} ${EXP_DATA[p.key][idx].cScore.toFixed(1)}分`);
      return `
        <div style="padding:8px 0;border-bottom:1px solid var(--border);display:flex;flex-direction:column;gap:5px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;">
            <strong style="font-size:12.5px;">${dim}</strong>
            <span class="tag ${alerts.length ? "tag-red" : "tag-green"}">${alerts.length ? "红线预警：" + alerts.join(" / ") : "四园均 ≥ 60分"}</span>
          </div>
          ${parks.map(p => {
            const d = EXP_DATA[p.key][idx];
            const gapVal = d.cScore - d.pScore;
            const gap = (gapVal >= 0 ? "+" : "") + gapVal.toFixed(1);
            const danger = d.cScore < 60;
            return `<div style="display:grid;grid-template-columns:96px 1fr 188px;align-items:center;gap:10px;font-size:11.5px;">
              <span style="display:inline-flex;align-items:center;gap:5px;font-weight:600;color:${danger?"var(--neg)":"var(--text)"};"><span class="dot ${p.dot}"></span>${p.label}</span>
              <div style="position:relative;height:9px;background:var(--surface-2);border-radius:99px;overflow:hidden;">
                <div style="width:${Math.max(5, Math.min(100, d.cScore))}%;height:100%;background:${danger?"var(--neg)":p.color};border-radius:99px;"></div>
                <div style="position:absolute;left:60%;top:0;bottom:0;width:1.5px;background:var(--neg);opacity:0.65;"></div>
              </div>
              <div style="text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap;">
                <strong style="color:${danger?"var(--neg)":"var(--text)"};">${d.cScore.toFixed(1)}分</strong>
                <span style="font-size:10.5px;color:${danger?"var(--neg)":"var(--primary)"};font-weight:600;"> [${fmtW(d.cWScore)}]</span>
                <span style="font-size:10px;color:var(--text-muted);"> (${gap})${danger?" ⚠️":""}</span>
              </div>
            </div>`;
          }).join("")}
        </div>`;
    }).join("");
    return;
  }

  const rows = EXP_DATA[pk];
  const labelMap = { op: "香港海洋公园", hkdl: "香港迪士尼乐园", us: "环球影城", cl: "长隆" };
  const bCls = pk === "op" ? "tag-blue" : pk === "hkdl" ? "tag-rose" : pk === "us" ? "tag-indigo" : "tag-green";
  const parkRedlines = rows.filter(r => r.cScore < 60).length;
  if (isFull) {
    setTxt("m3LeftTitle", `${labelMap[pk]} 5 大体验维度（LLM 加权实测）`);
    setTxt("m3LeftDesc", "上条=帖文种草预期，下条=评论实测口碑（按互动权重加权占比）；得分=60+40×加权均分，0.00=60分红线");
    setBadge("m3ParkBadge", `tag ${bCls}`, `${labelMap[pk]} · ${parkRedlines ? parkRedlines + "项红线" : "0红线"}`);
  } else {
    setTxt("ovExpTitleText", `园内 5 大体验维度：${labelMap[pk]}（LLM 加权）`);
    setTxt("ovExpDesc", "上条=帖文预期，下条=评论实测；同步展示百分制(60+40×加权分)与原始加权情绪值 [-1.00, +1.00]");
    setBadge("ovExpBadge", parkRedlines ? "tag tag-red" : "tag tag-green", parkRedlines ? `${parkRedlines}项红线预警` : "5维全达标 ≥60");
  }
  const pctL = (v) => (v >= 18 ? `${v}%` : v >= 12 ? `${v}` : "");
  el.innerHTML = `<div style="font-size:11.5px;color:var(--text-muted);margin-bottom:4px;">当前单园明细视图：<strong>${labelMap[pk]}</strong>（已剔除无关/广告噪音，按互动对数加权）</div>` +
    rows.map(r => {
      const gapVal = r.cScore - r.pScore;
      const gap = (gapVal >= 0 ? "+" : "") + gapVal.toFixed(1);
      const danger = r.cScore < 60;
      return `<div class="exp-row">
        <div>
          <div style="font-weight:650;font-size:12.5px;">${r.name}</div>
          <div style="font-size:10.5px;color:var(--text-subtle);margin-top:2px;">有效 ${r.pN}帖/${r.cN}评 · 实测差评 ${r.negCnt}条 (${r.negLikes.toLocaleString()}赞)</div>
        </div>
        <div class="dual-bars">
          <div class="bar-line"><span class="bar-tag">预期</span><div class="stacked-track"><div class="st-pos" style="width:${r.pPos}%" data-sentiment="pos" data-val="${r.pPos}">${pctL(r.pPos)}</div><div class="st-neu" style="width:${r.pNeu}%" data-sentiment="neu" data-val="${r.pNeu}">${pctL(r.pNeu)}</div><div class="st-neg" style="width:${r.pNeg}%" data-sentiment="neg" data-val="${r.pNeg}">${pctL(r.pNeg)}</div></div></div>
          <div class="bar-line"><span class="bar-tag">实测</span><div class="stacked-track"><div class="st-pos" style="width:${r.cPos}%" data-sentiment="pos" data-val="${r.cPos}">${pctL(r.cPos)}</div><div class="st-neu" style="width:${r.cNeu}%" data-sentiment="neu" data-val="${r.cNeu}">${pctL(r.cNeu)}</div><div class="st-neg" style="width:${r.cNeg}%" data-sentiment="neg" data-val="${r.cNeg}">${pctL(r.cNeg)}</div></div></div>
        </div>
        <div class="score-box">
          <div class="score-main ${danger?"score-danger":""}">${r.pScore.toFixed(1)} → ${r.cScore.toFixed(1)}</div>
          <div style="font-size:10.5px;color:${danger?"var(--neg)":"var(--primary)"};font-weight:600;white-space:nowrap;">${fmtW(r.pWScore)} → ${fmtW(r.cWScore)}</div>
          <div style="font-size:10.5px;color:${danger?"var(--neg)":"var(--text-muted)"};font-weight:600;">${gap}${danger?" ⚠️红线":""}</div>
        </div>
        <div class="voice-pills"><div class="vp vp-pos" title="赞: ${r.pos}">赞: ${r.pos}</div><div class="vp vp-neg" title="槽: ${r.neg}">槽: ${r.neg}</div></div>
      </div>`;
    }).join("");
}

// ===== Module 3 Stacked Bar Minimal Pill Tooltip (Event Delegation) =====
(function initStackedBarTooltip() {
  if (window.__stackedBarTooltipBound) return;
  window.__stackedBarTooltipBound = true;

  const SENTIMENT_META = {
    pos: { label: "正面情绪", color: "#22c55e" },
    neu: { label: "中性情绪", color: "#94a3b8" },
    neg: { label: "负面情绪", color: "#ef4444" }
  };

  let tip = document.getElementById("bar-tooltip");
  if (!tip) {
    tip = document.createElement("div");
    tip.id = "bar-tooltip";
    tip.className = "bar-tooltip";
    tip.setAttribute("role", "tooltip");
    tip.setAttribute("aria-hidden", "true");
    tip.setAttribute("data-no-i18n", "true");
    document.body.appendChild(tip);
  }

  let activeSeg = null;

  function positionTooltip(e) {
    const margin = 8;
    const gap = 12;
    const rect = tip.getBoundingClientRect();
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    let left = e.clientX - rect.width / 2;
    let top = e.clientY - rect.height - gap;
    if (left < margin) left = margin;
    if (left + rect.width > vw - margin) left = Math.max(margin, vw - rect.width - margin);
    if (top < margin) top = Math.min(vh - rect.height - margin, e.clientY + gap);
    tip.style.left = `${Math.round(left)}px`;
    tip.style.top = `${Math.round(top)}px`;
  }

  function showTooltip(seg, e) {
    const key = seg.dataset.sentiment;
    const val = seg.dataset.val;
    const meta = SENTIMENT_META[key];
    if (!meta || val === undefined || val === "") return;
    if (activeSeg !== seg) {
      activeSeg = seg;
      const label = typeof t === "function" ? t(meta.label) : meta.label;
      tip.innerHTML = `<span class="bar-tooltip-dot" style="background:${meta.color};"></span><span>${label}：${val}%</span>`;
    }
    tip.classList.add("is-visible");
    tip.setAttribute("aria-hidden", "false");
    positionTooltip(e);
  }

  function hideTooltip() {
    if (!activeSeg && !tip.classList.contains("is-visible")) return;
    activeSeg = null;
    tip.classList.remove("is-visible");
    tip.setAttribute("aria-hidden", "true");
  }

  document.addEventListener("mousemove", (e) => {
    const seg = e.target && e.target.closest ? e.target.closest(".stacked-track > div[data-sentiment]") : null;
    if (seg) showTooltip(seg, e);
    else if (activeSeg) hideTooltip();
  });

  document.addEventListener("mouseout", (e) => {
    if (!activeSeg) return;
    const rel = e.relatedTarget;
    if (!rel || !rel.closest || !rel.closest(".stacked-track > div[data-sentiment]")) {
      hideTooltip();
    }
  });

  window.addEventListener("scroll", hideTooltip, true);
  window.addEventListener("blur", hideTooltip);
})();

function renderRadar() {
  const wrap = document.getElementById("radarChartWrap");
  const pk = state.park;
  const W = 330, H = 285, cx = 165, cy = 144, R = 94;
  const dims = ["排队效率", "项目演艺", "餐饮定价", "路线规划", "天气影响"];
  const allSets = [
    { key: "op", name: "海洋公园", dot: "dot-op", color: "#0055B2", vals: EXP_DATA.op.map(x => x.cScore), wvals: EXP_DATA.op.map(x => x.cWScore) },
    { key: "hkdl", name: "香港迪士尼", dot: "dot-hkdl", color: "#db2777", vals: EXP_DATA.hkdl.map(x => x.cScore), wvals: EXP_DATA.hkdl.map(x => x.cWScore) },
    { key: "us", name: "环球影城", dot: "dot-us", color: "#6366f1", vals: EXP_DATA.us.map(x => x.cScore), wvals: EXP_DATA.us.map(x => x.cWScore) },
    { key: "cl", name: "长隆", dot: "dot-cl", color: "#059669", vals: EXP_DATA.cl.map(x => x.cScore), wvals: EXP_DATA.cl.map(x => x.cWScore) }
  ];
  const sets = pk === "all" ? allSets : allSets.filter(s => s.key === pk);
  const titleEl = document.getElementById("m3RadarTitle");
  titleEl._scText = undefined;
  titleEl.textContent = pk === "all" ? "四园 5 维 LLM 加权实测雷达" : `${sets[0].name} · 5 维加权实测雷达`;
  document.getElementById("m3RadarLegend").innerHTML = sets.map(s => `<span><span class="dot ${s.dot}"></span> ${s.name}</span>`).join("");

  // Tightened scale 48..78 so differences around 60-pt redline are visually crisp
  const minS = 48, maxS = 78;
  const pt = (i, val) => {
    const ang = -Math.PI / 2 + (i * 2 * Math.PI) / dims.length;
    const clamped = Math.max(minS, Math.min(maxS, val));
    const r = ((clamped - minS) / (maxS - minS)) * R;
    return [cx + Math.cos(ang) * r, cy + Math.sin(ang) * r];
  };
  const rings = [54, 60, 68, 76].map(v => {
    const isRed = v === 60;
    const [tx, ty] = pt(0, v);
    return `<polygon points="${dims.map((_, i) => pt(i, v).map(n => n.toFixed(1)).join(",")).join(" ")}" fill="none" stroke="${isRed?"var(--neg)":"var(--border)"}" stroke-width="${isRed?1.4:1}" stroke-dasharray="${isRed?"3 3":"none"}" opacity="${isRed?0.78:1}"/>` +
      `<text x="${(tx + 4).toFixed(1)}" y="${(ty + 3).toFixed(1)}" fill="${isRed?"var(--neg)":"var(--text-subtle)"}" font-size="8.5" font-weight="${isRed?700:500}">${v}</text>`;
  }).join("");
  const axes = dims.map((lb, i) => {
    const [x, y] = pt(i, maxS);
    const ang = -Math.PI / 2 + (i * 2 * Math.PI) / dims.length;
    const lx = cx + Math.cos(ang) * (R + 22);
    const ly = cy + Math.sin(ang) * (R + 18);
    return `<line x1="${cx}" y1="${cy}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}" stroke="var(--border)"/><text x="${lx.toFixed(1)}" y="${(ly+3).toFixed(1)}" text-anchor="middle" fill="var(--text-muted)" font-size="11" font-weight="600">${lb}</text>`;
  }).join("");
  const shapes = sets.map(s => {
    const pts = s.vals.map((v, i) => pt(i, v));
    return `<polygon points="${pts.map(p => p.map(n=>n.toFixed(1)).join(",")).join(" ")}" fill="${s.color}" fill-opacity="${pk==="all"?0.12:0.24}" stroke="${s.color}" stroke-width="2.2"/>` +
      pts.map((p, i) => `<circle cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="3.6" fill="${s.color}" stroke="var(--surface)" stroke-width="1.5"><title>${s.name} · ${dims[i]}: ${s.vals[i].toFixed(1)}分 (加权 ${fmtW(s.wvals[i])})</title></circle>`).join("");
  }).join("");
  wrap.innerHTML = `<svg viewBox="0 0 ${W} ${H}" style="width:100%;max-width:350px;height:100%;">${rings}${axes}${shapes}</svg>`;
}"""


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
    # Old shape: [parkKey, park, date, title, persona, sentiment, aspect, likes, collects, comments, noteId]
    # New shape: [..., baseScore, weightedScore, isOffTopic, reason] (indices 11, 12, 13, 14)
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
    # Old shape: [parkKey, park, date, text, aspect, sentiment, likes, noteId]
    # New shape: [..., baseScore, weightedScore, isOffTopic, reason] (indices 8, 9, 10, 11)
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

    # Always source from pristine pre-M3 backup if present (idempotent reruns)
    bak_path = os.path.join(PIPE_DIR, "ocean_park_dashboard_sample_V1.pre_m3.bak.html")
    if os.path.exists(bak_path):
        html = open(bak_path, "r", encoding="utf-8").read()
    else:
        html = open(HTML_PATH, "r", encoding="utf-8").read()
        with open(bak_path, "w", encoding="utf-8") as fp:
            fp.write(html)

    # 1. Replace PARK_STATS
    html = replace_regex(
        html,
        r"const PARK_STATS = \{.*?\n\};",
        build_park_stats_js(summary),
        "PARK_STATS",
    )

    # 2. Replace EXP_DATA
    html = replace_regex(
        html,
        r"const EXP_DATA = \{.*?\n\};",
        build_exp_data_js(summary),
        "EXP_DATA",
    )

    # 3. Replace EVENTS
    html = replace_regex(
        html,
        r"const EVENTS = \[.*?\n\];",
        EVENTS_JS,
        "EVENTS",
    )

    # 4. Replace SLIDES
    html = replace_regex(
        html,
        r"const SLIDES = \[.*?\n\];",
        SLIDES_JS,
        "SLIDES",
    )

    # 5. Replace renderOverviewInsights
    html = replace_regex(
        html,
        r"function renderOverviewInsights\(\) \{.*?\n\}\n\nfunction renderExperienceList",
        NEW_RENDER_OV_INSIGHTS + "\n\nfunction renderExperienceList",
        "renderOverviewInsights",
    )

    # 6. Replace renderExperienceList + renderRadar
    html = replace_regex(
        html,
        r"function renderExperienceList\(targetId\) \{.*?\n\}\n\nfunction renderPersonaView",
        NEW_RENDER_EXP_AND_RADAR + "\n\nfunction renderPersonaView",
        "renderExperienceList+renderRadar",
    )

    # 7. Update RAW_POSTS & RAW_COMMENTS with LLM scores/aspects/reasons
    html, neg_cmt_cnt = sync_raw_arrays(html, scored_rows)

    # 8. Update voice table negative tab count & add LLM score/reason display in Voice Table
    html = replace_regex(
        html,
        r'<button class="seg-btn" data-vtype="neg">高赞吐槽/负面 \(\d+\)</button>',
        f'<button class="seg-btn" data-vtype="neg">高赞吐槽/负面 ({neg_cmt_cnt})</button>',
        "voiceTypeSwitcher neg count",
    )

    # Add weighted_score sort option
    html = replace_exact(
        html,
        """              <select class="sort-select" id="voiceSort">
                <option value="likes">按点赞数 ↓</option>
                <option value="collects">按收藏数 ↓ (帖文)</option>
                <option value="date">按最新日期 ↓</option>
              </select>""",
        """              <select class="sort-select" id="voiceSort">
                <option value="likes">按点赞数 ↓</option>
                <option value="collects">按收藏数 ↓ (帖文)</option>
                <option value="wscore_asc">按加权情绪 ↑ (最负优先)</option>
                <option value="wscore_desc">按加权情绪 ↓ (最正优先)</option>
                <option value="date">按最新日期 ↓</option>
              </select>""",
        "voiceSort options",
    )

    # Update getFilteredVoices sorting + renderVoiceTable to show LLM base/weighted score & reason
    old_voice_fns = """function getFilteredVoices() {
  const pk = state.park;
  const q = state.search.trim().toLowerCase();
  if (state.voiceType === "posts") {
    let rows = RAW_POSTS.filter(r =>
      (pk === "all" || r[0] === pk) &&
      (state.sentiment === "all" || r[5] === state.sentiment) &&
      (!q || (r[1] + " " + r[3] + " " + r[4] + " " + r[6]).toLowerCase().includes(q))
    );
    if (state.voiceSort === "date") rows.sort((a, b) => (b[2] || "").localeCompare(a[2] || ""));
    else if (state.voiceSort === "collects") rows.sort((a, b) => b[8] - a[8] || b[7] - a[7]);
    else rows.sort((a, b) => b[7] - a[7] || b[8] - a[8]);
    return rows;
  } else {
    let rows = RAW_COMMENTS.filter(r =>
      (pk === "all" || r[0] === pk) &&
      (state.voiceType === "neg" ? r[5] === "负面" : (state.sentiment === "all" || r[5] === state.sentiment)) &&
      (!q || (r[1] + " " + r[3] + " " + r[4]).toLowerCase().includes(q))
    );
    if (state.voiceSort === "date") rows.sort((a, b) => (b[2] || "").localeCompare(a[2] || ""));
    else rows.sort((a, b) => b[6] - a[6]);
    return rows;
  }
}

function renderVoiceTable() {
  const thead = document.getElementById("voiceThead");
  const tbody = document.getElementById("voiceTbody");
  const rows = getFilteredVoices();
  const totalPages = Math.max(1, Math.ceil(rows.length / state.pageSize));
  if (state.voicePage > totalPages) state.voicePage = 1;
  const slice = rows.slice((state.voicePage - 1) * state.pageSize, state.voicePage * state.pageSize);
  const parkTag = (k) => (k === "hkdl" ? "tag-rose" : k === "us" ? "tag-indigo" : k === "cl" ? "tag-green" : "tag-blue");
  const sentTag = (s) => (s === "正面" ? "tag-green" : s === "负面" ? "tag-red" : "tag-muted");

  const linkCell = (nid) => {
    const url = nid && NOTE_URLS[nid];
    return url
      ? `<a class="post-link-btn" href="${escHtml(url)}" target="_blank" rel="noopener noreferrer" title="打开小红书原帖">查看原帖 ↗</a>`
      : `<span class="tag tag-muted">待接入</span>`;
  };

  if (state.voiceType === "posts") {
    thead.innerHTML = `<tr><th>园区</th><th>日期</th><th>小红书帖文标题</th><th>主客群</th><th>体验维度</th><th>情绪</th><th>赞 / 藏 / 评</th><th>帖文链接</th></tr>`;
    tbody.innerHTML = slice.length ? slice.map(r => `<tr>
      <td style="white-space:nowrap;"><span class="tag ${parkTag(r[0])}">${escHtml(r[1])}</span></td>
      <td style="white-space:nowrap;color:var(--text-muted);">${escHtml(r[2])}</td>
      <td><strong>${escHtml(r[3])}</strong></td>
      <td style="white-space:nowrap;">${escHtml(r[4])}</td>
      <td style="color:var(--text-muted);white-space:nowrap;">${escHtml(r[6])}</td>
      <td><span class="tag ${sentTag(r[5])}">${escHtml(r[5])}</span></td>
      <td style="white-space:nowrap;font-variant-numeric:tabular-nums;">${r[7].toLocaleString()} / ${r[8].toLocaleString()} / ${r[9].toLocaleString()}</td>
      <td style="white-space:nowrap;">${linkCell(r[10])}</td>
    </tr>`).join("") : `<tr><td colspan="8" style="text-align:center;color:var(--text-muted);padding:24px;">当前筛选条件下无匹配记录</td></tr>`;
  } else {
    thead.innerHTML = `<tr><th>园区</th><th>日期</th><th>小红书原声评论</th><th>体验维度</th><th>情绪</th><th>点赞</th><th>帖文链接</th></tr>`;
    tbody.innerHTML = slice.length ? slice.map(r => `<tr>
      <td style="white-space:nowrap;"><span class="tag ${parkTag(r[0])}">${escHtml(r[1])}</span></td>
      <td style="white-space:nowrap;color:var(--text-muted);">${escHtml(r[2])}</td>
      <td>${escHtml(r[3])}</td>
      <td style="color:var(--text-muted);white-space:nowrap;">${escHtml(r[4])}</td>
      <td><span class="tag ${sentTag(r[5])}">${escHtml(r[5])}</span></td>
      <td style="white-space:nowrap;"><span class="tag ${r[5]==="负面"?"tag-red":"tag-muted"}">👍 ${r[6].toLocaleString()}</span></td>
      <td style="white-space:nowrap;">${linkCell(r[7])}</td>
    </tr>`).join("") : `<tr><td colspan="7" style="text-align:center;color:var(--text-muted);padding:24px;">当前筛选条件下无匹配记录</td></tr>`;
  }"""

    new_voice_fns = """function getFilteredVoices() {
  const pk = state.park;
  const q = state.search.trim().toLowerCase();
  if (state.voiceType === "posts") {
    let rows = RAW_POSTS.filter(r =>
      (pk === "all" || r[0] === pk) &&
      (state.sentiment === "all" || r[5] === state.sentiment) &&
      (!q || (r[1] + " " + r[3] + " " + r[4] + " " + r[6] + " " + (r[14] || "")).toLowerCase().includes(q))
    );
    if (state.voiceSort === "date") rows.sort((a, b) => (b[2] || "").localeCompare(a[2] || ""));
    else if (state.voiceSort === "collects") rows.sort((a, b) => b[8] - a[8] || b[7] - a[7]);
    else if (state.voiceSort === "wscore_asc") rows.sort((a, b) => (a[12] ?? 0) - (b[12] ?? 0));
    else if (state.voiceSort === "wscore_desc") rows.sort((a, b) => (b[12] ?? 0) - (a[12] ?? 0));
    else rows.sort((a, b) => b[7] - a[7] || b[8] - a[8]);
    return rows;
  } else {
    let rows = RAW_COMMENTS.filter(r =>
      (pk === "all" || r[0] === pk) &&
      (state.voiceType === "neg" ? r[5] === "负面" : (state.sentiment === "all" || r[5] === state.sentiment)) &&
      (!q || (r[1] + " " + r[3] + " " + r[4] + " " + (r[11] || "")).toLowerCase().includes(q))
    );
    if (state.voiceSort === "date") rows.sort((a, b) => (b[2] || "").localeCompare(a[2] || ""));
    else if (state.voiceSort === "wscore_asc") rows.sort((a, b) => (a[9] ?? 0) - (b[9] ?? 0));
    else if (state.voiceSort === "wscore_desc") rows.sort((a, b) => (b[9] ?? 0) - (a[9] ?? 0));
    else rows.sort((a, b) => b[6] - a[6]);
    return rows;
  }
}

function renderVoiceTable() {
  const thead = document.getElementById("voiceThead");
  const tbody = document.getElementById("voiceTbody");
  const rows = getFilteredVoices();
  const totalPages = Math.max(1, Math.ceil(rows.length / state.pageSize));
  if (state.voicePage > totalPages) state.voicePage = 1;
  const slice = rows.slice((state.voicePage - 1) * state.pageSize, state.voicePage * state.pageSize);
  const parkTag = (k) => (k === "hkdl" ? "tag-rose" : k === "us" ? "tag-indigo" : k === "cl" ? "tag-green" : "tag-blue");
  const sentTag = (s) => (s === "正面" ? "tag-green" : s === "负面" ? "tag-red" : "tag-muted");

  const linkCell = (nid) => {
    const url = nid && NOTE_URLS[nid];
    return url
      ? `<a class="post-link-btn" href="${escHtml(url)}" target="_blank" rel="noopener noreferrer" title="打开小红书原帖">查看原帖 ↗</a>`
      : `<span class="tag tag-muted">待接入</span>`;
  };

  if (state.voiceType === "posts") {
    thead.innerHTML = `<tr><th>园区</th><th>日期</th><th>小红书帖文标题（附 LLM 判断依据）</th><th>主客群</th><th>体验维度</th><th>情绪 / 加权分</th><th>赞 / 藏 / 评</th><th>帖文链接</th></tr>`;
    tbody.innerHTML = slice.length ? slice.map(r => `<tr>
      <td style="white-space:nowrap;"><span class="tag ${parkTag(r[0])}">${escHtml(r[1])}</span></td>
      <td style="white-space:nowrap;color:var(--text-muted);">${escHtml(r[2])}</td>
      <td><strong>${escHtml(r[3])}</strong>${r[14] ? `<div style="font-size:11px;color:var(--text-subtle);margin-top:2px;">LLM: ${escHtml(r[14])}</div>` : ""}</td>
      <td style="white-space:nowrap;">${escHtml(r[4])}</td>
      <td style="color:var(--text-muted);white-space:nowrap;">${escHtml(r[6])}</td>
      <td style="white-space:nowrap;"><span class="tag ${sentTag(r[5])}">${escHtml(r[5])} ${fmtW(r[11])}</span><div style="font-size:10.5px;color:var(--text-subtle);margin-top:2px;">加权 ${fmtW(r[12])}</div></td>
      <td style="white-space:nowrap;font-variant-numeric:tabular-nums;">${r[7].toLocaleString()} / ${r[8].toLocaleString()} / ${r[9].toLocaleString()}</td>
      <td style="white-space:nowrap;">${linkCell(r[10])}</td>
    </tr>`).join("") : `<tr><td colspan="8" style="text-align:center;color:var(--text-muted);padding:24px;">当前筛选条件下无匹配记录</td></tr>`;
  } else {
    thead.innerHTML = `<tr><th>园区</th><th>日期</th><th>小红书原声评论（附 LLM 判断依据）</th><th>体验维度</th><th>情绪 / 加权分</th><th>点赞</th><th>帖文链接</th></tr>`;
    tbody.innerHTML = slice.length ? slice.map(r => `<tr>
      <td style="white-space:nowrap;"><span class="tag ${parkTag(r[0])}">${escHtml(r[1])}</span></td>
      <td style="white-space:nowrap;color:var(--text-muted);">${escHtml(r[2])}</td>
      <td>${escHtml(r[3])}${r[11] ? `<div style="font-size:11px;color:var(--text-subtle);margin-top:2px;">LLM: ${escHtml(r[11])}</div>` : ""}</td>
      <td style="color:var(--text-muted);white-space:nowrap;">${escHtml(r[4])}</td>
      <td style="white-space:nowrap;"><span class="tag ${sentTag(r[5])}">${escHtml(r[5])} ${fmtW(r[8])}</span><div style="font-size:10.5px;color:var(--text-subtle);margin-top:2px;">加权 ${fmtW(r[9])}</div></td>
      <td style="white-space:nowrap;"><span class="tag ${r[5]==="负面"?"tag-red":"tag-muted"}">👍 ${r[6].toLocaleString()}</span></td>
      <td style="white-space:nowrap;">${linkCell(r[7])}</td>
    </tr>`).join("") : `<tr><td colspan="7" style="text-align:center;color:var(--text-muted);padding:24px;">当前筛选条件下无匹配记录</td></tr>`;
  }"""

    html = replace_exact(html, old_voice_fns, new_voice_fns, "voice table functions")

    # 9. Update Audit Drawer Section 2 (methodology disclosure)
    old_audit_sec2 = """    <div class="drawer-section">
      <h4>2. 体验评分公式与 60 分管理红线</h4>
      <div>• <strong>百分制得分</strong>：<code>Score = (正面% × 100 + 中性% × 60 + 负面% × 20)</code>，满分 100，60 分为管理红线。<br/>• <strong>预期 vs 实测落差</strong>：上条为小红书种草帖文情绪（预期），下条为评论区游客反馈（实测），<code>落差 = 实测分 - 预期分</code>。<br/>• <strong>MECE 客群分类</strong>：正交划分为五大互斥主客群（亲子家庭 / 暴走式游玩 / 打卡出片 / 长辈同行 / 泛大众），并统计跨城渗透率与三段式星期分布。</div>
    </div>"""

    new_audit_sec2 = """    <div class="drawer-section">
      <h4>2. 游客满意度评分、互动对数加权与 60 分及格线公式</h4>
      <div style="display:flex;flex-direction:column;gap:6px;line-height:1.55;">
        <div><strong>1. 数据预处理：</strong>汇总四园原始样本 <strong>20,229 条</strong>，剔除 <strong>2,339 条</strong>广告/代购/无关噪音（11.6%），保留 <strong>17,890 条</strong>有效样本（1,902 帖 = 种草预期；15,988 评 = 入园实测）。</div>
        <div><strong>2. LLM 情绪打分：</strong>基于 Antigravity 模型逐条识别粤语/网络用语、反讽及“先夸后贬”转折句式，归入 5 大体验维度并输出情绪极性、<code>base_score ∈ [-1.00, +1.00]</code> 与归因短语。</div>
        <div><strong>3. 互动对数加权：</strong>参考欧洲央行（ECB WP 3276）对数阻尼法，帖文 <code>W = 1 + ln(1 + likes) + ln(1 + 1.5 × collects)</code>，评论 <code>W = 1 + ln(1 + likes)</code>；单条加权分 <code>= base_score × W</code>。</div>
        <div style="background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:9px 12px;margin:2px 0;">
          <div style="font-weight:700;color:var(--primary);margin-bottom:4px;">4. 条形图占比公式（100% 堆叠加权声量比）</div>
          <div style="font-size:12.5px;color:var(--text);">预期条（帖）与实测条（评）中的<span style="color:var(--pos);font-weight:600;">绿（正）</span>、<span style="color:var(--text-muted);font-weight:600;">灰（中）</span>、<span style="color:var(--neg);font-weight:600;">红（负）</span>并非简单条数比，而是互动对数加权声量占比：</div>
          <div style="background:var(--surface-2);border:1px solid var(--border);border-radius:6px;padding:6px 10px;margin:6px 0;text-align:center;font-size:12px;font-weight:600;color:var(--text);">
            某情感加权声量占比 = [ Σ(该情感样本权重 W) / Σ(该维度全部有效样本权重 W) ] × 100%
          </div>
          <div style="font-size:12px;color:var(--text-muted);">示例：1 条千赞差评（<code>W ≈ 7.9</code>）与 1 条 0 赞好评（<code>W = 1.0</code>），加权后为 <strong>89% / 11%</strong>（而非条数比 50% / 50%），既凸显高赞痛点又防止单条爆款淹没普通声音。</div>
        </div>
        <div><strong>5. 情绪得分与落差公式：</strong>维度加权均分 <code>w_avg = Σ(base_score × W) / Σ(W)</code>；百分制 <code>满意度得分 = 60 + 40 × w_avg</code>（<code>-1.00 → 20分</code>、<code>0.00 → 60分及格线</code>、<code>+1.00 → 100分</code>）；<code>心理落差 = 评论实测分 − 帖文预期分</code>。</div>
        <div><strong>6. “赞 / 槽”计算规则：</strong>将同维度正/负归因短语按“<strong>具体设施 + 情绪词</strong>”做同义归并，按簇内累计权重 <code>Σ(1 + ln(1 + likes))</code> 降序排列，提取各维度 <strong>Top 2–3</strong> 代表性亮点与痛点。</div>
        <div><strong>• 附：客群互斥归类：</strong>每篇帖文仅归入最主要的 1 类（亲子家庭 / 暴走式游玩 / 打卡出片 / 长辈同行），不重复统计。</div>
      </div>
    </div>"""
    html = replace_exact(html, old_audit_sec2, new_audit_sec2, "Audit drawer section 2")

    # 10. Update M4 weather static fallback note & M3 radar subtitle & banner pill
    html = replace_exact(
        html,
        """1. 环球影城小红书实测显示，阴雨与降温直接击穿天气红线（<strong>58.7 分</strong>，落差 -14.0）；海洋公园须将 HKO 预报嵌入日常排班与 App 推送。<br/>""",
        """1. 全量 LLM 加权实测显示，恶劣天气直接击穿三大竞品红线（环球 <strong>58.0 分</strong> / 长隆 <strong>58.0 分</strong> / 港迪 <strong>58.2 分</strong>），而海洋公园室内展馆缓冲稳守 <strong>60.9 分</strong>（+0.02）；须将 HKO 预报嵌入日常排班与 App 推送。<br/>""",
        "M4 weather advice line 1",
    )
    html = replace_exact(
        html,
        '<div class="card-desc">虚线红圈为 60 分管理红线</div>',
        '<div class="card-desc">虚线红圈为 60 分红线（加权分 0.00）；悬停顶点查看原始加权分</div>',
        "M3 radar card desc",
    )
    html = replace_exact(
        html,
        '<span class="tag tag-lime">小红书 100% 实测 · 1,976 帖 / 18,253 评</span>',
        '<span class="tag tag-lime">20,229条 LLM加权 (17,890有效)</span>',
        "Top provenance banner pill",
    )

    # 11. Slightly widen score-box column in .exp-row CSS + compact voice table cell padding for 1440px fit
    html = replace_exact(
        html,
        "grid-template-columns: minmax(128px, 1.15fr) minmax(168px, 1.9fr) minmax(90px, 0.78fr) minmax(136px, 1.25fr);",
        "grid-template-columns: minmax(138px, 1.2fr) minmax(164px, 1.75fr) minmax(108px, 0.92fr) minmax(140px, 1.25fr);",
        "exp-row grid template",
    )
    html = replace_exact(
        html,
        "th { background: var(--surface-2); color: var(--text-muted); font-weight: 650; text-align: left; padding: 9px 12px; border-bottom: 1px solid var(--border); white-space: nowrap; }\n  td { padding: 9px 12px; border-bottom: 1px solid var(--border); vertical-align: middle; }",
        "th { background: var(--surface-2); color: var(--text-muted); font-weight: 650; text-align: left; padding: 8px 9px; border-bottom: 1px solid var(--border); white-space: nowrap; }\n  td { padding: 8px 9px; border-bottom: 1px solid var(--border); vertical-align: middle; }",
        "compact table cell padding",
    )

    with open(HTML_PATH, "w", encoding="utf-8") as fp:
        fp.write(html)
    print(f"Successfully updated {HTML_PATH} ({len(html):,} chars)")


if __name__ == "__main__":
    main()
