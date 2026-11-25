# -*- coding: utf-8 -*-
"""
环球影城（北京 UBR / 日本 USJ）小红书数据清洗、情绪分类、方面提取与 Dashboard 9-Sheet 生成脚本
完全对齐香港海洋公园小红书参考数据集 (xhs_search_20261031_160547.xlsx) 的 9 个工作表结构：
1. notes
2. comments
3. 关键发现摘要
4. 帖子明细_含情绪与方面
5. 评论明细_含情绪与方面
6. 按关键词汇总
7. 方面情绪矩阵_帖子
8. 方面情绪矩阵_评论
9. 高互动帖子Top30

使用方法：
在 MediaCrawler-main 根目录下运行：
    uv run python build_universal_dashboard_data.py
"""

from __future__ import annotations

import csv
import glob
import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


# ==================== 1. 园区归属识别规则 ====================
PARK_RULES: Dict[str, List[str]] = {
    "北京环球影城": [
        "北京环球", "北环", "ubr", "通州", "哈利波特的魔法世界", "霸天虎过山车", "威震天",
        "功夫熊猫", "变形金刚基地", "未来水世界", "三把扫帚", "大黄蜂回旋机", "禁忌之旅",
        "鹰马飞行", "小黄人乐园", "环球大巡游", "酷巧", "城市大道",
    ],
    "日本环球影城": [
        "日本环球", "大阪环球", "大阪", "usj", "马里奥", "超级任天堂", "任天堂", "库巴",
        "耀西", "咚奇刚", "大白鲨", "飞天翼龙", "好莱坞美梦", "蜘蛛侠", "鬼灭之刃",
        "柯南", "整理券", "区域入场券", "关西",
    ],
}

# ==================== 2. 八大评价方面 (Aspect) 词典（对齐海洋公园研究维度） ====================
ASPECT_KEYWORDS: Dict[str, List[str]] = {
    "排队与等待": [
        "排队", "等候", "等待", "排了", "分钟", "小时", "人多", "人少", "拥挤",
        "人挤人", "丝滑", "秒进", "不用排", "单人通道", "single rider", "队伍", "罚站",
    ],
    "优速通与预约": [
        "优速通", "快通", "快速通行", "express", "整理券", "预约", "抢票", "抽选",
        "确约券", "早享", "提前入园", "vip", "插队", "预约入园", "时段",
    ],
    "路线与动线规划": [
        "攻略", "路线", "动线", "行程", "顺序", "先冲", "顶门", "入园", "二刷",
        "怎么玩", "不走回头路", "暴走", "步数", "地图", "园区", "开门", "闭园",
    ],
    "天气与季节影响": [
        "天气", "下雨", "暴雨", "大风", "台风", "太晒", "高温", "暴晒", "中暑",
        "太冷", "降温", "冬天", "夏天", "雨衣", "停运", "取消", "万圣节", "圣诞", "春季",
    ],
    "餐饮与周边消费": [
        "黄油啤酒", "三把扫帚", "餐厅", "好吃", "难吃", "美食", "小吃", "爆米花桶",
        "魔杖", "周边", "发箍", "纪念品", "物价", "套餐", "火鸡腿", "可乐", "买买买",
    ],
    "游乐设施与表演": [
        "过山车", "霸天虎", "禁忌之旅", "飞天翼龙", "马里奥赛车", "大白鲨", "好莱坞美梦",
        "花车", "巡游", "灯光秀", "烟花", "演出", "表演", "未来水世界", "不可驯服",
        "好玩", "刺激", "晕", "项目", "互动", "拍照", "出片",
    ],
    "App与数字触点": [
        "app", "小程序", "扫码", "电子地图", "绑定", "门票绑定", "导航", "实时排队",
        "预计等待", "能量手环", "手环", "集章", "金币", "打卡", "wifi", "信号", "充电宝",
    ],
    "票价与性价比": [
        "门票", "票价", "年卡", "季卡", "划算", "值回票价", "超值", "不值", "太贵",
        "刺客", "智商税", "性价比", "退票", "省钱", "羊毛", "大学生票",
    ],
}

# ==================== 3. 情绪分类词典（正面 / 负面 / 反转与程度词） ====================
POSITIVE_WORDS: List[str] = [
    "好玩", "值得", "推荐", "开心", "快乐", "震撼", "刺激", "丝滑", "必冲", "必玩",
    "喜欢", "绝美", "出片", "超出预期", "值回票价", "划算", "好吃", "热情", "天花板",
    "封神", "幸福", "圆满", "省心", "不虚此行", "二刷", "三刷", "太棒", "满分", "惊艳",
    "神仙", "友友", "宝藏", "冲就完了", "不踩雷", "很赞", "完美",
]

NEGATIVE_WORDS: List[str] = [
    "避雷", "踩雷", "坑", "太贵", "刺客", "不值", "智商税", "难吃", "排队太久", "排死",
    "崩溃", "累死", "断腿", "罚站", "黄牛", "插队", "态度差", "停运", "故障", "后悔",
    "失望", "无聊", "晕吐", "太晒", "太冷", "冻死", "热死", "人挤人", "灾难", "不推荐",
    "退钱", "鸡肋", "敷衍", "糟糕", "离谱", "烦",
]

NEGATION_WORDS: List[str] = ["不", "没", "没有", "别", "莫", "未", "不算", "毫不", "并非"]


# ==================== 4. 工具函数 ====================
def parse_cn_number(val: Any) -> int:
    """将小红书形如 '1.3万'、'2,345'、'100+' 的字符串安全转换为整数"""
    if val is None or val == "":
        return 0
    if isinstance(val, (int, float)):
        return int(val)
    s = str(val).strip().replace(",", "").replace("+", "")
    if not s or s.lower() in ("none", "nan", "null"):
        return 0
    try:
        if "万" in s or "w" in s.lower():
            num_part = re.sub(r"[^\d\.]", "", s)
            return int(float(num_part) * 10000) if num_part else 0
        if "亿" in s:
            num_part = re.sub(r"[^\d\.]", "", s)
            return int(float(num_part) * 100000000) if num_part else 0
        num_part = re.sub(r"[^\d\.-]", "", s)
        return int(float(num_part)) if num_part else 0
    except Exception:
        return 0


def format_timestamp(ts_val: Any) -> str:
    """将毫秒或秒级时间戳转换为 YYYY-MM-DD HH:MM:SS"""
    if not ts_val:
        return ""
    try:
        ts = float(ts_val)
        if ts > 1e11:  # 毫秒时间戳
            ts = ts / 1000.0
        if ts <= 0:
            return ""
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return str(ts_val)


def ensure_creator_hash(val: Any, fallback_id: Any = "") -> str:
    """确保 creator_hash 存在且为 16 位脱敏哈希"""
    if val and str(val).strip() and str(val).strip().lower() != "none":
        return str(val).strip()
    raw = str(fallback_id or "anonymous")
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def ensure_masked_nickname(name: Any) -> str:
    """对未脱敏的昵称做首尾保留、中间打星号处理"""
    if not name:
        return "匿***户"
    s = str(name).strip()
    if "***" in s:
        return s
    if len(s) <= 1:
        return s + "***"
    if len(s) == 2:
        return s[0] + "***"
    return s[0] + "***" + s[-1]


def clean_text_content(*parts: Any) -> str:
    """合并文本并去除多余空白"""
    joined = " ".join(str(p).strip() for p in parts if p and str(p).strip().lower() != "none")
    return re.sub(r"\s+", " ", joined).strip()


def detect_park(text: str, source_keyword: str = "") -> str:
    """根据检索词与文本内容识别所属环球影城园区"""
    kw_lower = (source_keyword or "").lower()
    txt_lower = (text or "").lower()

    if any(k in kw_lower for k in ["北京", "北环", "ubr"]):
        return "北京环球影城"
    if any(k in kw_lower for k in ["日本", "大阪", "usj"]):
        return "日本环球影城"

    bj_hits = sum(1 for w in PARK_RULES["北京环球影城"] if w in txt_lower)
    jp_hits = sum(1 for w in PARK_RULES["日本环球影城"] if w in txt_lower)

    if bj_hits > jp_hits:
        return "北京环球影城"
    if jp_hits > bj_hits:
        return "日本环球影城"
    return "北京环球影城" if "北京" in kw_lower else ("日本环球影城" if "日本" in kw_lower else "北京环球影城")


def extract_aspects(text: str) -> List[str]:
    """提取文本命中的评价方面列表"""
    if not text:
        return ["其他综合体验"]
    txt_lower = text.lower()
    matched: List[str] = []
    for aspect, kw_list in ASPECT_KEYWORDS.items():
        if any(kw in txt_lower for kw in kw_list):
            matched.append(aspect)
    return matched if matched else ["其他综合体验"]


def evaluate_sentiment(text: str) -> Tuple[str, int]:
    """基于关键词与否定窗口规则估算文本情绪倾向与得分"""
    if not text:
        return "中性", 0
    txt = text.lower()
    score = 0

    for pw in POSITIVE_WORDS:
        for m in re.finditer(re.escape(pw), txt):
            start = max(0, m.start() - 3)
            prefix = txt[start:m.start()]
            if pw in ("不踩雷", "不虚此行"):
                score += 2
            elif any(neg in prefix for neg in NEGATION_WORDS):
                score -= 1
            else:
                score += 1

    for nw in NEGATIVE_WORDS:
        for m in re.finditer(re.escape(nw), txt):
            start = max(0, m.start() - 3)
            prefix = txt[start:m.start()]
            if any(neg in prefix for neg in NEGATION_WORDS):
                score += 1
            else:
                score -= 1

    if score >= 1:
        return "正面", score
    if score <= -1:
        return "负面", score
    return "中性", 0


# ==================== 5. 读取原始爬取数据（智能识别所有 CSV，自动修复误改名） ====================
def load_raw_data(base_dir: Path) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    自动扫描 data/xhs/ 下的所有 CSV、JSONL、JSON 文件：
    - 自动修复被误改名为 '  .csv' 的昨日帖子文件
    - 根据表头字段（note_id / comment_id）智能识别帖子表与评论表，确保新旧批次 100% 合并
    """
    notes_list: List[Dict[str, Any]] = []
    comments_list: List[Dict[str, Any]] = []

    data_xhs_dir = base_dir / "data" / "xhs"
    if not data_xhs_dir.exists():
        return notes_list, comments_list

    # 自动恢复被误改名为空格的 search_contents_2026-11-17.csv
    misnamed_csv = data_xhs_dir / "csv" / "  .csv"
    restored_csv = data_xhs_dir / "csv" / "search_contents_2026-11-17.csv"
    if misnamed_csv.exists() and not restored_csv.exists():
        try:
            misnamed_csv.rename(restored_csv)
            print(f"[自动修复] 已将误改名的 '{misnamed_csv.name}' 恢复为 '{restored_csv.name}'")
        except Exception:
            pass

    # 1. 扫描 data/xhs/csv/ 下所有 .csv 文件，按列名自动归类
    for csv_path in sorted(glob.glob(str(data_xhs_dir / "csv" / "*.csv"))):
        with open(csv_path, "r", encoding="utf-8-sig", errors="replace") as f:
            reader = csv.DictReader(f)
            fieldnames = set(reader.fieldnames or [])
            if "comment_id" in fieldnames:
                for row in reader:
                    if row.get("comment_id"):
                        comments_list.append(dict(row))
            elif "note_id" in fieldnames:
                for row in reader:
                    if row.get("note_id"):
                        notes_list.append(dict(row))

    # 2. 读取 JSONL
    for jsonl_path in sorted(glob.glob(str(data_xhs_dir / "jsonl" / "*contents*.jsonl"))):
        with open(jsonl_path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.strip():
                    try:
                        item = json.loads(line)
                        if item.get("note_id"):
                            notes_list.append(item)
                    except Exception:
                        pass

    for jsonl_path in sorted(glob.glob(str(data_xhs_dir / "jsonl" / "*comments*.jsonl"))):
        with open(jsonl_path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.strip():
                    try:
                        item = json.loads(line)
                        if item.get("comment_id"):
                            comments_list.append(item)
                    except Exception:
                        pass

    # 3. 读取 JSON
    for json_path in sorted(glob.glob(str(data_xhs_dir / "json" / "*contents*.json"))):
        try:
            with open(json_path, "r", encoding="utf-8", errors="replace") as f:
                items = json.load(f)
                if isinstance(items, list):
                    notes_list.extend(i for i in items if isinstance(i, dict) and i.get("note_id"))
        except Exception:
            pass

    for json_path in sorted(glob.glob(str(data_xhs_dir / "json" / "*comments*.json"))):
        try:
            with open(json_path, "r", encoding="utf-8", errors="replace") as f:
                items = json.load(f)
                if isinstance(items, list):
                    comments_list.extend(i for i in items if isinstance(i, dict) and i.get("comment_id"))
        except Exception:
            pass

    return notes_list, comments_list


# ==================== 6. Excel 样式辅助函数 ====================
HEADER_FILL = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
SUBHEADER_FILL = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
ZEBRA_FILL = PatternFill(start_color="F9FAFC", end_color="F9FAFC", fill_type="solid")
HEADER_FONT = Font(name="Microsoft YaHei", bold=True, color="FFFFFF", size=10)
TITLE_FONT = Font(name="Microsoft YaHei", bold=True, color="1F4E78", size=12)
BODY_FONT = Font(name="Microsoft YaHei", bold=False, color="000000", size=10)
BOLD_FONT = Font(name="Microsoft YaHei", bold=True, color="000000", size=10)
THIN_BORDER = Border(
    left=Side(style="thin", color="D9D9D9"),
    right=Side(style="thin", color="D9D9D9"),
    top=Side(style="thin", color="D9D9D9"),
    bottom=Side(style="thin", color="D9D9D9"),
)


def write_table_to_sheet(
    ws,
    headers: List[str],
    rows: List[List[Any]],
    start_row: int = 1,
    percent_cols: Optional[List[int]] = None,
) -> int:
    """将表头与数据行写入指定工作表并应用统一汇报样式"""
    percent_cols = percent_cols or []

    for col_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=start_row, column=col_idx, value=h)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER

    current_row = start_row + 1
    for r_idx, row_vals in enumerate(rows):
        fill = ZEBRA_FILL if r_idx % 2 == 1 else None
        for col_idx, val in enumerate(row_vals, start=1):
            cell = ws.cell(row=current_row, column=col_idx, value=val)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            if fill:
                cell.fill = fill
            if col_idx in percent_cols and isinstance(val, (int, float)):
                cell.number_format = "0.0%"
                cell.alignment = Alignment(horizontal="right", vertical="center")
            elif isinstance(val, (int, float)):
                cell.alignment = Alignment(horizontal="right", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
        current_row += 1

    return current_row


def auto_fit_sheet_columns(ws, max_width: int = 48, min_width: int = 12):
    """自动调整列宽并冻结首行"""
    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col[:200]:  # 采样前 200 行提速
            val_str = str(cell.value or "")
            cn_chars = len(re.findall(r"[\u4e00-\u9fff]", val_str))
            est_len = len(val_str) + int(cn_chars * 0.7)
            if est_len > max_len:
                max_len = est_len
        ws.column_dimensions[col_letter].width = min(max(max_len + 3, min_width), max_width)


# ==================== 7. 核心构建逻辑：生成唯一合并版 9-Sheet 工作簿与备份表 ====================
NOTE_RAW_COLS = [
    "note_id", "type", "title", "desc", "video_url", "time", "last_update_time",
    "creator_hash", "nickname", "liked_count", "collected_count", "comment_count",
    "share_count", "image_list", "tag_list", "last_modify_ts", "note_url",
    "source_keyword", "xsec_token",
]

COMMENT_RAW_COLS = [
    "comment_id", "create_time", "note_id", "content", "creator_hash", "nickname",
    "sub_comment_count", "pictures", "parent_comment_id", "last_modify_ts", "like_count",
]


def build_workbooks(
    raw_notes: List[Dict[str, Any]],
    raw_comments: List[Dict[str, Any]],
    output_dir: Path,
) -> Tuple[Path, Path, int, int, int]:
    """
    清理历史碎片文件，始终生成唯一的合并版 Excel 文件：
    1. xhs_universal_combined_backup.xlsx（仅含合并去重后的原始 notes 与 comments 两个 Sheet）
    2. xhs_universal_combined_dashboard.xlsx（完整合并版 9 个 Sheet，供 Dashboard 与报告使用）
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    # 自动清理旧的按时间戳命名的重复文件（解决文件夹内十几个表格的问题）
    removed_count = 0
    for old_xlsx in output_dir.glob("xhs_search_*.xlsx"):
        try:
            old_xlsx.unlink()
            removed_count += 1
        except Exception:
            pass
    if removed_count > 0:
        print(f"[自动清理] 已清理 dashboard_output 目录下 {removed_count} 个历史碎片表格文件")

    backup_path = output_dir / "xhs_universal_combined_backup.xlsx"
    main_path = output_dir / "xhs_universal_combined_dashboard.xlsx"

    # 标准化原始 notes（保留按关键词检索的记录，同时建立 note_id -> 详情映射）
    normalized_notes: List[Dict[str, Any]] = []
    note_lookup: Dict[str, Dict[str, Any]] = {}
    seen_note_kw = set()

    for n in raw_notes:
        nid = str(n.get("note_id", "")).strip()
        kw = str(n.get("source_keyword", "")).strip()
        if not nid:
            continue
        dedup_key = (nid, kw)
        if dedup_key in seen_note_kw:
            continue
        seen_note_kw.add(dedup_key)

        item = {col: n.get(col, "") for col in NOTE_RAW_COLS}
        item["creator_hash"] = ensure_creator_hash(n.get("creator_hash"), n.get("user_id", nid))
        item["nickname"] = ensure_masked_nickname(n.get("nickname"))
        normalized_notes.append(item)
        if nid not in note_lookup:
            note_lookup[nid] = item

    # 标准化原始 comments（按 comment_id 去重）
    normalized_comments: List[Dict[str, Any]] = []
    seen_cid = set()
    for c in raw_comments:
        cid = str(c.get("comment_id", "")).strip()
        if not cid or cid in seen_cid:
            continue
        seen_cid.add(cid)
        item = {col: c.get(col, "") for col in COMMENT_RAW_COLS}
        item["creator_hash"] = ensure_creator_hash(c.get("creator_hash"), c.get("user_id", cid))
        item["nickname"] = ensure_masked_nickname(c.get("nickname"))
        normalized_comments.append(item)

    # ---------- 生成备份工作簿 (2 Sheets: notes, comments) ----------
    wb_backup = openpyxl.Workbook()
    ws_b_notes = wb_backup.active
    ws_b_notes.title = "notes"
    write_table_to_sheet(
        ws_b_notes,
        NOTE_RAW_COLS,
        [[n.get(c, "") for c in NOTE_RAW_COLS] for n in normalized_notes],
    )
    auto_fit_sheet_columns(ws_b_notes)

    ws_b_comments = wb_backup.create_sheet("comments")
    write_table_to_sheet(
        ws_b_comments,
        COMMENT_RAW_COLS,
        [[c.get(col, "") for col in COMMENT_RAW_COLS] for c in normalized_comments],
    )
    auto_fit_sheet_columns(ws_b_comments)
    wb_backup.save(backup_path)

    # ---------- 构建增强明细数据 ----------
    enriched_notes: List[Dict[str, Any]] = []
    for n in normalized_notes:
        clean_txt = clean_text_content(n.get("title"), n.get("desc"), n.get("tag_list"))
        park = detect_park(clean_txt, n.get("source_keyword", ""))
        sentiment, s_score = evaluate_sentiment(clean_txt)
        aspects = extract_aspects(clean_txt)
        liked_num = parse_cn_number(n.get("liked_count"))
        collected_num = parse_cn_number(n.get("collected_count"))
        comment_num = parse_cn_number(n.get("comment_count"))
        share_num = parse_cn_number(n.get("share_count"))
        interaction_total = liked_num + collected_num + comment_num + share_num

        en = dict(n)
        en.update({
            "park": park,
            "publish_date": format_timestamp(n.get("time")),
            "liked_num": liked_num,
            "collected_num": collected_num,
            "comment_num": comment_num,
            "share_num": share_num,
            "interaction_total": interaction_total,
            "clean_text": clean_txt,
            "sentiment": sentiment,
            "sentiment_score": s_score,
            "aspects_list": aspects,
            "aspects": ",".join(aspects),
            "primary_aspect": aspects[0] if aspects else "其他综合体验",
        })
        enriched_notes.append(en)
        note_lookup[n["note_id"]] = en

    enriched_comments: List[Dict[str, Any]] = []
    for c in normalized_comments:
        parent_note = note_lookup.get(c["note_id"], {})
        clean_txt = clean_text_content(c.get("content"))
        source_kw = parent_note.get("source_keyword", "")
        park = parent_note.get("park") or detect_park(clean_txt, source_kw)
        sentiment, s_score = evaluate_sentiment(clean_txt)
        aspects = extract_aspects(clean_txt)
        like_num = parse_cn_number(c.get("like_count"))
        sub_num = parse_cn_number(c.get("sub_comment_count"))

        ec = dict(c)
        ec.update({
            "park": park,
            "source_keyword": source_kw,
            "note_title": parent_note.get("title", ""),
            "comment_date": format_timestamp(c.get("create_time")),
            "like_num": like_num,
            "sub_comment_num": sub_num,
            "clean_text": clean_txt,
            "sentiment": sentiment,
            "sentiment_score": s_score,
            "aspects_list": aspects,
            "aspects": ",".join(aspects),
            "primary_aspect": aspects[0] if aspects else "其他综合体验",
        })
        enriched_comments.append(ec)

    # ---------- 生成主工作簿 (9 Sheets) ----------
    wb = openpyxl.Workbook()

    # Sheet 1: notes
    ws_notes = wb.active
    ws_notes.title = "notes"
    write_table_to_sheet(
        ws_notes,
        NOTE_RAW_COLS,
        [[n.get(c, "") for c in NOTE_RAW_COLS] for n in normalized_notes],
    )
    ws_notes.freeze_panes = "A2"
    auto_fit_sheet_columns(ws_notes)

    # Sheet 2: comments
    ws_comments = wb.create_sheet("comments")
    write_table_to_sheet(
        ws_comments,
        COMMENT_RAW_COLS,
        [[c.get(col, "") for col in COMMENT_RAW_COLS] for c in normalized_comments],
    )
    ws_comments.freeze_panes = "A2"
    auto_fit_sheet_columns(ws_comments)

    # Sheet 3: 关键发现摘要
    ws_summary = wb.create_sheet("关键发现摘要")
    ws_summary.cell(row=1, column=1, value="关键发现摘要（方法：关键词/规则估算）").font = TITLE_FONT

    summary_headers = [
        "公园", "帖子样本量(含各词命中)", "全局唯一去重帖子数", "去重评论样本量",
        "正面占比(帖)", "中性占比(帖)", "负面占比(帖)",
        "正面占比(评)", "中性占比(评)", "负面占比(评)",
        "高频正向方面(Top3)", "高频负向方面(Top3)",
    ]
    summary_rows = []
    parks_order = ["北京环球影城", "日本环球影城", "全部环球样本合计"]

    for p_name in parks_order:
        if p_name == "全部环球样本合计":
            p_notes = enriched_notes
            p_comments = enriched_comments
        else:
            p_notes = [x for x in enriched_notes if x["park"] == p_name]
            p_comments = [x for x in enriched_comments if x["park"] == p_name]

        n_cnt = len(p_notes)
        uniq_n_cnt = len({x["note_id"] for x in p_notes})
        c_cnt = len(p_comments)

        n_pos = sum(1 for x in p_notes if x["sentiment"] == "正面") / n_cnt if n_cnt else 0.0
        n_neu = sum(1 for x in p_notes if x["sentiment"] == "中性") / n_cnt if n_cnt else 0.0
        n_neg = sum(1 for x in p_notes if x["sentiment"] == "负面") / n_cnt if n_cnt else 0.0

        c_pos = sum(1 for x in p_comments if x["sentiment"] == "正面") / c_cnt if c_cnt else 0.0
        c_neu = sum(1 for x in p_comments if x["sentiment"] == "中性") / c_cnt if c_cnt else 0.0
        c_neg = sum(1 for x in p_comments if x["sentiment"] == "负面") / c_cnt if c_cnt else 0.0

        pos_aspect_counts: Dict[str, int] = {}
        neg_aspect_counts: Dict[str, int] = {}
        for item in p_notes + p_comments:
            for asp in item["aspects_list"]:
                if asp == "其他综合体验":
                    continue
                if item["sentiment"] == "正面":
                    pos_aspect_counts[asp] = pos_aspect_counts.get(asp, 0) + 1
                elif item["sentiment"] == "负面":
                    neg_aspect_counts[asp] = neg_aspect_counts.get(asp, 0) + 1

        top_pos = "、".join(
            f"{k}({v})" for k, v in sorted(pos_aspect_counts.items(), key=lambda x: x[1], reverse=True)[:3]
        ) or "暂无明显集中项"
        top_neg = "、".join(
            f"{k}({v})" for k, v in sorted(neg_aspect_counts.items(), key=lambda x: x[1], reverse=True)[:3]
        ) or "暂无明显集中项"

        summary_rows.append([
            p_name, n_cnt, uniq_n_cnt, c_cnt,
            n_pos, n_neu, n_neg,
            c_pos, c_neu, c_neg,
            top_pos, top_neg,
        ])

    next_r = write_table_to_sheet(
        ws_summary,
        summary_headers,
        summary_rows,
        start_row=3,
        percent_cols=[5, 6, 7, 8, 9, 10],
    )

    next_r += 2
    ws_summary.cell(row=next_r, column=1, value="面向香港海洋公园（Ocean Park）客流预测与触点设计的核心监控指标映射").font = TITLE_FONT
    mapping_headers = ["分析维度", "小红书高频信号（北京环球 / 日本 USJ）", "转化为海洋公园 Dashboard 监控指标", "对应海洋公园落地方案"]
    mapping_rows = [
        [
            "排队与动线规划",
            "顶门冲刺方向、热门项目排队分钟数、Single Rider 单人通道经验、分区拥挤反馈",
            "排队负面情绪率、热门项目讨论热度指数、上下山（海滨 vs 高峰）动线提及比",
            "利用缆车+海洋列车双向闸机计数校准在场人数，并在排队等待点位部署抽奖问卷",
        ],
        [
            "优速通与预约机制",
            "USJ 任天堂整理券/确约券抢票讨论、北京环球优速通性价比与回本阈值探讨",
            "优速通/整理券供需紧张度指数、预约规则困惑率（负面/中性评论占比）",
            "坚持入园免预约以保障体验，将单项目 Ocean FasTrack 作为入园/排队画像问卷核心激励",
        ],
        [
            "App与数字触点",
            "官方 App 电子地图找路、实时等待时间查询、马里奥能量手环扫码集章打卡",
            "数字触点提及率、地图/扫码互动正向反馈占比",
            "在 map.oceanpark.com.hk 部署渐进式价值捕获与大熊猫保育问答电子勋章",
        ],
        [
            "天气与季节影响",
            "大风/暴雨导致室外过山车停运吐槽、高温暴晒/寒潮对室内场馆的挤兑效应",
            "天气敏感度指数（天气相关帖负面率）、季节性活动（万圣节/圣诞）声量前置弹性",
            "引入天气修正系数动态调整山上/山下客流预测，恶劣天气触发室内展馆分流推送",
        ],
    ]
    write_table_to_sheet(ws_summary, mapping_headers, mapping_rows, start_row=next_r + 1)
    auto_fit_sheet_columns(ws_summary)

    # Sheet 4: 帖子明细_含情绪与方面
    ws_notes_en = wb.create_sheet("帖子明细_含情绪与方面")
    notes_en_cols = NOTE_RAW_COLS + [
        "park", "publish_date", "liked_num", "collected_num",
        "comment_num", "share_num", "interaction_total",
        "clean_text", "sentiment", "sentiment_score", "aspects", "primary_aspect",
    ]
    write_table_to_sheet(
        ws_notes_en,
        notes_en_cols,
        [[n.get(c, "") for c in notes_en_cols] for n in enriched_notes],
    )
    ws_notes_en.freeze_panes = "A2"
    auto_fit_sheet_columns(ws_notes_en)

    # Sheet 5: 评论明细_含情绪与方面
    ws_comments_en = wb.create_sheet("评论明细_含情绪与方面")
    comments_en_cols = COMMENT_RAW_COLS + [
        "park", "source_keyword", "note_title", "comment_date",
        "like_num", "sub_comment_num", "clean_text",
        "sentiment", "sentiment_score", "aspects", "primary_aspect",
    ]
    write_table_to_sheet(
        ws_comments_en,
        comments_en_cols,
        [[c.get(col, "") for col in comments_en_cols] for c in enriched_comments],
    )
    ws_comments_en.freeze_panes = "A2"
    auto_fit_sheet_columns(ws_comments_en)

    # Sheet 6: 按关键词汇总
    ws_kw = wb.create_sheet("按关键词汇总")
    kw_headers = [
        "source_keyword", "所属园区", "帖子总数", "去重帖子数", "关联评论数",
        "总点赞数", "平均点赞数", "总收藏数", "平均收藏数",
        "总评论数(帖面)", "总分享数", "平均总互动量",
        "正面帖子数", "中性帖子数", "负面帖子数", "正面率", "负面率",
    ]
    kw_groups: Dict[str, List[Dict[str, Any]]] = {}
    for n in enriched_notes:
        k = n.get("source_keyword") or "未分类关键词"
        kw_groups.setdefault(k, []).append(n)

    kw_rows = []
    for k, k_notes in kw_groups.items():
        cnt = len(k_notes)
        uniq_ids = {x["note_id"] for x in k_notes}
        k_comments = [c for c in enriched_comments if c["note_id"] in uniq_ids]
        park_mode = k_notes[0]["park"] if k_notes else ""
        sum_like = sum(x["liked_num"] for x in k_notes)
        sum_coll = sum(x["collected_num"] for x in k_notes)
        sum_comm = sum(x["comment_num"] for x in k_notes)
        sum_share = sum(x["share_num"] for x in k_notes)
        sum_inter = sum(x["interaction_total"] for x in k_notes)

        pos_c = sum(1 for x in k_notes if x["sentiment"] == "正面")
        neu_c = sum(1 for x in k_notes if x["sentiment"] == "中性")
        neg_c = sum(1 for x in k_notes if x["sentiment"] == "负面")

        kw_rows.append([
            k, park_mode, cnt, len(uniq_ids), len(k_comments),
            sum_like, round(sum_like / cnt, 1) if cnt else 0,
            sum_coll, round(sum_coll / cnt, 1) if cnt else 0,
            sum_comm, sum_share, round(sum_inter / cnt, 1) if cnt else 0,
            pos_c, neu_c, neg_c,
            pos_c / cnt if cnt else 0.0,
            neg_c / cnt if cnt else 0.0,
        ])

    write_table_to_sheet(ws_kw, kw_headers, kw_rows, percent_cols=[16, 17])
    ws_kw.freeze_panes = "A2"
    auto_fit_sheet_columns(ws_kw)

    # Sheet 7: 方面情绪矩阵_帖子
    ws_asp_notes = wb.create_sheet("方面情绪矩阵_帖子")
    asp_n_headers = [
        "公园", "评价方面(Aspect)", "提及帖子数", "占该园帖子比例",
        "正面数", "中性数", "负面数",
        "正面占比", "中性占比", "负面占比",
        "净情绪得分(NSS)", "平均互动量",
    ]
    asp_n_rows = []
    all_aspects = list(ASPECT_KEYWORDS.keys()) + ["其他综合体验"]
    for p_name in ["北京环球影城", "日本环球影城"]:
        p_notes = [x for x in enriched_notes if x["park"] == p_name]
        p_total = len(p_notes)
        for asp in all_aspects:
            matched_n = [x for x in p_notes if asp in x["aspects_list"]]
            m_cnt = len(matched_n)
            if m_cnt == 0:
                continue
            pos_c = sum(1 for x in matched_n if x["sentiment"] == "正面")
            neu_c = sum(1 for x in matched_n if x["sentiment"] == "中性")
            neg_c = sum(1 for x in matched_n if x["sentiment"] == "负面")
            pos_r = pos_c / m_cnt
            neu_r = neu_c / m_cnt
            neg_r = neg_c / m_cnt
            avg_inter = round(sum(x["interaction_total"] for x in matched_n) / m_cnt, 1)
            asp_n_rows.append([
                p_name, asp, m_cnt, m_cnt / p_total if p_total else 0.0,
                pos_c, neu_c, neg_c,
                pos_r, neu_r, neg_r,
                pos_r - neg_r, avg_inter,
            ])

    write_table_to_sheet(ws_asp_notes, asp_n_headers, asp_n_rows, percent_cols=[4, 8, 9, 10, 11])
    ws_asp_notes.freeze_panes = "A2"
    auto_fit_sheet_columns(ws_asp_notes)

    # Sheet 8: 方面情绪矩阵_评论
    ws_asp_comments = wb.create_sheet("方面情绪矩阵_评论")
    asp_c_headers = [
        "公园", "评价方面(Aspect)", "提及评论数", "占该园评论比例",
        "正面数", "中性数", "负面数",
        "正面占比", "中性占比", "负面占比",
        "净情绪得分(NSS)", "平均点赞数",
    ]
    asp_c_rows = []
    for p_name in ["北京环球影城", "日本环球影城"]:
        p_comments = [x for x in enriched_comments if x["park"] == p_name]
        p_total = len(p_comments)
        for asp in all_aspects:
            matched_c = [x for x in p_comments if asp in x["aspects_list"]]
            m_cnt = len(matched_c)
            if m_cnt == 0:
                continue
            pos_c = sum(1 for x in matched_c if x["sentiment"] == "正面")
            neu_c = sum(1 for x in matched_c if x["sentiment"] == "中性")
            neg_c = sum(1 for x in matched_c if x["sentiment"] == "负面")
            pos_r = pos_c / m_cnt
            neu_r = neu_c / m_cnt
            neg_r = neg_c / m_cnt
            avg_like = round(sum(x["like_num"] for x in matched_c) / m_cnt, 1)
            asp_c_rows.append([
                p_name, asp, m_cnt, m_cnt / p_total if p_total else 0.0,
                pos_c, neu_c, neg_c,
                pos_r, neu_r, neg_r,
                pos_r - neg_r, avg_like,
            ])

    write_table_to_sheet(ws_asp_comments, asp_c_headers, asp_c_rows, percent_cols=[4, 8, 9, 10, 11])
    ws_asp_comments.freeze_panes = "A2"
    auto_fit_sheet_columns(ws_asp_comments)

    # Sheet 9: 高互动帖子Top30
    ws_top30 = wb.create_sheet("高互动帖子Top30")
    top30_headers = [
        "排名", "公园", "note_id", "title", "source_keyword", "publish_date",
        "liked_num", "collected_num", "comment_num", "share_num", "interaction_total",
        "sentiment", "aspects", "nickname", "note_url",
    ]
    uniq_notes_map: Dict[str, Dict[str, Any]] = {}
    for n in enriched_notes:
        nid = n["note_id"]
        if nid not in uniq_notes_map or n["interaction_total"] > uniq_notes_map[nid]["interaction_total"]:
            uniq_notes_map[nid] = n

    top30_sorted = sorted(uniq_notes_map.values(), key=lambda x: x["interaction_total"], reverse=True)[:30]
    top30_rows = []
    for idx, n in enumerate(top30_sorted, start=1):
        top30_rows.append([
            idx, n["park"], n["note_id"], n["title"], n["source_keyword"], n["publish_date"],
            n["liked_num"], n["collected_num"], n["comment_num"], n["share_num"], n["interaction_total"],
            n["sentiment"], n["aspects"], n["nickname"], n["note_url"],
        ])

    write_table_to_sheet(ws_top30, top30_headers, top30_rows)
    ws_top30.freeze_panes = "A2"
    auto_fit_sheet_columns(ws_top30)

    wb.save(main_path)
    return main_path, backup_path, len(normalized_notes), len(uniq_notes_map), len(normalized_comments)


def main():
    base_dir = Path(__file__).resolve().parent
    raw_notes, raw_comments = load_raw_data(base_dir)
    if not raw_notes:
        print(
            "[提示] 未在 data/xhs/ 下检测到已爬取的帖子数据。\n"
            "请先运行爬虫命令：uv run main.py 或 python main.py\n"
            "待扫码抓取完成后，再运行：uv run python build_universal_dashboard_data.py"
        )
        return

    output_dir = base_dir / "data" / "xhs" / "dashboard_output"
    main_xlsx, backup_xlsx, kw_note_cnt, uniq_note_cnt, uniq_comm_cnt = build_workbooks(raw_notes, raw_comments, output_dir)
    print("=" * 70)
    print(f"[成功合并] 原始帖子行: {len(raw_notes)} 条 -> 关键词去重记录: {kw_note_cnt} 条 (全局唯一帖子: {uniq_note_cnt} 篇)")
    print(f"[成功合并] 原始评论行: {len(raw_comments)} 条 -> 全局唯一去重评论: {uniq_comm_cnt} 条")
    print(f"[唯一备份表 (2 Sheets)]: {backup_xlsx}")
    print(f"[唯一合并总表 (9 Sheets)]: {main_xlsx}")
    print("=" * 70)


if __name__ == "__main__":
    main()
