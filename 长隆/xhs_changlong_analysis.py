#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
长隆主题乐园小红书舆情分析、简/粤双语四宫格高清看板与动态 Excel 看板流水线
（长隆专属词库 + 模块三方案 A 加权 + 占比堆叠条形图 + 得分居中 + 赞槽右侧单列左对齐 + 四宫格等高对齐）
依赖：仅 Python 3.9+ 标准库 + 无头 Chrome/Chromium（或 Edge / wkhtmltoimage）
"""

import csv
import datetime
import glob
import html
import json
import math
import os
import random
import re
import shutil
import struct
import subprocess
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict

# ==============================================================================
# 0. 全局配置与 2026 日历假期字典
# ==============================================================================
POSTS_XLSX = "all_contents_dedup.xlsx"
COMMENTS_XLSX = "all_comments_dedup.xlsx"

OUT_POSTS_CSV = "cleaned_chimelong_posts.csv"
OUT_COMMENTS_CSV = "cleaned_chimelong_comments.csv"
OUT_SAMPLE_CSV = "sentiment_validation_sample_50.csv"
OUT_PNG_SC = "dashboard_chimelong_sc.png"
OUT_PNG_HK = "dashboard_chimelong_hk.png"
OUT_XLSX = "ThemePark_XHS_Analytics_Dashboard_2026.xlsx"

PUBLIC_HOLIDAYS_2026 = {
    "2026-01-01", "2026-01-02", "2026-01-03",
    "2026-02-15", "2026-02-16", "2026-02-17", "2026-02-18",
    "2026-02-19", "2026-02-20", "2026-02-21", "2026-02-22", "2026-02-23",
    "2026-04-04", "2026-04-05", "2026-04-06",
    "2026-05-01", "2026-05-02", "2026-05-03", "2026-05-04", "2026-05-05",
    "2026-06-19", "2026-06-20", "2026-06-21",
    "2026-09-25", "2026-09-26", "2026-09-27",
    "2026-10-01", "2026-10-02", "2026-10-03", "2026-10-04",
    "2026-10-05", "2026-10-06", "2026-10-07",
}
MAKEUP_WORKDAYS_2026 = {
    "2026-01-04", "2026-02-14", "2026-02-28", "2026-05-09", "2026-09-20", "2026-10-10"
}


# ==============================================================================
# 1. 纯标准库 XLSX 读取与时间/数值/文本清洗器
# ==============================================================================
def read_xlsx_records(filepath):
    with zipfile.ZipFile(filepath, "r") as z:
        shared_strings = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root:
                shared_strings.append("".join(si.itertext()))

        sheet_xml = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
        ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        rows = sheet_xml.findall(".//m:sheetData/m:row", ns)

        def col_to_idx(ref):
            m = re.match(r"([A-Z]+)", ref)
            idx = 0
            for ch in m.group(1):
                idx = idx * 26 + (ord(ch) - 64)
            return idx - 1

        matrix = []
        for r in rows:
            row_map = {}
            for c in r.findall("m:c", ns):
                idx = col_to_idx(c.attrib["r"])
                t = c.attrib.get("t")
                v = c.find("m:v", ns)
                val = v.text if v is not None else ""
                if t == "s" and val != "":
                    val = shared_strings[int(val)]
                elif t == "inlineStr":
                    val = "".join(c.itertext())
                row_map[idx] = val
            if row_map:
                max_c = max(row_map.keys())
                matrix.append([row_map.get(i, "") for i in range(max_c + 1)])

    if not matrix:
        return []
    headers = [h.strip() for h in matrix[0]]
    return [{headers[i]: (row[i] if i < len(row) else "") for i in range(len(headers))} for row in matrix[1:]]


def parse_timestamp(raw):
    if raw is None:
        return None
    s = str(raw).strip()
    if not s:
        return None
    try:
        num = float(s)
        if num > 1e11:
            return datetime.datetime.fromtimestamp(num / 1000.0)
        elif num > 1e8:
            return datetime.datetime.fromtimestamp(num)
        elif 20000 < num < 80000:
            return datetime.datetime(1899, 12, 30) + datetime.timedelta(days=num)
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%Y/%m/%d %H:%M:%S"):
        try:
            return datetime.datetime.strptime(s[:19], fmt)
        except ValueError:
            continue
    return None


def parse_cn_number(raw):
    if raw is None:
        return 0
    s = str(raw).strip().replace(",", "").replace("+", "")
    if not s or s == "-":
        return 0
    try:
        if "万" in s:
            return int(round(float(s.replace("万", "")) * 10000))
        if "亿" in s:
            return int(round(float(s.replace("亿", "")) * 100000000))
        if s.lower().endswith("w"):
            return int(round(float(s[:-1]) * 10000))
        if s.lower().endswith("k"):
            return int(round(float(s[:-1]) * 1000))
        return int(round(float(s)))
    except ValueError:
        return 0


def clean_text_and_emojis(raw):
    if not raw:
        return "", ""
    txt = html.unescape(str(raw))
    emojis = re.findall(r"\[([^\[\]\s]{1,12}R)\]", txt)
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = re.sub(r"https?://\S+", " ", txt)
    txt = re.sub(r"#([^#\[\]]+)\[话题\]#", r" \1 ", txt)
    txt = re.sub(r"\[[^\[\]\s]{1,12}R\]", " ", txt)
    txt = re.sub(r"[^\w\u4e00-\u9fff，。！？、；：""''（）()【】《》·~%+-]", " ", txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt, "|".join(dict.fromkeys(emojis))


def detect_chimelong_zone(text, kw=""):
    full = f"{kw} {text}"
    if any(k in full for k in ["海洋王国", "鲸鲨馆", "白鲸剧场", "海豚剧场", "企鹅酒店", "飞船乐园", "飞船酒店", "横琴湾", "珠海长隆", "横琴长隆"]):
        if "飞船乐园" in full or "飞船酒店" in full:
            return "珠海长隆·飞船乐园"
        return "珠海长隆·海洋王国"
    if any(k in full for k in ["野生动物世界", "长隆酒店", "熊猫酒店", "香江酒店", "小火车", "缆车", "熊猫", "长颈鹿", "考拉"]):
        return "广州长隆·野生动物世界"
    if any(k in full for k in ["欢乐世界", "垂直过山车", "火箭过山车"]):
        return "广州长隆·欢乐世界"
    if any(k in full for k in ["大马戏", "马戏酒店", "萌宠乐园"]):
        return "广州长隆·大马戏"
    if any(k in full for k in ["水上乐园"]):
        return "广州长隆·水上乐园"
    return "广州长隆·综合" if "广州长隆" in full else "长隆·泛提及"


def classify_weekday_3tier(dt):
    wd = dt.weekday()
    if wd in (1, 2, 3):
        return "周二-四错峰"
    if wd in (0, 4):
        return "周一/五衔接"
    return "周末(六-日)"


def classify_calendar_2026(dt):
    ds = dt.strftime("%Y-%m-%d")
    if ds in PUBLIC_HOLIDAYS_2026:
        return "公共节假日"
    if ds in MAKEUP_WORKDAYS_2026:
        return "大陆调休补班日"
    if dt.month in (7, 8):
        return "暑期假期(7-8月)"
    if (dt.month == 10 and dt.day >= 20) or dt.month == 11:
        return "秋假窗口(10月下旬-11月)"
    if dt.weekday() in (5, 6):
        return "常规周末"
    return "常规工作日"


# ==============================================================================
# 2. 长隆专属情感词典、客群词典、游前动因词典与园内体验设施词典
# ==============================================================================
POS_WORDS = {
    "好玩": 1.2, "值得": 1.3, "推荐": 1.2, "绝美": 1.4, "出片": 1.2, "刺激": 1.1,
    "震撼": 1.3, "丝滑": 1.3, "不排队": 1.5, "不用排队": 1.5, "秒进": 1.4, "开心": 1.1,
    "快乐": 1.1, "惊喜": 1.2, "贴心": 1.2, "方便": 1.0, "好看": 1.1, "精彩": 1.2,
    "二刷": 1.3, "三刷": 1.3, "治愈": 1.2, "神仙": 1.2, "赞": 1.0, "喜欢": 1.0,
    "爱了": 1.2, "真香": 1.3, "一发入魂": 1.3, "必玩": 1.2, "超值": 1.3, "流畅": 1.1,
    "舒服": 1.1, "省心": 1.2
}
NEG_WORDS = {
    "排队": -0.9, "排死": -1.6, "避雷": -1.8, "踩雷": -1.7, "难吃": -1.6, "贵": -1.1,
    "刺客": -1.7, "坑": -1.6, "后悔": -1.6, "差评": -1.8, "崩溃": -1.5, "累死": -1.4,
    "暴晒": -1.2, "下雨": -0.8, "暴雨": -1.1, "停运": -1.5, "故障": -1.5, "服务差": -1.7,
    "态度差": -1.7, "混乱": -1.4, "拥挤": -1.3, "人山人海": -1.3, "可怜": -1.2,
    "难过": -1.2, "失望": -1.5, "不值": -1.5, "劝退": -1.6, "无语": -1.3, "恶心": -1.7,
    "臭": -1.4, "脏": -1.4, "老旧": -1.2, "冷死": -1.3
}
NEG_EMOJIS = {"失望R", "生气R", "大哭R", "流泪R", "裂开R", "吐R", "撇嘴R", "白眼R", "抓狂R", "哭惹R"}
POS_EMOJIS = {"赞R", "爱心R", "哇R", "开心R", "偷笑R", "飞吻R", "鼓掌R", "庆祝R", "打卡R", "星R"}


def analyze_sentiment(text, emojis_str):
    score = 0.0
    for w, val in POS_WORDS.items():
        if w in text:
            score += val
    for w, val in NEG_WORDS.items():
        if w in text:
            score += val
    for em in emojis_str.split("|"):
        if em in POS_EMOJIS:
            score += 0.8
        elif em in NEG_EMOJIS:
            score -= 0.9

    if re.search(r"(不|没|一点也不)(好玩|值得|推荐|方便|好吃)", text):
        score -= 1.8
    if re.search(r"(不用|无需|几乎不|没怎么)排队", text):
        score += 1.6

    norm = max(-1.0, min(1.0, math.tanh(score / 2.2)))
    if norm >= 0.18:
        label = "正面"
    elif norm <= -0.18:
        label = "负面"
    else:
        label = "中性"
    return label, round(norm, 4)


PERSONA_RULES = {
    "亲子家庭": [
        "带娃", "亲子", "宝宝", "小朋友", "儿童", "身高", "童车", "婴儿车", "推车",
        "几岁", "3岁", "三岁", "免门票", "小学生", "幼儿园", "遛娃", "卡卡虎", "具身机器人", "海洋球"
    ],
    "长辈同行": [
        "父母", "老人", "长辈", "爸妈", "爷爷", "奶奶", "外公", "外婆", "轮椅", "带爸妈", "带老人", "孝亲"
    ],
    "暴走式游玩": [
        "顶门", "冲", "单人通道", "邪修", "动线", "顺时针", "逆时针", "二刷", "三刷", "刷园",
        "特种兵", "全刷", "刷遍", "垂直过山车", "过山车", "雨林升降塔", "抢券", "一发入魂"
    ],
    "打卡出片": [
        "情侣", "闺蜜", "穿搭", "出片", "机位", "拍照", "写真", "发箍", "盲盒", "水杯",
        "甜品", "美食打卡", "氛围感", "仪式感", "约会", "美照", "鲸鲨馆", "烟花"
    ],
}
GENERAL_AUDIENCE_KWS = [
    "攻略", "一日游", "两日游", "门票", "怎么去", "几点开", "开园", "排队",
    "好玩", "推荐", "避雷", "长隆", "动物园", "动物", "海洋", "酒店", "年卡"
]

CROSS_BORDER_KWS = [
    "高铁", "航班", "飞机", "签证", "港澳通行证", "通关", "过关", "横琴口岸",
    "企鹅酒店", "飞船酒店", "横琴湾", "长隆酒店", "熊猫酒店", "香江酒店", "马戏酒店",
    "酒店", "住宿", "民宿", "行李寄存", "接驳车", "摆渡车", "跨城", "外地", "周末游",
    "异地", "跨省", "外省", "省外", "行李", "自驾", "跨城游"
]


def classify_persona_mece(text):
    hits = {k: sum(1 for kw in kws if kw in text) for k, kws in PERSONA_RULES.items()}
    is_cross = any(kw in text for kw in CROSS_BORDER_KWS)
    is_general_tag = any(kw in text for kw in GENERAL_AUDIENCE_KWS)

    if hits["亲子家庭"] > 0 and hits["亲子家庭"] >= hits["长辈同行"]:
        main_p = "亲子家庭"
    elif hits["长辈同行"] > 0:
        main_p = "长辈同行"
    elif hits["暴走式游玩"] > 0 or hits["打卡出片"] > 0:
        main_p = "暴走式游玩" if hits["暴走式游玩"] >= hits["打卡出片"] else "打卡出片"
    else:
        main_p = "未识别"
    return main_p, is_cross, is_general_tag



PRE_VISIT_RULES = {
    "1.1 海洋/野生动物与演艺IP吸引力": [
        "鲸鲨", "鲸鲨馆", "白鲸", "白鲸剧场", "海豚", "海豚剧场", "海狮", "虎鲸", "北极熊", "企鹅",
        "熊猫", "长颈鹿", "考拉", "大象", "大马戏", "烟花", "巡游", "夜光大巡游", "水上飞人", "卡卡虎"
    ],
    "1.2 出片机位、主题美食与文创仪式感": [
        "出片", "拍照", "机位", "盲盒", "水杯", "发箍", "餐厅", "自助餐", "海洋大街", "美食", "仪式感"
    ],
    "1.3 秋假/暑期/节庆限定与机器人新玩法": [
        "秋假", "暑期", "节庆", "限定", "夜场", "具身机器人", "新上", "3岁", "三岁", "免门票"
    ],
    "1.4 错峰动线、年卡回本与高性价比": [
        "错峰", "人少", "不用排队", "顺时针", "逆时针", "年卡", "回本", "性价比", "省钱", "攻略"
    ],
    "2.1 场次时间、身高/免票规则与路线信息差": [
        "演出时间", "几点", "场次", "身高", "免门票", "单人通道", "顶门", "路线", "怎么走", "规则", "抢座"
    ],
    "2.2 价格敏感与酒店/餐饮/文创“刺客”落差": [
        "贵", "刺客", "物价", "门票", "自助餐", "水杯", "盲盒", "雨衣", "不值", "老旧", "比价"
    ],
    "2.3 排队时长、动物状态争议与暴走体力消耗": [
        "排队", "人多", "人山人海", "累", "暴走", "走断腿", "可怜", "难过", "晒", "下雨"
    ],
    "3.1 住玩酒店套票/年卡/接驳车/童车升级": [
        "企鹅酒店", "飞船酒店", "横琴湾", "长隆酒店", "熊猫酒店", "香江酒店", "酒店", "套票", "年卡", "优速通", "接驳车", "摆渡车", "童车", "推车"
    ],
}

CONSULT_BOTTLENECKS = {
    "择期人流、演出场次与开园时间": ["排队", "等多久", "人多吗", "几点开", "开园", "几号去", "哪天去", "演出", "几点开始", "烟花"],
    "酒店套票、年卡回本与优速通选购": ["酒店", "企鹅", "飞船", "年卡", "优速通", "早享", "买不买", "值不值得", "套票"],
    "3岁免票/身高限制与剧场抢座规则": ["身高", "几岁", "3岁", "三岁", "免票", "抢座", "座位", "预约", "规则", "入园"],
    "餐饮推荐、自带食品、雨衣与童车租赁": ["吃什么", "餐厅", "自助餐", "自带", "水", "童车", "推车", "雨衣", "寄存", "安检"],
}

EXPERIENCE_DIMS = [
    (
        "1. 排队体验与预约效率",
        ["排队", "预约", "速通", "优速通", "单人通道", "顶门", "抢座", "提前", "等候", "分钟", "小时"],
        ["鲸鲨馆", "白鲸剧场", "海豚剧场", "大马戏", "垂直过山车", "过山车", "小火车", "缆车"]
    ),
    (
        "2. 热门项目与演艺体验",
        ["过山车", "垂直过山车", "烟花", "巡游", "大马戏", "鲸鲨", "白鲸", "海豚", "海狮", "虎鲸", "北极熊", "企鹅", "熊猫", "长颈鹿", "考拉", "卡卡虎", "机器人", "刺激", "精彩"],
        ["垂直过山车", "烟花", "巡游", "大马戏", "鲸鲨馆", "白鲸剧场", "小火车", "缆车"]
    ),
    (
        "3. 餐饮/纪念品服务与定价",
        ["吃", "餐", "自助餐", "海洋大街", "美食", "水", "盲盒", "水杯", "发箍", "雨衣", "酒店", "企鹅酒店", "飞船酒店", "横琴湾", "熊猫酒店", "贵", "刺客", "难吃", "服务"],
        ["自助餐", "海洋大街", "盲盒", "水杯", "雨衣", "企鹅酒店", "飞船酒店", "横琴湾"]
    ),
    (
        "4. 游园路线规划",
        ["路线", "动线", "顺时针", "逆时针", "攻略", "接驳车", "摆渡车", "童车", "推车", "身高", "免票", "3岁", "三岁", "步行"],
        ["小火车", "缆车", "接驳车", "童车", "推车", "飞船乐园", "海洋王国"]
    ),
    (
        "5. 天气与季节影响",
        ["天气", "下雨", "暴雨", "晴天", "暴晒", "热", "冷", "冷死", "降温", "秋假", "暑期", "室内"],
        ["飞船乐园", "鲸鲨馆", "大马戏", "雨衣", "童车", "烟花"]
    ),
]


def calc_post_weight_a(post_item):
    lk = max(0, int(post_item.get("liked_count", 0)))
    cl = max(0, int(post_item.get("collected_count", 0)))
    return 1.0 + math.log1p(lk + 1.5 * cl)


def calc_comm_weight_a(comm_item):
    lk = max(0, int(comm_item.get("like_count", 0)))
    return 1.0 + math.log1p(lk)


def calc_weighted_score_a(items, kind="post"):
    if not items:
        return 60.0
    score_map = {"正面": 100.0, "中性": 60.0, "负面": 20.0}
    wts = [calc_post_weight_a(x) if kind == "post" else calc_comm_weight_a(x) for x in items]
    vals = [score_map[x["sentiment_label"]] for x in items]
    w_sum = sum(wts)
    if w_sum <= 0:
        return round(sum(vals) / len(vals), 1)
    return round(sum(w * v for w, v in zip(wts, vals)) / w_sum, 1)


def extract_facility_weighted_tags(p_sub, c_sub, facility_candidates):
    pos_w = {ent: 0.0 for ent in facility_candidates}
    neg_w = {ent: 0.0 for ent in facility_candidates}

    records = []
    for p in p_sub:
        records.append((p.get("full_text", ""), calc_post_weight_a(p)))
    for c in c_sub:
        records.append((c.get("content_clean", ""), calc_comm_weight_a(c)))

    for txt, w in records:
        if not txt:
            continue
        clauses = re.split(r"[，。！？、；\n\r]+", txt)
        for cl in clauses:
            s = cl.strip()
            if not s:
                continue
            p_hit = sum(v for k, v in POS_WORDS.items() if k in s)
            n_hit = sum(abs(v) for k, v in NEG_WORDS.items() if k in s)
            if p_hit == 0 and n_hit == 0:
                continue
            for ent in facility_candidates:
                if ent in s:
                    if p_hit > n_hit:
                        pos_w[ent] += w
                    elif n_hit > p_hit:
                        neg_w[ent] += w

    top_pos = [(k, int(round(v))) for k, v in sorted(pos_w.items(), key=lambda x: x[1], reverse=True) if v > 0][:2]
    top_neg = [(k, int(round(v))) for k, v in sorted(neg_w.items(), key=lambda x: x[1], reverse=True) if v > 0][:2]
    if not top_pos:
        top_pos = [(ent, 0) for ent in facility_candidates[:2]]
    if not top_neg:
        top_neg = [("暂无同句原声", 0)]
    return top_pos, top_neg


# ==============================================================================
# 3. 数据清洗与四模块聚合管线
# ==============================================================================
def run_pipeline():
    raw_posts = read_xlsx_records(POSTS_XLSX)
    raw_comms = read_xlsx_records(COMMENTS_XLSX)

    posts_map = {}
    for r in raw_posts:
        nid = str(r.get("note_id", "")).strip()
        if not nid:
            continue
        dt_pub = parse_timestamp(r.get("time"))
        dt_upd = parse_timestamp(r.get("last_update_time")) or parse_timestamp(r.get("last_modify_ts")) or dt_pub
        if not dt_pub:
            continue
        title_clean, em1 = clean_text_and_emojis(r.get("title", ""))
        desc_clean, em2 = clean_text_and_emojis(r.get("desc", ""))
        full_text = f"{title_clean} {desc_clean}".strip()
        if not full_text:
            continue
        emojis = "|".join(dict.fromkeys([x for x in (em1 + "|" + em2).split("|") if x]))

        prev = posts_map.get(nid)
        if prev and prev["_dt_upd"] >= dt_upd:
            continue

        sent_lbl, sent_score = analyze_sentiment(full_text, emojis)
        persona, is_cross, _ = classify_persona_mece(full_text)
        zone = detect_chimelong_zone(full_text, r.get("source_keyword", ""))
        wd_tier = classify_weekday_3tier(dt_pub)
        cal_type = classify_calendar_2026(dt_pub)

        posts_map[nid] = {
            "note_id": nid,
            "type": r.get("type", "normal"),
            "publish_time": dt_pub.strftime("%Y-%m-%d %H:%M:%S"),
            "publish_date": dt_pub.strftime("%Y-%m-%d"),
            "weekday_idx": dt_pub.weekday(),
            "weekday_tier": wd_tier,
            "calendar_type_2026": cal_type,
            "park": zone,
            "title_clean": title_clean,
            "desc_clean": desc_clean,
            "full_text": full_text,
            "emojis": emojis,
            "liked_count": parse_cn_number(r.get("liked_count")),
            "collected_count": parse_cn_number(r.get("collected_count")),
            "comment_count": parse_cn_number(r.get("comment_count")),
            "share_count": parse_cn_number(r.get("share_count")),
            "sentiment_label": sent_lbl,
            "sentiment_score": sent_score,
            "persona_mece": persona,
            "is_cross_border": 1 if is_cross else 0,
            "_dt_pub": dt_pub,
            "_dt_upd": dt_upd,
        }

    cleaned_posts = sorted(posts_map.values(), key=lambda x: x["publish_time"], reverse=True)

    comms_map = {}
    for r in raw_comms:
        cid = str(r.get("comment_id", "")).strip()
        nid = str(r.get("note_id", "")).strip()
        if not cid:
            continue
        dt_c = parse_timestamp(r.get("create_time"))
        dt_u = parse_timestamp(r.get("last_modify_ts")) or dt_c
        if not dt_c:
            continue
        txt_clean, emojis = clean_text_and_emojis(r.get("content", ""))
        if not txt_clean:
            continue
        prev = comms_map.get(cid)
        if prev and prev["_dt_upd"] >= dt_u:
            continue

        sent_lbl, sent_score = analyze_sentiment(txt_clean, emojis)
        zone = posts_map[nid]["park"] if nid in posts_map else detect_chimelong_zone(txt_clean)

        comms_map[cid] = {
            "comment_id": cid,
            "note_id": nid,
            "create_time": dt_c.strftime("%Y-%m-%d %H:%M:%S"),
            "create_date": dt_c.strftime("%Y-%m-%d"),
            "park": zone,
            "content_clean": txt_clean,
            "emojis": emojis,
            "like_count": parse_cn_number(r.get("like_count")),
            "sub_comment_count": parse_cn_number(r.get("sub_comment_count")),
            "sentiment_label": sent_lbl,
            "sentiment_score": sent_score,
            "_dt_c": dt_c,
            "_dt_upd": dt_u,
        }

    cleaned_comms = sorted(comms_map.values(), key=lambda x: x["create_time"], reverse=True)

    post_fields = [
        "note_id", "type", "publish_time", "publish_date", "weekday_tier",
        "calendar_type_2026", "park", "title_clean", "desc_clean", "emojis",
        "liked_count", "collected_count", "comment_count", "share_count",
        "sentiment_label", "sentiment_score", "persona_mece", "is_cross_border"
    ]
    with open(OUT_POSTS_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=post_fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(cleaned_posts)

    comm_fields = [
        "comment_id", "note_id", "create_time", "create_date", "park",
        "content_clean", "emojis", "like_count", "sub_comment_count",
        "sentiment_label", "sentiment_score"
    ]
    with open(OUT_COMMENTS_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=comm_fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(cleaned_comms)

    rng = random.Random(20261120)
    samples = []

    def stratified_pick(items, n_total, source_type):
        by_lbl = defaultdict(list)
        for it in items:
            by_lbl[it["sentiment_label"]].append(it)
        picked = []
        quotas = {"正面": int(round(n_total * 0.4)), "中性": int(round(n_total * 0.3))}
        quotas["负面"] = n_total - quotas["正面"] - quotas["中性"]
        for lbl, q in quotas.items():
            pool = by_lbl[lbl]
            picked.extend(rng.sample(pool, min(q, len(pool))))
        if len(picked) < n_total:
            rem = [x for x in items if x not in picked]
            picked.extend(rng.sample(rem, min(n_total - len(picked), len(rem))))
        for it in picked:
            samples.append({
                "sample_type": source_type,
                "record_id": it.get("note_id") if source_type == "帖文" else it.get("comment_id"),
                "park": it["park"],
                "text_clean": it.get("full_text") if source_type == "帖文" else it.get("content_clean"),
                "emojis": it["emojis"],
                "model_sentiment": it["sentiment_label"],
                "model_score": it["sentiment_score"],
                "human_review_label": "",
                "is_consistent": "",
            })

    stratified_pick(cleaned_posts, 20, "帖文")
    stratified_pick(cleaned_comms, 30, "评论")
    with open(OUT_SAMPLE_CSV, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(samples[0].keys()))
        w.writeheader()
        w.writerows(samples)

    total_posts = len(cleaned_posts)
    total_comms = len(cleaned_comms)

    wd_labels_sc = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
    wd_labels_hk = ["週一", "週二", "週三", "週四", "週五", "週六", "週日"]

    combined_items = []
    for p in cleaned_posts:
        mp, is_c, is_gen = classify_persona_mece(p["full_text"])
        combined_items.append({
            "persona_mece": mp,
            "is_general_tag": is_gen,
            "weekday_idx": p["weekday_idx"],
            "weekday_tier": p["weekday_tier"],
            "is_cross_border": 1 if is_c else 0,
        })
    for cm in cleaned_comms:
        mp, is_c, is_gen = classify_persona_mece(cm["content_clean"])
        combined_items.append({
            "persona_mece": mp,
            "is_general_tag": is_gen,
            "weekday_idx": cm["_dt_c"].weekday(),
            "weekday_tier": classify_weekday_3tier(cm["_dt_c"]),
            "is_cross_border": 1 if is_c else 0,
        })

    identified_items = [x for x in combined_items if x["persona_mece"] != "未识别"]
    identified_total = len(identified_items)

    all_wd_counts = [sum(1 for x in identified_items if x["weekday_idx"] == i) for i in range(7)]
    all_wd_pcts = [round(c / max(1, identified_total) * 100.0, 1) for c in all_wd_counts]
    if all_wd_pcts:
        d_wd = round(100.0 - sum(all_wd_pcts), 1)
        m_i = all_wd_pcts.index(max(all_wd_pcts))
        all_wd_pcts[m_i] = round(all_wd_pcts[m_i] + d_wd, 1)

    persona_order = ["亲子家庭", "长辈同行", "暴走式游玩", "打卡出片"]
    m1_rows = []
    for p_name in persona_order:
        sub = [x for x in identified_items if x["persona_mece"] == p_name]
        cnt = len(sub)
        cross_cnt = sum(x["is_cross_border"] for x in sub)
        p_wd_pcts = [round(sum(1 for x in sub if x["weekday_idx"] == i) / max(1, cnt) * 100.0, 1) if cnt else 0.0 for i
                     in range(7)]
        m1_rows.append({
            "persona": p_name,
            "count": cnt,
            "share_pct": round(cnt / max(1, identified_total) * 100.0, 1),
            "cross_cnt": cross_cnt,
            "cross_pct": round(cross_cnt / cnt * 100.0, 1) if cnt else 0.0,
            "tue_thu_pct": round(sum(1 for x in sub if x["weekday_tier"] == "周二-四错峰") / cnt * 100.0,
                                 1) if cnt else 0.0,
            "mon_fri_pct": round(sum(1 for x in sub if x["weekday_tier"] == "周一/五衔接") / cnt * 100.0,
                                 1) if cnt else 0.0,
            "wknd_pct": round(sum(1 for x in sub if x["weekday_tier"] == "周末(六-日)") / cnt * 100.0,
                              1) if cnt else 0.0,
            "wd_pcts": p_wd_pcts,
        })

    # 独立统计“大众群体”标签行
    gen_sub = [x for x in combined_items if x["is_general_tag"]]
    gen_cnt = len(gen_sub)
    gen_cross_cnt = sum(x["is_cross_border"] for x in gen_sub)
    gen_wd_pcts = [
        round(sum(1 for x in gen_sub if x["weekday_idx"] == i) / max(1, gen_cnt) * 100.0, 1) if gen_cnt else 0.0 for i
        in range(7)]
    m1_rows.append({
        "persona": "大众群体",
        "is_tag_row": True,
        "count": gen_cnt,
        "share_pct": round(gen_cnt / max(1, len(combined_items)) * 100.0, 1),
        "cross_cnt": gen_cross_cnt,
        "cross_pct": round(gen_cross_cnt / gen_cnt * 100.0, 1) if gen_cnt else 0.0,
        "tue_thu_pct": round(sum(1 for x in gen_sub if x["weekday_tier"] == "周二-四错峰") / gen_cnt * 100.0,
                             1) if gen_cnt else 0.0,
        "mon_fri_pct": round(sum(1 for x in gen_sub if x["weekday_tier"] == "周一/五衔接") / gen_cnt * 100.0,
                             1) if gen_cnt else 0.0,
        "wknd_pct": round(sum(1 for x in gen_sub if x["weekday_tier"] == "周末(六-日)") / gen_cnt * 100.0,
                          1) if gen_cnt else 0.0,
        "wd_pcts": gen_wd_pcts,
    })

    m2_drivers = []
    for label, kws in PRE_VISIT_RULES.items():
        matched = [p for p in cleaned_posts if any(k in p["full_text"] for k in kws)]
        cnt = len(matched)
        m2_drivers.append({
            "factor": label,
            "count": cnt,
            "pct": round(cnt / total_posts * 100.0, 1) if total_posts else 0.0,
            "avg_like": round(sum(p["liked_count"] for p in matched) / cnt, 1) if cnt else 0.0,
        })

    q_comms = [
        c for c in cleaned_comms
        if ("?" in c["content_clean"] or "？" in c["content_clean"]
            or re.search(r"(请问|求问|想问|怎么|多少|几点|需不需要|要不要|值得吗|推荐吗|贵不贵|排队吗)", c["content_clean"]))
    ]
    q_ratio = round(len(q_comms) / total_comms * 100.0, 1) if total_comms else 0.0
    bottleneck_stats = []
    for b_name, kws in CONSULT_BOTTLENECKS.items():
        b_cnt = sum(1 for c in q_comms if any(k in c["content_clean"] for k in kws))
        bottleneck_stats.append({
            "name": b_name,
            "count": b_cnt,
            "pct_of_q": round(b_cnt / len(q_comms) * 100.0, 1) if q_comms else 0.0,
        })
    bottleneck_stats.sort(key=lambda x: x["count"], reverse=True)

    intent_date_cnt = sum(
        1 for c in cleaned_comms
        if re.search(r"(下周|这周|明天|后天|月底|下个月|\d{1,2}月\d{1,2}[日号]|元旦|春节|秋假|周末去|准备去|打算去)", c["content_clean"])
    )

    m3_dims = []
    for dim_name, kws, facility_list in EXPERIENCE_DIMS:
        p_sub = [p for p in cleaned_posts if any(k in p["full_text"] for k in kws)]
        c_sub = [c for c in cleaned_comms if any(k in c["content_clean"] for k in kws)]

        def dist_pcts(items):
            n = len(items)
            if n == 0:
                return 0.0, 100.0, 0.0, 0, 0
            pos_n = sum(1 for x in items if x["sentiment_label"] == "正面")
            neu_n = sum(1 for x in items if x["sentiment_label"] == "中性")
            neg_n = sum(1 for x in items if x["sentiment_label"] == "负面")
            return (
                round(pos_n / n * 100.0, 1),
                round(neu_n / n * 100.0, 1),
                round(neg_n / n * 100.0, 1),
                pos_n,
                neg_n,
            )

        p_pos, p_neu, p_neg, _, _ = dist_pcts(p_sub)
        c_pos, c_neu, c_neg, c_pos_cnt, c_neg_cnt = dist_pcts(c_sub)

        p_sc = calc_weighted_score_a(p_sub, kind="post")
        c_sc = calc_weighted_score_a(c_sub, kind="comm")
        delta_sc = round(c_sc - p_sc, 1)

        neg_comms = [c for c in c_sub if c["sentiment_label"] == "负面"]
        neg_likes = sum(c["like_count"] for c in neg_comms)

        top_pos_fac, top_neg_fac = extract_facility_weighted_tags(p_sub, c_sub, facility_list)

        m3_dims.append({
            "dim": dim_name,
            "post_n": len(p_sub),
            "comm_n": len(c_sub),
            "pos_cnt": c_pos_cnt,
            "neg_cnt": c_neg_cnt,
            "p_pos": p_pos, "p_neu": p_neu, "p_neg": p_neg, "p_score": p_sc,
            "c_pos": c_pos, "c_neu": c_neu, "c_neg": c_neg, "c_score": c_sc,
            "delta": delta_sc,
            "neg_likes": neg_likes,
            "top_pos": top_pos_fac,
            "top_neg": top_neg_fac,
        })

    cal_order = [
        "公共节假日", "秋假窗口(10月下旬-11月)", "暑期假期(7-8月)",
        "大陆调休补班日", "常规周末", "常规工作日"
    ]
    cal_colors = {
        "公共节假日": "#EF4444",
        "秋假窗口(10月下旬-11月)": "#8B5CF6",
        "暑期假期(7-8月)": "#06B6D4",
        "大陆调休补班日": "#F59E0B",
        "常规周末": "#3B82F6",
        "常规工作日": "#94A3B8",
    }
    m4_cal = []
    for c_name in cal_order:
        cnt = sum(1 for p in cleaned_posts if p["calendar_type_2026"] == c_name)
        m4_cal.append({
            "type": c_name,
            "color": cal_colors[c_name],
            "count": cnt,
            "pct": round(cnt / total_posts * 100.0, 1) if total_posts else 0.0,
        })

    latest_dt = cleaned_posts[0]["_dt_pub"] if cleaned_posts else datetime.datetime(2026, 11, 20)
    cal_year, cal_month = latest_dt.year, latest_dt.month

    hko_url = "https://data.weather.gov.hk/weatherAPI/opendata/weather.php?dataType=fnd&lang=sc"
    hko_status = "HKO接口离线·待联网拉取"
    hko_days = []
    try:
        req = urllib.request.Request(hko_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            wf = payload.get("weatherForecast", [])[:7]
            if wf:
                hko_status = f"HKO实时同步 ({payload.get('updateTime', '')[:10]})"
                for d in wf:
                    fdate = d.get("forecastDate", "")
                    fmt_d = f"{fdate[4:6]}/{fdate[6:8]}" if len(fdate) == 8 else fdate
                    tmin = d.get("forecastMintemp", {}).get("value", "--")
                    tmax = d.get("forecastMaxtemp", {}).get("value", "--")
                    psr = d.get("PSR", "--")
                    tip = "飞船乐园/鲸鲨馆/大马戏导流" if psr in ("高", "中高") else "野生动物/巡游/烟花主推"
                    hko_days.append({
                        "date": fmt_d, "week": d.get("week", ""),
                        "temp": f"{tmin}~{tmax}°C", "psr": psr, "tip": tip
                    })
    except Exception:
        pass

    if not hko_days:
        base_d = datetime.date(2026, 11, 20)
        wk_names = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
        for i in range(7):
            cur = base_d + datetime.timedelta(days=i)
            hko_days.append({
                "date": cur.strftime("%m/%d"),
                "week": wk_names[cur.weekday()],
                "temp": "待联网拉取",
                "psr": "--",
                "tip": "长隆室内/室外自动联动",
            })

    park_counter = Counter(p["park"] for p in cleaned_posts)
    park_summary = []
    for pk, cnt in park_counter.most_common():
        p_sub = [p for p in cleaned_posts if p["park"] == pk]
        c_sub = [c for c in cleaned_comms if c["park"] == pk]
        pos_r = round(sum(1 for x in p_sub if x["sentiment_label"] == "正面") / len(p_sub) * 100.0, 1)
        park_summary.append({
            "park": pk,
            "post_cnt": cnt,
            "comm_cnt": len(c_sub),
            "avg_like": round(sum(x["liked_count"] for x in p_sub) / cnt, 1),
            "pos_rate": pos_r,
        })

    return {
        "raw_posts_n": len(raw_posts),
        "raw_comms_n": len(raw_comms),
        "cleaned_posts": cleaned_posts,
        "cleaned_comms": cleaned_comms,
        "samples": samples,
        "wd_labels_sc": wd_labels_sc,
        "wd_labels_hk": wd_labels_hk,
        "all_wd_pcts": all_wd_pcts,
        "m1_rows": m1_rows,
        "m2_drivers": m2_drivers,
        "q_comms_n": len(q_comms),
        "q_ratio": q_ratio,
        "bottlenecks": bottleneck_stats[:4],
        "intent_date_cnt": intent_date_cnt,
        "m3_dims": m3_dims,
        "m4_cal": m4_cal,
        "cal_year": cal_year,
        "cal_month": cal_month,
        "hko_status": hko_status,
        "hko_days": hko_days,
        "park_summary": park_summary,
    }


# ==============================================================================
# 4. 四宫格简/粤双语 HTML 看板与无头浏览器截图
# ==============================================================================
def build_dashboard_html(stats, lang="sc"):
    is_hk = (lang == "hk")
    font_family = "'PingFang HK', 'Noto Sans CJK HK', sans-serif" if is_hk else "'PingFang SC', 'Noto Sans CJK SC', sans-serif"

    top_persona = max(stats["m1_rows"], key=lambda x: x["count"])
    cross_total = sum(x["cross_cnt"] for x in stats["m1_rows"])
    cross_rate_all = round(cross_total / max(1, len(stats["cleaned_posts"])) * 100.0, 1)
    autumn_row = next((x for x in stats["m4_cal"] if "秋假" in x["type"]), {"count": 0, "pct": 0.0})
    min_dim = min(stats["m3_dims"], key=lambda x: x["c_score"])
    max_neg_dim = max(stats["m3_dims"], key=lambda x: x["neg_cnt"])

    persona_map_hk = {
        "亲子家庭": "親子家庭", "长辈同行": "長輩同行", "暴走式游玩": "暴走式遊玩",
        "打卡出片": "打卡出片", "大众群体": "大眾群體",
    }
    p_name_top = persona_map_hk[top_persona["persona"]] if is_hk else top_persona["persona"]
    min_dim_lbl = (
        min_dim["dim"].replace("排队", "排隊").replace("动线", "動線").replace("餐饮", "餐飲").replace("游园",
                                                                                                       "遊園").replace(
            "天气", "天氣"))
    max_neg_lbl = (
        max_neg_dim["dim"].replace("排队", "排隊").replace("动线", "動線").replace("餐饮", "餐飲").replace("游园",
                                                                                                           "遊園").replace(
            "天气", "天氣"))

    t = {
        "title": "長隆主題樂園小紅書輿情分析看板（四模組架構）" if is_hk else "长隆主题乐园小红书舆情分析看板（四模块架构）",
        "sub": "1.客群畫像 × 2.遊前決策動因與轉化 × 3.園內遊玩體驗得分 × 4.日曆假期篩選及香港天文台7日天氣" if is_hk else "1.客群画像 × 2.游前决策动因与转化 × 3.园内游玩体验 × 4.日历假期筛选及香港天文台7日天气",
        "sample_badge": f"樣本規模: {len(stats['cleaned_posts'])} 帖 / {len(stats['cleaned_comms'])} 評 | 長隆專屬" if is_hk else f"样本规模: {len(stats['cleaned_posts'])} 帖 / {len(stats['cleaned_comms'])} 评 | 长隆专属",
        "m1": "1. 客群畫像：四大互斥主客群(100%) × 三段星期 × 跨城滲透" if is_hk else "1. 客群画像：四大互斥主客群(100%) × 三段星期 ×  跨城渗透",
        "m2": "2. 遊前決策動因與轉化（吸客拉力 / 勸退阻滯 / 消費升級 / 問嘢卡點）" if is_hk else "2. 游前决策动因与转化（吸客拉力 / 劝退阻滞 / 消费升级 / 咨询卡点）",
        "m3": "3. 園內體驗與情緒落差（好中差對比 × 體驗得分 × 關注焦點）" if is_hk else "3. 园内体验与情绪落差（好中差对比 × 体验得分 × 关注焦点）",
        "m4": "4. 日期與天氣（日曆假期篩選 × HKO 未來7日天氣融合）" if is_hk else "4. 日期与天气（日历假期筛选 × HKO 未来7日天气融合）",
    }

    # ----- 模块一：客群画像 -----
    m1_html = ""
    for r in stats["m1_rows"]:
        pname = persona_map_hk[r["persona"]] if is_hk else r["persona"]
        p_tue = r.get("tue_thu_pct", 0)
        p_mon = r.get("mon_fri_pct", 0)
        p_wknd = r.get("wknd_pct", 0)
        sub_txt = (
            f"{'貼評' if is_hk else '贴评'} {r['count']} | {'（全量' if is_hk else '（全量'}{r['share_pct']}%)"
            if r.get("is_tag_row")
            else f"{'貼評' if is_hk else '贴评'} {r['count']} | {'佔比' if is_hk else '占比'} {r['share_pct']}%"
        )
        m1_html += f"""
        <div class="m1-row">
          <div class="m1-left">
            <div class="m1-name">{pname}</div>
            <div class="m1-sub">{sub_txt}</div>
          </div>
          <div class="m1-mid">
             <div class="m1-bar-wrap" style="display:flex; width:100%; height:14px; border-radius:4px; overflow:hidden; background:#F1F5F9;">
                 <div class="m1-bar-seg seg-blue" style="width:{p_tue}%; flex-shrink:0; display:flex; align-items:center; justify-content:center; color:#fff; font-size:8px;">{p_tue:.0f}%</div>
                 <div class="m1-bar-seg seg-purple" style="width:{p_mon}%; flex-shrink:0; display:flex; align-items:center; justify-content:center; color:#fff; font-size:8px;">{p_mon:.0f}%</div>
                 <div class="m1-bar-seg seg-orange" style="width:{p_wknd}%; flex-shrink:0; display:flex; align-items:center; justify-content:center; color:#fff; font-size:8px;">{p_wknd:.0f}%</div>
             </div>
  
          </div>
          <div class="m1-right">
            <div class="m1-badge">跨城 {r['cross_pct']}%</div>
          </div>
        </div>
        """
    m1_html = f"""
    <div class="panel-legend" style="margin-bottom:5px;">
      <span><i class="dot seg-blue"></i> 周二至四错峰</span>
      <span><i class="dot seg-purple"></i> 周一/五衔接</span>
      <span><i class="dot seg-orange"></i> 周末(六-日)</span>
      <span style="margin-left:auto; color:#334155;">主客群MECE互斥合计=100%</span>
    </div>
    {m1_html}
    """

    # ----- 模块二：游前决策 -----
    m2_html = ""
    for d in stats["m2_drivers"]:
        is_pull = d["factor"].startswith("1.")
        is_push = d["factor"].startswith("2.")
        tag_cls = "bg-green" if is_pull else ("bg-red" if is_push else "bg-blue")
        tag_txt = "拉力" if is_pull else (("阻滞" if is_hk else "阻滞") if is_push else ("升级" if is_hk else "升级"))
        flbl = d["factor"]
        if is_hk:
            flbl = (flbl.replace("优速通", "快證").replace("排队", "排隊").replace("性价比", "性價比").replace("动线",
                                                                                                               "動線").replace(
                "免票", "免飛"))

        m2_html += f"""
        <div class="m2-row">
          <span class="m2-tag {tag_cls}">{tag_txt}</span>
          <span class="m2-lbl">{flbl}</span>
          <div class="m2-bar-bg"><div class="m2-bar-fg {tag_cls}" style="width:{min(100, d['pct'] * 1.5)}%"></div></div>
          <span class="m2-val">{d['count']}篇 ({d['pct']}%)</span>
        </div>
        """

    bn_cards = ""
    for idx_b, b in enumerate(stats["bottlenecks"], start=1):
        bname = b["name"].replace("排队", "排隊").replace("免票", "免飛") if is_hk else b["name"]
        bn_cards += f"""
        <div class="bn-item">
          <div class="bn-title-text">#{idx_b} {bname}</div>
          <div class="bn-val-text">{b['count']}条 ({b['pct_of_q']}%)</div>
        </div>
        """

    # ----- 模块三：园内体验与落差 -----
    m3_html = ""
    for d in stats["m3_dims"]:
        dtitle = d["dim"]
        if is_hk:
            dtitle = (dtitle.replace("排队体验与预约效率", "排隊體驗與預約效率").replace("热门项目与演艺体验",
                                                                                         "熱門項目與演藝體驗").replace(
                "餐饮/纪念品服务与定价", "餐飲/紀念品服務與定價").replace("游园路线规划", "遊園路線規劃").replace(
                "天气与季节影响", "天氣與季節影響"))

        delta_val = d["delta"]
        delta_arrow = "↓" if delta_val < 0 else "↑"
        delta_abs = abs(delta_val)
        delta_cls = "text-red" if delta_val < 0 else "text-green"

        # 使用顿号将设施拼成单行，彻底解决覆盖问题
        pos_str = "、".join([f"{w}({cnt_w})" for w, cnt_w in d["top_pos"]])
        neg_str = "、".join([f"{w}({cnt_w})" for w, cnt_w in d["top_neg"]])

        m3_html += f"""
        <div class="m3-card">
          <div class="m3-title-row">
            <span class="m3-dim-name">{dtitle}</span>
            <span class="m3-delta {delta_cls}">落差 {delta_arrow}{delta_abs:.1f}</span>
          </div>
          <div class="m3-content-row">
            <div class="m3-chart-col">
                            <div class="m3-bar-row">
                <span class="m3-tag-lbl">{'預期' if is_hk else '预期'} ({d['post_n']}篇)</span>
                <div class="m3-stack-bar">
                  <div style="background:#10B981; width:{d['p_pos']}%">{d['p_pos']:.0f}%</div>
                  <div style="background:#94A3B8; width:{d['p_neu']}%">{d['p_neu']:.0f}%</div>
                  <div style="background:#EF4444; width:{d['p_neg']}%">{d['p_neg']:.0f}%</div>
                </div>
                <span class="m3-score">{d['p_score']:.1f}</span>
              </div>
              <div class="m3-bar-row">
                <span class="m3-tag-lbl">{'實際' if is_hk else '实际'} ({d['comm_n']}条)</span>
                <div class="m3-stack-bar">
                  <div style="background:#10B981; width:{d['c_pos']}%">{d['c_pos']:.0f}%</div>
                  <div style="background:#94A3B8; width:{d['c_neu']}%">{d['c_neu']:.0f}%</div>
                  <div style="background:#EF4444; width:{d['c_neg']}%">{d['c_neg']:.0f}%</div>
                </div>
                <span class="m3-score {'low' if d['c_score'] < 60.0 else ''}">{d['c_score']:.1f}</span>
              </div>
            </div>
            <div class="m3-side-col">
              <div class="fac-line fac-pos-line">{'讚' if is_hk else '赞'}: {pos_str}</div>
              <div class="fac-line fac-neg-line">{'槽' if is_hk else '槽'}: {neg_str}</div>
            </div>
          </div>
        </div>
        """

    # ----- 模块四：日历与天气 -----
    yr, mo = stats["cal_year"], stats["cal_month"]
    first_day = datetime.date(yr, mo, 1)
    start_wd = first_day.weekday()
    next_mo = datetime.date(yr + (1 if mo == 12 else 0), 1 if mo == 12 else mo + 1, 1)
    days_in_mo = (next_mo - first_day).days
    cal_color_map = {x["type"]: x["color"] for x in stats["m4_cal"]}

    cells = [""] * start_wd + [str(d) for d in range(1, days_in_mo + 1)]
    while len(cells) < 42:
        cells.append("")

    cal_grid_html = "<div class='cal-grid'>"
    for h_lbl in ["一", "二", "三", "四", "五", "六", "日"]:
        cal_grid_html += f"<div class='cal-hd'>{h_lbl}</div>"
    for c_val in cells:
        if not c_val:
            cal_grid_html += "<div class='cal-cell empty'></div>"
        else:
            ctype = classify_calendar_2026(datetime.datetime(yr, mo, int(c_val)))
            bg = cal_color_map.get(ctype, "#94A3B8")
            color = "#fff" if ctype != "常规工作日" else "#334155"
            cal_grid_html += f"<div class='cal-cell' style='background:{bg}33; color:{color}; border:1px solid {bg}44;'>{c_val}</div>"
    cal_grid_html += "</div>"

    cal_legend_html = "<div class='cal-legend-box'>"
    for item in stats["m4_cal"]:
        cname = item["type"]
        if is_hk:
            cname = (cname.replace("公共节假日", "公共節假日").replace("秋假窗口", "秋假窗口").replace("大陆调休补班日",
                                                                                                       "內地調休補班日").replace(
                "常规周末", "常規週末").replace("常规工作日", "常規工作日"))
        cal_legend_html += f"<div class='leg-row'><span class='leg-sq' style='background:{item['color']}'></span><span>{cname}</span></div>"
    cal_legend_html += "</div>"

    hko_rows_html = ""
    for hd in stats["hko_days"]:
        hko_rows_html += f"""
        <div class="hko-card">
          <div class="hko-date"><b>{hd['date']}</b> {hd['week']}</div>
          <div class="hko-temp">{hd['temp']}</div>
          <div class="hko-tip">{hd['tip']}</div>
        </div>
        """

    # ----- 渲染 HTML -----
    return f"""<!DOCTYPE html>
<html lang="{'zh-HK' if is_hk else 'zh-CN'}">
<head>
<meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 1440px; height: 810px; overflow: hidden;
    background: #F4F7FB; font-family: {font_family}; color: #0F172A;
  }}
  body {{ padding: 12px; display: flex; flex-direction: column; gap: 10px; }}

  /* ====== 顶部深色 Banner ====== */
  .top-banner {{
    background: #1A2B5C; border-radius: 10px; padding: 12px 20px;
    display: flex; justify-content: space-between; align-items: center;
    flex-shrink: 0; box-shadow: 0 4px 12px rgba(26,43,92,0.2);
  }}
  .banner-left {{ display: flex; flex-direction: column; gap: 4px; }}
  .banner-title {{ font-size: 18px; font-weight: 800; color: #FFFFFF; letter-spacing: 1px; }}
  .banner-sub {{ font-size: 11px; color: #93B4E8; }}
  .banner-pill {{
    background: rgba(255,255,255,0.1); color: #FFFFFF; font-size: 11px; font-weight: 700;
    padding: 6px 14px; border-radius: 99px; border: 1px solid rgba(255,255,255,0.2);
  }}

  /* ====== KPI 卡片区 ====== */
  .kpi-row {{ display: grid; grid-template-columns: repeat(6, 1fr); gap: 10px; flex-shrink: 0; }}
  .kpi-card {{
    background: #FFFFFF; border-radius: 10px; padding: 8px 12px;
    display: flex; flex-direction: column; justify-content: center;
    box-shadow: 0 2px 6px rgba(0,0,0,0.03); border: 1px solid #E2E8F0;
  }}
  .kpi-k {{ font-size: 10px; color: #64748B; margin-bottom: 4px; font-weight: 600; }}
  .kpi-v {{ font-size: 18px; font-weight: 800; color: #1A2B5C; line-height: 1.1; margin-bottom: 2px; }}
  .kpi-v.red {{ color: #EF4444; }}
  .kpi-s {{ font-size: 9px; color: #94A3B8; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}

  /* ====== 四宫格 ====== */
  .quad-grid {{
    flex: 1; min-height: 0; display: grid;
    grid-template-columns: 1fr 1fr; grid-template-rows: 1fr 1fr; gap: 10px;
  }}
  .quad-cell {{
    background: #FFFFFF; border-radius: 10px; padding: 12px;
    box-shadow: 0 2px 6px rgba(0,0,0,0.03); border: 1px solid #E2E8F0;
    display: flex; flex-direction: column; min-height: 0; overflow: hidden;
  }}
  .panel-hd {{
    display: flex; justify-content: space-between; align-items: center;
    padding-bottom: 6px; margin-bottom: 6px; flex-shrink: 0;
  }}
  .panel-title {{ font-size: 13px; font-weight: 800; color: #1A2B5C; display: flex; align-items: center; gap: 6px; }}
  .panel-tag {{ font-size: 9px; background: #EFF6FF; color: #2563EB; padding: 2px 8px; border-radius: 99px; font-weight: 700; }}
  .panel-legend {{ display: flex; gap: 12px; font-size: 9.5px; color: #475569; font-weight: 600; align-items: center; }}
  .dot {{ display: inline-block; width: 8px; height: 8px; border-radius: 2px; margin-right: 4px; }}

  /* 颜色池 */
  .bg-green {{ background: #10B981; }} .bg-red {{ background: #EF4444; }} .bg-blue {{ background: #3B82F6; }}
  .text-red {{ color: #EF4444; }} .text-green {{ color: #10B981; }}
  .seg-blue {{ background: #3B82F6; }} .seg-purple {{ background: #8B5CF6; }} .seg-orange {{ background: #F59E0B; }}

  /* ====== 模块一：客群画像 ====== */
  .m1-row {{ flex: 1; min-height: 0; display: flex; align-items: center; gap: 12px; border-bottom: 1px dashed #F1F5F9; padding: 4px 0; }}
  .m1-row:last-child {{ border-bottom: none; }}
  .m1-left {{ width: 110px; flex-shrink: 0; display: flex; flex-direction: column; gap: 2px; }}
  .m1-name {{ font-size: 11px; font-weight: 800; color: #0F172A; }}
  .m1-sub {{ font-size: 8.5px; color: #64748B; }}
  .m1-mid {{ flex: 1; display: flex; align-items: center; }}

  /* 修复：确保进度条为 flex 并撑满 */
  .m1-bar-wrap {{ display: flex; width: 100%; height: 14px; border-radius: 4px; overflow: hidden; background: #F1F5F9; }}
  .m1-bar-seg {{ height: 100%; display: flex; align-items: center; justify-content: center; font-size: 8.5px; font-weight: 800; color: #FFF; }}

  .m1-right {{ width: 80px; flex-shrink: 0; text-align: right; }}
  .m1-badge {{ display: inline-block; font-size: 9px; font-weight: 700; color: #2563EB; background: #EFF6FF; border: 1px solid #BFDBFE; padding: 2px 8px; border-radius: 99px; }}

  /* ====== 模块二：游前决策 ====== */
  .m2-row {{ flex: 1; min-height: 0; display: flex; align-items: center; gap: 8px; font-size: 10px; }}
  .m2-tag {{ padding: 2px 6px; border-radius: 4px; font-size: 8.5px; font-weight: 800; color: #FFF; flex-shrink: 0; }}
  .m2-lbl {{ width: 240px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-weight: 700; color: #334155; }}
  .m2-bar-bg {{ flex: 1; height: 8px; background: #F1F5F9; border-radius: 4px; overflow: hidden; }}
  .m2-bar-fg {{ height: 100%; border-radius: 4px; }}
  .m2-val {{ width: 85px; text-align: right; font-weight: 800; color: #1A2B5C; flex-shrink: 0; }}

  .bn-box {{ margin-top: 6px; background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 8px; padding: 8px; flex-shrink: 0; }}
  .bn-grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 6px; }}
  .bn-item {{ background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 6px; padding: 6px 10px; display: flex; justify-content: space-between; align-items: center; }}
  .bn-title-text {{ font-size: 9.5px; font-weight: 700; color: #334155; }}
  .bn-val-text {{ font-size: 9.5px; font-weight: 800; color: #EF4444; }}

  /* ====== 模块三：园内体验 ====== */
  .m3-card {{ display: flex; flex-direction: column; justify-content: space-between; padding: 4px 0; border-bottom: 1px solid #F1F5F9; flex: 1; min-height: 0; }}
  .m3-card:last-child {{ border-bottom: none; }}
  .m3-title-row {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 3px; }}
  .m3-dim-name {{ font-size: 10.5px; font-weight: 800; color: #1A2B5C; }}
  .m3-delta {{ font-size: 9px; font-weight: 800; padding: 1px 6px; border-radius: 4px; background: #F8FAFC; }}

  .m3-content-row {{ display: grid; grid-template-columns: 1fr 145px; gap: 8px; align-items: center; }}
  .m3-chart-col {{ display: flex; flex-direction: column; gap: 3px; }}
  .m3-bar-row {{ display: grid; grid-template-columns: 55px 1fr 30px; gap: 6px; align-items: center; }}
  .m3-tag-lbl {{ font-size: 8.5px; font-weight: 700; color: #64748B; }}
  .m3-stack-bar {{ display: flex; height: 9px; border-radius: 3px; overflow: hidden; background: #F1F5F9; font-size: 6.5px; font-weight: 800; color: #FFF; line-height: 9px; 
  text-align: center; }}

  .m3-score {{ text-align: center; font-size: 10px; font-weight: 800; color: #1A2B5C; }}
  .m3-score.low {{ color: #EF4444; }}

  .m3-side-col {{ display: flex; flex-direction: column; gap: 3px; border-left: 1px solid #E2E8F0; padding-left: 8px; }}
  .fac-line {{ font-size: 8px; font-weight: 700; padding: 2px 6px; border-radius: 4px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .fac-pos-line {{ background: #DCFCE7; color: #166534; }} 
  .fac-neg-line {{ background: #FEE2E2; color: #991B1B; }}

  /* ====== 模块四：日期与天气 ====== */
  .m4-inner {{ flex: 1; min-height: 0; display: grid; grid-template-columns: 230px 1fr; gap: 12px; }}
  .cal-cap {{ font-size: 10px; font-weight: 800; color: #1A2B5C; margin-bottom: 4px; }}
  .cal-grid {{ display: grid; grid-template-columns: repeat(7, 1fr); gap: 2px; margin-bottom: 8px; }}
  .cal-hd {{ font-size: 9px; font-weight: 700; color: #94A3B8; text-align: center; margin-bottom: 2px; }}
  .cal-cell {{ height: 18px; line-height: 18px; text-align: center; font-size: 9px; font-weight: 800; border-radius: 3px; }}
  .cal-cell.empty {{ background: transparent; }}
  .cal-legend-box {{ display: grid; grid-template-columns: 1fr; gap: 4px; font-size: 9px; font-weight: 600; color: #475569; }}
  .leg-row {{ display: flex; align-items: center; gap: 6px; }}
  .leg-sq {{ width: 10px; height: 10px; border-radius: 2px; flex-shrink: 0; }}

  .hko-status {{ display: inline-block; background: #F0FDF4; color: #166534; border: 1px solid #BBF7D0; font-size: 9px; font-weight: 700; padding: 3px 8px; border-radius: 4px; margin-bottom: 6px; }}
  .hko-list {{ display: flex; flex-direction: column; gap: 3px; }}
  .hko-card {{ display: flex; align-items: center; justify-content: space-between; background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 6px; padding: 3px 8px; font-size: 9px; font-weight: 600; }}
  .hko-date {{ width: 90px; color: #1A2B5C; }}
  .hko-temp {{ width: 70px; text-align: right; color: #2563EB; font-weight: 800; }}
  .hko-tip {{ flex: 1; text-align: right; color: #94A3B8; font-size: 8px; }}
</style>
</head>
<body>
  <!-- 头部 -->
  <div class="top-banner">
    <div class="banner-left">
      <div class="banner-title">{t['title']}</div>
      <div class="banner-sub">{t['sub']}</div>
    </div>
    <div class="banner-pill">{t['sample_badge']}</div>
  </div>

  <!-- KPI 区 -->
  <div class="kpi-row">
    <div class="kpi-card">
      <div class="kpi-k">第一主客群(互斥)</div>
      <div class="kpi-v">{top_persona['count']} <span style="font-size:11px;font-weight:700;">篇</span></div>
      <div class="kpi-s">{p_name_top} · {top_persona['share_pct']}%</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-k">跨城/跨境旅居客</div>
      <div class="kpi-v">{cross_total} <span style="font-size:11px;font-weight:700;">篇</span></div>
      <div class="kpi-s">占全量 {cross_rate_all}%</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-k">秋假窗口(10下-11月)</div>
      <div class="kpi-v">{autumn_row['count']} <span style="font-size:11px;font-weight:700;">篇</span></div>
      <div class="kpi-s">占全量 {autumn_row['pct']}%</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-k">行前咨询漏斗占比</div>
      <div class="kpi-v">{stats['q_ratio']}%</div>
      <div class="kpi-s">共 {stats['q_comms_n']} 问 | 出行 {stats['intent_date_cnt']} 条</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-k">实测得分最低维度</div>
      <div class="kpi-v red">{min_dim['c_score']:.1f} <span style="font-size:11px;font-weight:700;">分</span></div>
      <div class="kpi-s">{min_dim_lbl}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-k">实测差评最多维度</div>
      <div class="kpi-v red">{max_neg_dim['neg_cnt']} <span style="font-size:11px;font-weight:700;">条</span></div>
      <div class="kpi-s">{max_neg_lbl} ({max_neg_dim['neg_likes']}赞)</div>
    </div>
  </div>

  <!-- 四宫格 -->
  <div class="quad-grid">
    <!-- Q1 -->
    <div class="quad-cell">
      <div class="panel-hd">
        <div class="panel-title">{t['m1']}</div>
        <div class="panel-tag">MECE双轴</div>
      </div>
      <div style="flex:1;min-height:0;display:flex;flex-direction:column;">{m1_html}</div>
    </div>

    <!-- Q2 -->
    <div class="quad-cell">
      <div class="panel-hd">
        <div class="panel-title">{t['m2']}</div>
        <div class="panel-tag">Pre-Visit 漏斗</div>
      </div>
      <div style="flex:1;min-height:0;display:flex;flex-direction:column;">
        <div style="flex:1;min-height:0;display:flex;flex-direction:column;gap:2px;">{m2_html}</div>
        <div class="bn-box">
          <div class="bn-grid">{bn_cards}</div>
        </div>
      </div>
    </div>

    <!-- Q3 -->
    <div class="quad-cell">
      <div class="panel-hd">
        <div class="panel-title">{t['m3']}</div>
        <div class="panel-tag">In-Park 5维</div>
      </div>
      <div style="flex:1;min-height:0;display:flex;flex-direction:column;">{m3_html}</div>
    </div>

    <!-- Q4 -->
    <div class="quad-cell">
      <div class="panel-hd">
        <div class="panel-title">{t['m4']}</div>
        <div class="panel-tag">日历 + 天文台</div>
      </div>
      <div class="m4-inner">
        <div>
          <div class="cal-cap">{yr}年{mo}月 日历热力</div>
          {cal_grid_html}
          <div class="cal-cap">历史类型分布</div>
          {cal_legend_html}
        </div>
        <div>
          <div class="hko-status">{stats['hko_status']}</div>
          <div class="hko-list">{hko_rows_html}</div>
        </div>
      </div>
    </div>
  </div>
</body>
</html>"""

def render_png_via_headless_chrome(html_str, out_png):
    tmp_html = out_png + ".tmp.html"
    with open(tmp_html, "w", encoding="utf-8") as f:
        f.write(html_str)

    browser_bin = find_browser_binary()
    if not browser_bin:
        raise RuntimeError("未检测到无头 Chrome / Chromium / Edge。")

    exe_name = os.path.basename(browser_bin).lower()
    if "wkhtmltoimage" in exe_name:
        subprocess.run(
            [browser_bin, "--width", "1440", "--height", "810", "--zoom", "2",
             tmp_html, out_png],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
    else:
        cmd = [
            browser_bin, "--headless=new", "--disable-gpu", "--no-sandbox",
            "--hide-scrollbars",
            "--window-size=1440,810",
            "--force-device-scale-factor=2",       # 2倍高清输出 2880×1620
            f"--screenshot={os.path.abspath(out_png)}",
            "file:///" + os.path.abspath(tmp_html).replace("\\", "/"),
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    if os.path.exists(tmp_html):
        os.remove(tmp_html)

def find_browser_binary():
    candidates = [
        shutil.which("google-chrome"),
        shutil.which("chromium"),
        shutil.which("chromium-browser"),
        shutil.which("chrome"),
        shutil.which("msedge"),
        shutil.which("wkhtmltoimage"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    for pat in [
        os.path.expandvars(r"%USERPROFILE%\AppData\Local\ms-playwright\chromium*\chrome-win\chrome.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\ms-playwright\chromium*\chrome-win\chrome.exe"),
    ]:
        candidates.extend(sorted(glob.glob(pat), reverse=True))
    for p in candidates:
        if p and os.path.isfile(p):
            return p
    return None




def verify_png_dimensions(png_path):
    with open(png_path, "rb") as f:
        sig = f.read(8)
        assert sig == b"\x89PNG\r\n\x1a\n", f"非法 PNG: {png_path}"
        _length, chunk_type = struct.unpack(">I4s", f.read(8))
        assert chunk_type == b"IHDR"
        width, height = struct.unpack(">II", f.read(8))
    return width, height


# ==============================================================================
# 5. 纯标准库 OOXML (.xlsx) 10-Sheet 动态看板生成器
# ==============================================================================
def xml_escape(val):
    s = "" if val is None else str(val)
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", s)
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("'", "&apos;"))


def col_letter(idx_1based):
    res = ""
    n = idx_1based
    while n > 0:
        n, rem = divmod(n - 1, 26)
        res = chr(65 + rem) + res
    return res


def build_worksheet_xml(rows_spec, freeze_first_row=False, auto_filter_ref=None):
    views_xml = '<sheetViews><sheetView workbookViewId="0">'
    if freeze_first_row:
        views_xml += '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
    views_xml += "</sheetView></sheetViews>"

    row_xml_list = []
    for r_idx, row in enumerate(rows_spec, start=1):
        cells = []
        for c_idx, cell in enumerate(row, start=1):
            ref = f"{col_letter(c_idx)}{r_idx}"
            ctype = cell[0]
            if ctype == "s":
                _, val, st = cell
                cells.append(f'<c r="{ref}" s="{st}" t="inlineStr"><is><t>{xml_escape(val)}</t></is></c>')
            elif ctype == "n":
                _, val, st = cell
                cells.append(f'<c r="{ref}" s="{st}"><v>{val}</v></c>')
            elif ctype == "f":
                _, formula, cached_v, st = cell
                cells.append(f'<c r="{ref}" s="{st}"><f>{xml_escape(formula)}</f><v>{cached_v}</v></c>')
        row_xml_list.append(f'<row r="{r_idx}">{"".join(cells)}</row>')

    af_xml = f'<autoFilter ref="{auto_filter_ref}"/>' if auto_filter_ref else ""
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f"{views_xml}<sheetData>{''.join(row_xml_list)}</sheetData>{af_xml}</worksheet>"
    )


def build_bar_chart_xml(title, cat_ref, val_ref, bar_dir="col"):
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<c:chartSpace xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"
              xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
              xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <c:chart>
    <c:title><c:tx><c:rich><a:bodyPr/><a:lstStyle/><a:p><a:r><a:t>{xml_escape(title)}</a:t></a:r></a:p></c:rich></c:tx></c:title>
    <c:plotArea>
      <c:layout/>
      <c:barChart>
        <c:barDir val="{bar_dir}"/>
        <c:grouping val="clustered"/>
        <c:ser>
          <c:idx val="0"/><c:order val="0"/>
          <c:cat><c:strRef><c:f>{cat_ref}</c:f></c:strRef></c:cat>
          <c:val><c:numRef><c:f>{val_ref}</c:f></c:numRef></c:val>
        </c:ser>
        <c:axId val="1001"/><c:axId val="1002"/>
      </c:barChart>
      <c:catAx><c:axId val="1001"/><c:scaling><c:orientation val="minMax"/></c:scaling><c:delete val="0"/><c:axPos val="b"/><c:crossAx val="1002"/></c:catAx>
      <c:valAx><c:axId val="1002"/><c:scaling><c:orientation val="minMax"/></c:scaling><c:delete val="0"/><c:axPos val="l"/><c:crossAx val="1001"/></c:valAx>
    </c:plotArea>
    <c:legend><c:legendPos val="b"/></c:legend>
  </c:chart>
</c:chartSpace>"""


def generate_dynamic_xlsx(stats, png_sc, png_hk, out_xlsx):
    sheet_names = [
        "00_可视化看板_Dashboard",
        "00B_高清看板预览_双语",
        "01_数据质量与长隆分区",
        "02_模块一_客群画像",
        "03_模块二_游前决策",
        "04_模块三_园内体验",
        "05_模块四_日期与天气",
        "06_清洗后帖文明细",
        "07_清洗后评论明细",
        "08_人工复核抽样50条",
    ]

    n_posts = len(stats["cleaned_posts"])
    n_comms = len(stats["cleaned_comms"])

    identified_rows = [r for r in stats["m1_rows"] if r["persona"] != "泛大众类别"]
    top_id_row = max(identified_rows, key=lambda x: x["count"]) if identified_rows else stats["m1_rows"][0]
    id_sum_cnt = sum(r["count"] for r in identified_rows)
    id_share_pct = round(id_sum_cnt / max(1, n_posts), 4)
    top1_share_ratio = round(top_id_row["count"] / max(1, n_posts), 4)

    cross_total = sum(x["cross_cnt"] for x in stats["m1_rows"])
    cross_share_ratio = round(cross_total / max(1, n_posts), 4)
    fam_row = next((x for x in stats["m1_rows"] if x["persona"] == "亲子家庭"), {"cross_pct": 0.0})

    autumn_row = next((x for x in stats["m4_cal"] if "秋假" in x["type"]), {"count": 0, "pct": 0.0})
    autumn_ratio = round(autumn_row["count"] / max(1, n_posts), 4)

    q_ratio_num = round(stats["q_comms_n"] / max(1, n_comms), 6)
    min_dim = min(stats["m3_dims"], key=lambda x: x["c_score"])
    max_neg_dim = max(stats["m3_dims"], key=lambda x: x["neg_cnt"])
    top_driver = max(stats["m2_drivers"], key=lambda x: x["count"])
    top_push = max([x for x in stats["m2_drivers"] if x["factor"].startswith("2.")], key=lambda x: x["count"])

    s1_rows = []
    for r_num in range(1, 52):
        if r_num == 1:
            s1_rows.append([("s", "长隆主题乐园小红书舆情四模块标准分析看板（长隆专属词库·方案A加权版）", 1)])
        elif r_num == 2:
            s1_rows.append([("s", f"分析范围：珠海/横琴长隆 & 广州长隆 | 有效样本：{n_posts} 篇帖文 / {n_comms} 条评论 | 架构：1.MECE客群画像 × 2.游前决策动因 × 3.园内体验得分(方案A) × 4.日历假期与HKO 7日天气", 0)])
        elif r_num == 4:
            s1_rows.append([
                ("s", f"第一主客群: {top_id_row['persona']}(互斥)", 2), ("s", "", 0),
                ("s", "跨城/跨境旅居客(正交轴2)", 2), ("s", "", 0),
                ("s", "秋假窗口(10月下旬-11月)", 2), ("s", "", 0), ("s", "", 0),
                ("s", "评论区行前咨询占比", 2), ("s", "", 0),
                ("s", "实测体验得分最低维度 (方案A)", 2), ("s", "", 0),
                ("s", "实测差评条数最多维度", 2),
            ])
        elif r_num == 5:
            s1_rows.append([
                ("f", "'02_模块一_客群画像'!B7", top_id_row["count"], 3), ("s", "", 0),
                ("f", "'02_模块一_客群画像'!G10", cross_total, 3), ("s", "", 0),
                ("f", "'05_模块四_日期与天气'!B6", autumn_row["count"], 3), ("s", "", 0), ("s", "", 0),
                ("f", "'03_模块二_游前决策'!B13/'01_数据质量与长隆分区'!E3", q_ratio_num, 3), ("s", "", 0),
                ("f", "MIN('04_模块三_园内体验'!G3:G7)", min_dim["c_score"], 3), ("s", "", 0),
                ("f", "MAX('04_模块三_园内体验'!I3:I7)", max_neg_dim["neg_cnt"], 3),
            ])
        elif r_num == 6:
            neg_tags_str = "/".join(f"{w}({c})" for w, c in max_neg_dim["top_neg"])
            s1_rows.append([
                ("s", f"占全量 {top1_share_ratio*100:.1f}% (已识别客群 {id_share_pct*100:.1f}%)", 0), ("s", "", 0),
                ("s", f"占全量 {cross_share_ratio*100:.1f}% | 亲子跨城率 {fam_row['cross_pct']:.1f}%", 0), ("s", "", 0),
                ("s", f"占全量 {autumn_ratio*100:.1f}% | 有效帖文 {autumn_row['count']}篇", 0), ("s", "", 0), ("s", "", 0),
                ("s", f"共 {stats['q_comms_n']} 条提问 | 确定出行 {stats['intent_date_cnt']}条", 0), ("s", "", 0),
                ("s", f"{min_dim['dim']} (落差 {abs(min_dim['delta']):.1f}分)", 0), ("s", "", 0),
                ("s", f"{max_neg_dim['dim']} ({max_neg_dim['neg_likes']}赞) | 槽点:{neg_tags_str}", 0),
            ])
        elif r_num == 8:
            s1_rows.append([("s", "核心四模块原生动态图表区（均直接联动各明细分析 Sheet；高清双语视觉快照见 Sheet「00B_高清看板预览_双语」）", 1)])
        elif r_num == 47:
            s1_rows.append([("s", "长隆核心业务洞察摘要（四大模块落地运营建议）", 1)])
        elif r_num == 48:
            s1_rows.append([
                ("s", "1. 客群画像 (MECE 100%)", 2), ("s", "", 0),
                ("s", f"长隆互斥主客群中 {top_id_row['persona']} ({top1_share_ratio*100:.1f}%) 声量突出；全量跨城/跨境渗透率 {cross_share_ratio*100:.1f}%（亲子跨城 {fam_row['cross_pct']:.1f}%），需强化企鹅/飞船/长隆酒店住玩套餐与周中错峰引导。", 0)
            ])
        elif r_num == 49:
            s1_rows.append([
                ("s", "2. 游前决策动因与转化", 2), ("s", "", 0),
                ("s", f"首位入园拉力为「{top_driver['factor']}」({top_driver['pct']}%)，主要阻滞集中在「{top_push['factor']}」({top_push['pct']}%)；评论区 {stats['q_ratio']}% 为行前咨询提问，另有 {stats['intent_date_cnt']} 条明确出行时间意向。", 0)
            ])
        elif r_num == 50:
            neg_tags_str = ", ".join(f"{w}({c})" for w, c in max_neg_dim["top_neg"])
            s1_rows.append([
                ("s", "3. 园内体验与情绪落差", 2), ("s", "", 0),
                ("s", f"实测得分最低维度为「{min_dim['dim']}」({min_dim['c_score']:.1f} 分)，差评最多维度为「{max_neg_dim['dim']}」({max_neg_dim['neg_cnt']} 条，累计 {max_neg_dim['neg_likes']} 赞)；高频槽点设施（加权量）包括 {neg_tags_str}。", 0)
            ])
        elif r_num == 51:
            s1_rows.append([
                ("s", "4. 日期与天气联动", 2), ("s", "", 0),
                ("s", f"2026 日历已按公共节假日、秋假窗口、暑期、调休补班、常规周末及工作日完成分类；当前 HKO 预报状态：{stats['hko_status']}，降雨时可自动向飞船乐园、鲸鲨馆与室内剧场导流。", 0)
            ])
        else:
            s1_rows.append([("s", "", 0)])

    s2_rows = [[("s", "高清可视化看板预览（左：简体中文版 | 右：香港繁體粵語版 · 四宫格长隆专属词库版）", 1)]]

    s3_rows = [
        [("s", "一、数据清洗与去重质量审计", 1)],
        [("s", "数据表", 2), ("s", "原始记录数", 2), ("s", "清洗去重后有效数", 2), ("s", "有效保留率(%)", 2)],
        [("s", "帖文表 (all_contents_dedup)", 0), ("n", stats["raw_posts_n"], 3), ("n", n_posts, 3), ("f", "C3/B3*100", round(n_posts / max(1, stats["raw_posts_n"]) * 100, 1), 3)],
        [("s", "评论表 (all_comments_dedup)", 0), ("n", stats["raw_comms_n"], 3), ("n", n_comms, 3), ("f", "C4/B4*100", round(n_comms / max(1, stats["raw_comms_n"]) * 100, 1), 3)],
        [("s", "", 0)],
        [("s", "二、长隆分园区/板块声量与互动对比", 1)],
        [("s", "长隆园区/板块", 2), ("s", "有效帖文数", 2), ("s", "关联评论数", 2), ("s", "篇均点赞", 2), ("s", "帖文正面率(%)", 2)],
    ]
    for pk in stats["park_summary"]:
        s3_rows.append([("s", pk["park"], 0), ("n", pk["post_cnt"], 3), ("n", pk["comm_cnt"], 3), ("n", pk["avg_like"], 3), ("n", pk["pos_rate"], 3)])

    s4_rows = [
        [("s", "模块一：长隆客群画像（正交双轴 MECE 100% × 跨城渗透 × 三段式星期 × 周一至周日占比）", 1)],
        [("s", "互斥主客群", 2), ("s", "帖文数", 2), ("s", "客群占比(%)", 2), ("s", "跨城帖文数", 2),
         ("s", "跨城渗透率(%)", 2), ("s", "周二-四错峰(%)", 2), ("s", "周一/五衔接(%)", 2), ("s", "周末(六-日)(%)", 2),
         ("s", "周一(%)", 2), ("s", "周二(%)", 2), ("s", "周三(%)", 2), ("s", "周四(%)", 2),
         ("s", "周五(%)", 2), ("s", "周六(%)", 2), ("s", "周日(%)", 2)],
    ]
    for r in stats["m1_rows"]:
        s4_rows.append([
            ("s", r["persona"], 0), ("n", r["count"], 3), ("n", r["share_pct"], 3),
            ("n", r["cross_cnt"], 3), ("n", r["cross_pct"], 3),
            ("n", r["tue_thu_pct"], 3), ("n", r["mon_fri_pct"], 3), ("n", r["wknd_pct"], 3),
        ] + [("n", p_v, 3) for p_v in r["wd_pcts"]])
    s4_rows.append([
        ("s", "合计校验", 2), ("f", "SUM(B3:B7)", n_posts, 3), ("f", "SUM(C3:C7)", 100.0, 3),
        ("f", "SUM(D3:D7)", sum(x["cross_cnt"] for x in stats["m1_rows"]), 3),
        ("s", "-", 0), ("s", "横向100%", 0), ("s", "横向100%", 0), ("s", "横向100%", 0),
    ] + [("n", p_v, 3) for p_v in stats["all_wd_pcts"]])

    s5_rows = [
        [("s", "模块二：长隆游前决策动因与转化", 1)],
        [("s", "决策动因细分类目", 2), ("s", "命中帖文数", 2), ("s", "占全量帖文比(%)", 2), ("s", "平均点赞共鸣", 2)],
    ]
    for d in stats["m2_drivers"]:
        s5_rows.append([("s", d["factor"], 0), ("n", d["count"], 3), ("n", d["pct"], 3), ("n", d["avg_like"], 3)])
    s5_rows.append([("s", "", 0)])
    s5_rows.append([("s", "评论区行前咨询漏斗指标", 2), ("s", "数值", 2), ("s", "占比(%)", 2), ("s", "备注", 2)])
    s5_rows.append([("s", "提问类评论总条数", 0), ("n", stats["q_comms_n"], 3), ("n", stats["q_ratio"], 3), ("s", "占全量有效评论比例", 0)])
    s5_rows.append([("s", "明确近期出行日期意向条数", 0), ("n", stats["intent_date_cnt"], 3), ("n", round(stats["intent_date_cnt"] / max(1, n_comms) * 100, 1), 3), ("s", "含具体月份日期/周末/秋假/节假日计划", 0)])
    for b in stats["bottlenecks"]:
        s5_rows.append([("s", f"咨询卡点：{b['name']}", 0), ("n", b["count"], 3), ("n", b["pct_of_q"], 3), ("s", "占提问评论比", 0)])

    s6_rows = [
        [("s", "模块三：长隆园内体验与情绪落差（方案 A 赞藏加权得分 × 设施加权计数）", 1)],
        [("s", "体验维度", 2), ("s", "帖文预期好评(%)", 2), ("s", "帖文预期中立(%)", 2), ("s", "帖文预期差评(%)", 2),
         ("s", "预期得分(方案A)", 2), ("s", "评论实测好评(%)", 2), ("s", "实测得分(方案A)", 2),
         ("s", "得分落差(实测-预期)", 2), ("s", "实测差评条数", 2), ("s", "实测好评条数", 2),
         ("s", "命中帖文数", 2), ("s", "命中评论数", 2), ("s", "长隆正/负向设施加权原声", 2)],
    ]
    for idx_d, d in enumerate(stats["m3_dims"], start=3):
        pos_s = " / ".join(f"{w}({c})" for w, c in d["top_pos"])
        neg_s = " / ".join(f"{w}({c})" for w, c in d["top_neg"])
        fac_str = f"赞:{pos_s} | 槽:{neg_s}"
        s6_rows.append([
            ("s", d["dim"], 0), ("n", d["p_pos"], 3), ("n", d["p_neu"], 3), ("n", d["p_neg"], 3),
            ("n", d["p_score"], 3), ("n", d["c_pos"], 3), ("n", d["c_score"], 3),
            ("f", f"G{idx_d}-E{idx_d}", d["delta"], 3), ("n", d["neg_cnt"], 3), ("n", d["pos_cnt"], 3),
            ("n", d["post_n"], 3), ("n", d["comm_n"], 3), ("s", fac_str, 0)
        ])

    s7_rows = [
        [("s", "模块四：2026 日历假期类型与香港天文台(HKO)未来7日预报", 1)],
        [("s", "2026日历假期类型", 2), ("s", "帖文数", 2), ("s", "占比(%)", 2), ("s", "HKO预报日期", 2), ("s", "气温区间", 2), ("s", "降雨概率", 2), ("s", "长隆运营导流提示", 2)],
    ]
    max_r = max(len(stats["m4_cal"]), len(stats["hko_days"]))
    for i in range(max_r):
        c_part = stats["m4_cal"][i] if i < len(stats["m4_cal"]) else {"type": "", "count": 0, "pct": 0.0}
        h_part = stats["hko_days"][i] if i < len(stats["hko_days"]) else {"date": "", "temp": "", "psr": "", "tip": ""}
        s7_rows.append([
            ("s", c_part["type"], 0), ("n", c_part["count"], 3), ("n", c_part["pct"], 3),
            ("s", f"{h_part['date']} {h_part.get('week','')}", 0), ("s", h_part["temp"], 0), ("s", h_part["psr"], 0), ("s", h_part["tip"], 0)
        ])

    p_cols = ["note_id", "type", "publish_time", "weekday_tier", "calendar_type_2026", "park",
              "title_clean", "emojis", "liked_count", "collected_count", "comment_count",
              "sentiment_label", "sentiment_score", "persona_mece", "is_cross_border"]
    s8_rows = [[("s", c, 2) for c in p_cols]]
    for p in stats["cleaned_posts"]:
        s8_rows.append([("n", p[c], 3) if isinstance(p[c], (int, float)) else ("s", p[c], 0) for c in p_cols])

    c_cols = ["comment_id", "note_id", "create_time", "park", "content_clean", "emojis",
              "like_count", "sub_comment_count", "sentiment_label", "sentiment_score"]
    s9_rows = [[("s", c, 2) for c in c_cols]]
    for cm in stats["cleaned_comms"]:
        s9_rows.append([("n", cm[c], 3) if isinstance(cm[c], (int, float)) else ("s", cm[c], 0) for c in c_cols])

    smp_cols = list(stats["samples"][0].keys())
    s10_rows = [[("s", c, 2) for c in smp_cols]]
    for sp in stats["samples"]:
        s10_rows.append([("n", sp[c], 3) if isinstance(sp[c], (int, float)) else ("s", sp[c], 0) for c in smp_cols])

    sheets_xml = [
        build_worksheet_xml(s1_rows),
        build_worksheet_xml(s2_rows),
        build_worksheet_xml(s3_rows),
        build_worksheet_xml(s4_rows),
        build_worksheet_xml(s5_rows),
        build_worksheet_xml(s6_rows),
        build_worksheet_xml(s7_rows),
        build_worksheet_xml(s8_rows, freeze_first_row=True, auto_filter_ref=f"A1:{col_letter(len(p_cols))}{len(s8_rows)}"),
        build_worksheet_xml(s9_rows, freeze_first_row=True, auto_filter_ref=f"A1:{col_letter(len(c_cols))}{len(s9_rows)}"),
        build_worksheet_xml(s10_rows, freeze_first_row=True),
    ]
    sheets_xml[0] = sheets_xml[0].replace("</worksheet>", '<drawing r:id="rId1"/></worksheet>')
    sheets_xml[1] = sheets_xml[1].replace("</worksheet>", '<drawing r:id="rId1"/></worksheet>')

    charts = [
        build_bar_chart_xml("模块一：长隆五大互斥客群占比(%)", "'02_模块一_客群画像'!$A$3:$A$7", "'02_模块一_客群画像'!$C$3:$C$7", "col"),
        build_bar_chart_xml("模块二：长隆游前决策动因分布(%)", "'03_模块二_游前决策'!$A$3:$A$10", "'03_模块二_游前决策'!$C$3:$C$10", "bar"),
        build_bar_chart_xml("模块三：长隆园内体验实测百分制得分(方案A)", "'04_模块三_园内体验'!$A$3:$A$7", "'04_模块三_园内体验'!$G$3:$G$7", "col"),
        build_bar_chart_xml("模块四：2026 日历假期类型帖文分布(%)", "'05_模块四_日期与天气'!$A$3:$A$8", "'05_模块四_日期与天气'!$C$3:$C$8", "col"),
    ]

    drawing1_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"
          xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
          xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
          xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart">
  <xdr:twoCellAnchor><xdr:from><xdr:col>0</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>9</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from>
    <xdr:to><xdr:col>5</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>26</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to>
    <xdr:graphicFrame macro=""><xdr:nvGraphicFramePr><xdr:cNvPr id="2" name="Chart_Persona"/><xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr>
      <xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm>
      <a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:chart r:id="rId1"/></a:graphicData></a:graphic>
    </xdr:graphicFrame><xdr:clientData/></xdr:twoCellAnchor>
  <xdr:twoCellAnchor><xdr:from><xdr:col>6</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>9</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from>
    <xdr:to><xdr:col>12</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>26</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to>
    <xdr:graphicFrame macro=""><xdr:nvGraphicFramePr><xdr:cNvPr id="3" name="Chart_PreVisit"/><xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr>
      <xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm>
      <a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:chart r:id="rId2"/></a:graphicData></a:graphic>
    </xdr:graphicFrame><xdr:clientData/></xdr:twoCellAnchor>
  <xdr:twoCellAnchor><xdr:from><xdr:col>0</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>27</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from>
    <xdr:to><xdr:col>5</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>45</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to>
    <xdr:graphicFrame macro=""><xdr:nvGraphicFramePr><xdr:cNvPr id="4" name="Chart_Experience"/><xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr>
      <xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm>
      <a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:chart r:id="rId3"/></a:graphicData></a:graphic>
    </xdr:graphicFrame><xdr:clientData/></xdr:twoCellAnchor>
  <xdr:twoCellAnchor><xdr:from><xdr:col>6</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>27</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from>
    <xdr:to><xdr:col>12</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>45</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to>
    <xdr:graphicFrame macro=""><xdr:nvGraphicFramePr><xdr:cNvPr id="5" name="Chart_Calendar"/><xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr>
      <xdr:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/></xdr:xfrm>
      <a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/chart"><c:chart r:id="rId4"/></a:graphicData></a:graphic>
    </xdr:graphicFrame><xdr:clientData/></xdr:twoCellAnchor>
</xdr:wsDr>"""

    drawing2_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<xdr:wsDr xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"
          xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
          xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <xdr:twoCellAnchor editAs="oneCell">
    <xdr:from><xdr:col>0</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>2</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from>
    <xdr:to><xdr:col>8</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>48</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to>
    <xdr:pic>
      <xdr:nvPicPr><xdr:cNvPr id="101" name="Dashboard_SC"/><xdr:cNvPicPr><a:picLocks noChangeAspect="1"/></xdr:cNvPicPr></xdr:nvPicPr>
      <xdr:blipFill><a:blip r:embed="rId1"/><a:stretch><a:fillRect/></a:stretch></xdr:blipFill>
      <xdr:spPr><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></xdr:spPr>
    </xdr:pic><xdr:clientData/>
  </xdr:twoCellAnchor>
  <xdr:twoCellAnchor editAs="oneCell">
    <xdr:from><xdr:col>9</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>2</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from>
    <xdr:to><xdr:col>17</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>48</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:to>
    <xdr:pic>
      <xdr:nvPicPr><xdr:cNvPr id="102" name="Dashboard_HK"/><xdr:cNvPicPr><a:picLocks noChangeAspect="1"/></xdr:cNvPicPr></xdr:nvPicPr>
      <xdr:blipFill><a:blip r:embed="rId2"/><a:stretch><a:fillRect/></a:stretch></xdr:blipFill>
      <xdr:spPr><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></xdr:spPr>
    </xdr:pic><xdr:clientData/>
  </xdr:twoCellAnchor>
</xdr:wsDr>"""

    styles_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <fonts count="3">
    <font><sz val="10"/><name val="PingFang SC"/></font>
    <font><b/><sz val="13"/><color rgb="FF1E3A8A"/><name val="PingFang SC"/></font>
    <font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="PingFang SC"/></font>
  </fonts>
  <fills count="3">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF1E3A8A"/></patternFill></fill>
  </fills>
  <borders count="2">
    <border/>
    <border><left style="thin"><color rgb="FFCBD5E1"/></left><right style="thin"><color rgb="FFCBD5E1"/></right><top style="thin"><color rgb="FFCBD5E1"/></top><bottom style="thin"><color rgb="FFCBD5E1"/></bottom></border>
  </borders>
  <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
  <cellXfs count="4">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0"/>
    <xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="2" fillId="2" borderId="1" xfId="0"/>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyAlignment="1"><alignment horizontal="right"/></xf>
  </cellXfs>
</styleSheet>"""

    wb_sheets = "".join(f'<sheet name="{xml_escape(name)}" sheetId="{i+1}" r:id="rId{i+1}"/>' for i, name in enumerate(sheet_names))
    workbook_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
          xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets>{wb_sheets}</sheets>
</workbook>"""

    wb_rels = "".join(
        f'<Relationship Id="rId{i+1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i+1}.xml"/>'
        for i in range(len(sheet_names))
    ) + f'<Relationship Id="rId{len(sheet_names)+1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
    workbook_rels_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{wb_rels}</Relationships>"""

    root_rels_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>"""

    sheet_overrides = "".join(
        f'<Override PartName="/xl/worksheets/sheet{i+1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for i in range(len(sheet_names))
    )
    chart_overrides = "".join(
        f'<Override PartName="/xl/charts/chart{i+1}.xml" ContentType="application/vnd.openxmlformats-officedocument.drawingml.chart+xml"/>'
        for i in range(4)
    )
    content_types_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Default Extension="png" ContentType="image/png"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
  <Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>
  <Override PartName="/xl/drawings/drawing1.xml" ContentType="application/vnd.openxmlformats-officedocument.drawing+xml"/>
  <Override PartName="/xl/drawings/drawing2.xml" ContentType="application/vnd.openxmlformats-officedocument.drawing+xml"/>
  {sheet_overrides}{chart_overrides}
</Types>"""

    with zipfile.ZipFile(out_xlsx, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types_xml)
        z.writestr("_rels/.rels", root_rels_xml)
        z.writestr("xl/workbook.xml", workbook_xml)
        z.writestr("xl/_rels/workbook.xml.rels", workbook_rels_xml)
        z.writestr("xl/styles.xml", styles_xml)

        for i, s_xml in enumerate(sheets_xml):
            z.writestr(f"xl/worksheets/sheet{i+1}.xml", s_xml)

        z.writestr("xl/worksheets/_rels/sheet1.xml.rels", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/drawing" Target="../drawings/drawing1.xml"/>
</Relationships>""")
        z.writestr("xl/worksheets/_rels/sheet2.xml.rels", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/drawing" Target="../drawings/drawing2.xml"/>
</Relationships>""")

        z.writestr("xl/drawings/drawing1.xml", drawing1_xml)
        z.writestr("xl/drawings/_rels/drawing1.xml.rels", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart" Target="../charts/chart1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart" Target="../charts/chart2.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart" Target="../charts/chart3.xml"/>
  <Relationship Id="rId4" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart" Target="../charts/chart4.xml"/>
</Relationships>""")
        for idx_c, c_xml in enumerate(charts, start=1):
            z.writestr(f"xl/charts/chart{idx_c}.xml", c_xml)

        z.writestr("xl/drawings/drawing2.xml", drawing2_xml)
        z.writestr("xl/drawings/_rels/drawing2.xml.rels", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/image1.png"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/image2.png"/>
</Relationships>""")
        z.write(png_sc, "xl/media/image1.png")
        z.write(png_hk, "xl/media/image2.png")


def validate_ooxml_package(xlsx_path):
    with zipfile.ZipFile(xlsx_path, "r") as z:
        names = set(z.namelist())
        for name in names:
            if name.endswith(".xml") or name.endswith(".rels"):
                ET.fromstring(z.read(name))
        for name in names:
            if name.endswith(".rels"):
                base_dir = os.path.dirname(os.path.dirname(name))
                rels_root = ET.fromstring(z.read(name))
                for rel in rels_root:
                    target = rel.attrib.get("Target", "")
                    resolved = target.lstrip("/") if target.startswith("/") else os.path.normpath(os.path.join(base_dir, target)).replace("\\", "/")
                    assert resolved in names, f"断链关系: {name} -> {resolved}"
    return True


if __name__ == "__main__":
    stats = run_pipeline()
    render_png_via_headless_chrome(build_dashboard_html(stats, "sc"), OUT_PNG_SC)
    render_png_via_headless_chrome(build_dashboard_html(stats, "hk"), OUT_PNG_HK)

    w_sc, h_sc = verify_png_dimensions(OUT_PNG_SC)
    w_hk, h_hk = verify_png_dimensions(OUT_PNG_HK)

    generate_dynamic_xlsx(stats, OUT_PNG_SC, OUT_PNG_HK, OUT_XLSX)
    assert validate_ooxml_package(OUT_XLSX), "OOXML 校验失败"

    print("=== 长隆舆情分析流水线执行与质检完成 ===")
    print(f"1. 清洗帖文 CSV : {OUT_POSTS_CSV} ({len(stats['cleaned_posts'])} 条)")
    print(f"2. 清洗评论 CSV : {OUT_COMMENTS_CSV} ({len(stats['cleaned_comms'])} 条)")
    print(f"3. 复核抽样 CSV : {OUT_SAMPLE_CSV} ({len(stats['samples'])} 条)")
    print(f"4. 简体高清看板 : {OUT_PNG_SC} ({w_sc}x{h_sc}px)")
    print(f"5. 粤语高清看板 : {OUT_PNG_HK} ({w_hk}x{h_hk}px)")
    print(f"6. 动态Excel看板: {OUT_XLSX} (10 Sheets · 四模块完整输出)")