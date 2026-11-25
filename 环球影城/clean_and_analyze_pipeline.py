#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
小红书主题乐园数据清洗与四模块可视化分析标准 Pipeline (v3.0)
适用场景：环球影城（北京 USB & 大阪 USJ）竞品对标 & 香港海洋公园（Ocean Park）Proposal 方向二
四模块最终规范：
  1. 客群画像（正交双轴 MECE：4大互斥主客群 + 泛大众兜底=100% × 跨城/跨境旅居交叉属性 × 三段式100%星期分布）
  2. 游前决策动因与转化（1.入园拉力 1.1~1.4 / 2.劝退阻滞 2.1~2.3 / 3.消费升级 3.1 + 评论区行前咨询卡点）
  3. 园内体验与情绪落差（1.排队体验与预约效率 / 2.热门项目与演艺体验 / 3.餐饮/纪念品服务与定价 / 4.游园路线规划 / 5.天气与季节影响）
  4. 日期与天气（1.日历形式筛选：公共节假日/秋假10月下旬-11月/暑期/大陆调休补班日；2.融合香港天文台HKO仅显示未来一周7天天气）
"""

import os
import re
import csv
import json
import math
import zlib
import struct
import random
import calendar
import argparse
import datetime
import subprocess
import urllib.request
from collections import Counter, defaultdict
from xml.sax.saxutils import escape as xml_escape

# ==============================================================================
# 1. 全局配置与路径
# ==============================================================================

BASE_DIR = "/Users/ethan/Desktop/HKUST/Fall term/2nd half/Project/海洋公园/爬虫"
RAW_CSV_DIR = os.path.join(BASE_DIR, "MediaCrawler-main/data/xhs/csv")
OUTPUT_DIR = os.path.join(BASE_DIR, "output")

INPUT_POST_FILES = [
    os.path.join(RAW_CSV_DIR, "search_contents_2026-11-17.csv"),
    os.path.join(RAW_CSV_DIR, "search_contents_2026-11-18.csv"),
]
INPUT_COMMENT_FILES = [
    os.path.join(RAW_CSV_DIR, "search_comments_2026-11-17.csv"),
    os.path.join(RAW_CSV_DIR, "search_comments_2026-11-18.csv"),
]

CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
HKO_FND_API = "https://data.weather.gov.hk/weatherAPI/opendata/weather.php?dataType=fnd&lang=sc"
RANDOM_SEED = 42

# ==============================================================================
# 2. 四模块领域词典与 2026 日历假期配置
# ==============================================================================

# 2.1 模块一：正交双轴客群画像词典 (MECE 互斥主客群 + 跨城旅居属性)
FAMILY_WEIGHTS = {
    "一家三口": 4, "一家四口": 4, "带娃": 3, "小朋友": 3, "推车": 3, "婴儿车": 3,
    "亲子": 3, "幼儿园": 3, "母婴": 3, "小孩": 2, "孩子": 2, "儿童": 2,
    "身高": 2, "小学生": 2, "女儿": 2, "儿子": 2, "娃": 2,
}
ELDER_WEIGHTS = {
    "父母": 3, "爸妈": 3, "老人": 3, "长辈": 3, "爷爷": 3, "奶奶": 3,
    "轮椅": 3, "老人票": 3, "不刺激": 2, "温和": 1,
}
TROOPER_WEIGHTS = {
    "特种兵": 3, "邪修": 3, "穷游": 3, "刷满": 3, "冲顶门": 3, "独行": 3, "大学生": 3,
    "学生票": 2, "高中生": 2, "搭子": 2, "室友": 2, "同学": 2, "极限": 2, "顶门": 2,
    "早八": 2, "一个人": 2, "自己去": 2, "独自": 2, "单人通道": 2, "single": 2,
    "年卡": 2, "季卡": 2, "二刷": 2, "三刷": 2, "老粉": 2, "哈迷": 2,
    "刷了": 2, "刷完": 2, "动线": 2, "逆时针": 2, "顺时针": 2,
    "魔杖": 1, "能量手环": 1, "马里奥手环": 1,
}
SOCIAL_WEIGHTS = {
    "男朋友": 3, "女朋友": 3, "男友": 3, "女友": 3, "老公": 3, "老婆": 3,
    "情侣": 3, "约会": 3, "闺蜜": 3, "出片": 3, "机位": 3, "ootd": 3, "纪念日": 3,
    "对象": 2, "姐妹": 2, "拍照": 2, "魔法袍": 2, "穿搭": 2, "合影": 2,
    "绝美": 2, "氛围": 2, "三把扫帚": 1, "黄油啤酒": 1, "奇诺比奥": 1,
}

PERSONA_DESC_MAP = {
    "暴走式游玩": "效率刷园型：主导特征为顶门冲/单人通道/邪修动线/二刷/极限项目数，重度依赖周中错峰与攻略",
    "打卡出片": "氛围出片型：主导特征为情侣闺蜜/魔法袍穿搭/机位出片/主题餐饮打卡，情绪体验满意度高",
    "亲子家庭": "带娃同行型：聚焦儿童身高限制/童车/温和室内项目，跨城旅居比例高达40.5%，确定性需求强",
    "长辈同行": "孝亲休闲型：聚焦父母老人/轮椅无障碍/演艺巡游与休息区，样本稀缺",
    "泛大众类别": "未在文本中显式提及同行角色或社交/刷园倾向的通用问答、天气查询及短评样本",
}

CROSS_BORDER_KWS = [
    "自由行", "高铁", "飞机", "航班", "签证", "护照", "退税", "酒店", "住宿",
    "民宿", "行李", "寄存", "机场", "关西", "日本游", "来北京", "去大阪", "外地", "专程", "jr", "新干线"
]

# 2.2 模块二：游前决策动因与转化 (1.入园拉力 / 2.劝退阻滞 / 3.消费升级)
PREVISIT_PULL_DRIVERS = {
    "1.1 IP情怀与独家项目": [
        "哈利波特", "任天堂", "马里奥", "小黄人", "变形金刚", "禁忌之旅", "霸天虎",
        "飞天翼龙", "飞跃侏罗纪", "水世界", "威震天", "霍格沃茨", "好莱坞美梦", "海洋奇观", "大熊猫"
    ],
    "1.2 社交出片、主题美食与仪式感": [
        "拍照", "出片", "打卡", "魔法袍", "黄油啤酒", "三把扫帚", "奇诺比奥",
        "美食", "火鸡腿", "约会", "闺蜜", "带娃", "生日", "纪念日"
    ],
    "1.3 节庆限定活动与季节主题": [
        "万圣节", "圣诞", "新年", "春节", "暑期", "暑假", "国庆", "五一",
        "灯光秀", "巡游", "限定", "联名", "柯南", "鬼灭", "哈啰喂", "夏水礼"
    ],
    "1.4 错峰低排队与高性价比刷园": [
        "错峰", "人少", "工作日", "周一", "周二", "淡季", "不用排", "秒进",
        "丝滑", "邪修", "一天玩完", "刷满", "学生票"
    ],
}

PREVISIT_FRICTIONS = {
    "2.1 规则复杂、入园信息差(含单人/抢券/顶门)": [
        "整理券", "抽选", "绑票", "二维码", "app", "安检", "几点", "入园时间", "怎么买", "在哪买",
        "请问", "求问", "攻略", "单人通道", "single", "顶门", "冲顶门", "不买优速通", "免费预约", "抢券"
    ],
    "2.2 价格敏感与餐饮/设施“刺客”落差": [
        "贵", "太贵", "好贵", "刺客", "智商税", "冤种", "不值", "难吃", "不好吃",
        "避雷", "踩雷", "坑", "厕所", "破", "存包", "储物柜", "收费"
    ],
    "2.3 超长排队与体力透支": [
        "排太久", "排队久", "排吐", "罚站", "人山人海", "人太多", "人多",
        "拥挤", "插队", "太累", "累死", "腿断", "崩溃", "小时"
    ],
}

PREVISIT_UPGRADES = {
    "3.1 购买优速通/官方酒店/行李寄存/交通方案": [
        "优速通", "速通", "快通", "快速通行证", "快4", "快7", "早享", "早享卡",
        "提前入园", "管家", "vip", "氪金", "诺金", "大酒店", "酒店", "住宿", "行李", "寄存",
        "打车", "出租车", "网约车", "班车", "接驳", "自驾", "停车", "交通", "地铁", "jr", "电车", "高铁", "机场"
    ],
}

CONSULTATION_TOPICS = {
    "择期人流与开园时间确认": ["几点", "入园", "开园", "周几", "星期", "工作日", "周末", "人多", "排队", "几月"],
    "优速通/快通/早享卡购买决策": ["优速通", "速通", "快通", "快速通行", "早享", "快4", "快7", "管家", "vip"],
    "整理券抢票与App绑票规则": ["整理券", "抽选", "app", "绑票", "二维码", "预约", "手环"],
    "餐饮推荐、自带食品与存包安检": ["吃", "餐厅", "黄油啤酒", "三把扫帚", "煎饼", "水", "零食", "存包", "储物柜", "安检", "带"],
    "天气穿搭与降雨/大风开闭影响": ["天气", "下雨", "雨天", "冷", "热", "穿什么", "衣服", "羽绒服", "停运", "关闭", "风"],
    "门票渠道、学生/年卡折扣与退改": ["门票", "票价", "在哪买", "怎么买", "年卡", "学生票", "便宜", "退票", "改签", "多少钱"],
    "单人通道与刷园路线规划": ["单人通道", "路线", "攻略", "先玩", "顺序", "来得及", "几个项目", "刷"],
    "周边酒店与交通接驳方案": ["酒店", "住哪", "住宿", "民宿", "地铁", "班车", "打车", "停车", "交通", "jr", "机场"],
}

# 2.3 模块三：园内体验与情绪落差（5大维度）
INPARK_ASPECTS = {
    "1. 排队体验与预约效率": [
        "排队", "时长", "等待", "分钟", "小时", "罚站", "排吐", "拥挤", "人山人海",
        "人太多", "插队", "不用排", "秒进", "丝滑", "整理券", "抢不到", "核销", "预约", "优速通", "速通", "快通"
    ],
    "2. 热门项目与演艺体验": [
        "禁忌之旅", "霸天虎", "飞跃侏罗纪", "飞天翼龙", "火种源", "未来水世界", "水世界",
        "好莱坞美梦", "逆向过山车", "鹰马飞行", "马里奥赛车", "耀西", "小黄人", "功夫熊猫",
        "花车巡游", "灯光秀", "不可驯服", "威震天", "刺激", "失重感", "头晕", "眩晕", "二刷", "项目", "演出", "表演"
    ],
    "3. 餐饮/纪念品服务与定价": [
        "三把扫帚", "黄油啤酒", "煎饼", "金枪鱼", "火鸡腿", "排骨", "奇诺比奥咖啡厅", "蘑菇餐厅",
        "餐厅", "美食", "好吃", "难吃", "不好吃", "味道", "分量", "价格", "物价", "刺客",
        "太贵", "好贵", "贵死", "性价比", "智商税", "冤种", "魔杖", "能量手环", "马里奥手环",
        "魔法袍", "周边", "纪念品", "爆米花桶", "发箍", "退税", "工作人员", "staff", "服务",
        "态度", "敷衍", "热情", "厕所", "卫生间", "洗手间", "存包", "储物柜", "充电宝", "推车", "轮椅"
    ],
    "4. 游园路线规划": [
        "路线", "动线", "攻略", "先玩", "后玩", "顺序", "顺时针", "逆时针", "顶门", "冲顶门",
        "单人通道", "single", "邪修", "时间表", "时间安排", "来得及", "几个项目", "刷满", "逛完", "行程"
    ],
    "5. 天气与季节影响": [
        "天气", "下雨", "暴雨", "雨衣", "雨天", "刮风", "大风", "台风", "降温", "冷", "冻",
        "寒风", "暖宝宝", "羽绒服", "夏天", "高温", "暴晒", "中暑", "防晒", "太热", "太晒",
        "冬天", "秋天", "春天", "停运", "关闭", "关停", "取消", "晴天", "阴天", "穿什么", "穿搭"
    ],
}

ASPECT_VOICE_CANDIDATES = {
    "1. 排队体验与预约效率": {
        "pos": ["人少", "不用排", "很快", "免排队"],
        "neg": ["慢", "太久", "排队久", "抢不到", "限流", "插队"],
    },
    "2. 热门项目与演艺体验": {
        "pos": ["刺激", "好玩", "值得", "震撼"],
        "neg": ["晕", "无聊", "不值", "普通"],
    },
    "3. 餐饮/纪念品服务与定价": {
        "pos": ["好吃", "性价比", "好喝", "美味"],
        "neg": ["难吃", "不好吃", "离谱", "太贵", "好贵", "刺客"],
    },
    "4. 游园路线规划": {
        "pos": ["顺", "方便", "省时", "丝滑"],
        "neg": ["累", "回头路", "迷路"],
    },
    "5. 天气与季节影响": {
        "pos": ["晴天", "室内", "凉快", "暖和"],
        "neg": ["下雨", "冷", "台风", "取消", "停运"],
    },
}

# 2.4 模块四：2026 日历假期配置（公共节假日 / 秋假[10月下旬-11月] / 暑期 / 大陆调休补班日）
CN_HK_PUBLIC_HOLIDAYS_2026 = {
    # 元旦 / 春节 / 复活节(HK) / 清明 / 五一 / 佛诞(HK) / 端午 / 香港回归 / 中秋 / 国庆 / 重阳(HK) / 圣诞(HK)
    "2026-01-01", "2026-01-02", "2026-01-03",
    "2026-02-15", "2026-02-16", "2026-02-17", "2026-02-18", "2026-02-19", "2026-02-20", "2026-02-21", "2026-02-22", "2026-02-23",
    "2026-04-03", "2026-04-04", "2026-04-05", "2026-04-06", "2026-04-07",
    "2026-05-01", "2026-05-02", "2026-05-03", "2026-05-04", "2026-05-05", "2026-05-24", "2026-05-25",
    "2026-06-19", "2026-06-20", "2026-06-21", "2026-07-01",
    "2026-09-25", "2026-09-26", "2026-09-27",
    "2026-10-01", "2026-10-02", "2026-10-03", "2026-10-04", "2026-10-05", "2026-10-06", "2026-10-07",
    "2026-10-18", "2026-10-19", "2026-12-25", "2026-12-26",
}
CN_MAKEUP_WORKDAYS_2026 = {
    "2026-01-04", "2026-02-14", "2026-02-28", "2026-05-09", "2026-09-20", "2026-10-10"
}

DATED_INTENT_KEYWORDS = [
    "明天去", "后天去", "大后天去", "下周去", "周末去", "这周末", "下周末",
    "月底去", "下个月去", "准备去", "打算去", "已买票", "刚买票", "马上要", "订了票", "刚订"
]
ONSITE_REALTIME_KEYWORDS = [
    "今天在", "刚出来", "刚回来", "正在排", "今天人", "昨天去", "今天去", "刚刷完", "实况", "刚刚"
]
OUTDOOR_VULNERABLE_ENTITIES = [
    "霸天虎", "飞跃侏罗纪", "飞越侏罗纪", "飞天翼龙", "鹰马飞行", "好莱坞美梦",
    "逆向过山车", "未来水世界", "水世界", "花车巡游", "室外", "缆车", "动感快车"
]
INDOOR_BUFFER_ENTITIES = [
    "禁忌之旅", "火种源", "功夫熊猫", "神龙大侠", "灯影传奇", "小黄人", "马里奥赛车",
    "奇诺比奥", "三把扫帚", "不可驯服", "室内", "水族馆", "海洋奇观", "熊猫馆", "极地馆"
]

ATTRACTION_ENTITIES = {
    "超级任天堂世界/马里奥(USJ)": ["任天堂", "马里奥", "耀西", "奇诺比奥"],
    "哈利波特与禁忌之旅(北环/USJ)": ["禁忌之旅", "哈利波特禁忌", "城堡项目", "霍格沃茨"],
    "小黄人乐园/闹翻天": ["小黄人", "神偷奶爸", "萌转过山车"],
    "飞跃侏罗纪/飞天翼龙(侏罗纪IP)": ["飞跃侏罗纪", "飞越侏罗纪", "翼龙过山车", "飞天翼龙"],
    "霸天虎过山车(北环)": ["霸天虎", "霸天虎过山车"],
    "变形金刚火种源争夺战/威震天": ["火种源", "火种源争夺战", "威震天", "变形金刚"],
    "三把扫帚/黄油啤酒/主题餐饮": ["三把扫帚", "黄油啤酒", "金枪鱼煎饼", "火鸡腿", "奇诺比奥咖啡厅"],
    "功夫熊猫/神龙大侠(北环)": ["功夫熊猫", "神龙大侠", "灯影传奇"],
    "未来水世界特技演出": ["未来水世界", "水世界"],
    "好莱坞美梦过山车/逆向(USJ)": ["好莱坞美梦", "逆向过山车", "美梦过山车"],
}

DOMAIN_WORDS = set(FAMILY_WEIGHTS) | set(ELDER_WEIGHTS) | set(TROOPER_WEIGHTS) | set(SOCIAL_WEIGHTS) | set(CROSS_BORDER_KWS)
for kws in PREVISIT_PULL_DRIVERS.values():
    DOMAIN_WORDS.update(kws)
for kws in PREVISIT_FRICTIONS.values():
    DOMAIN_WORDS.update(kws)
for kws in PREVISIT_UPGRADES.values():
    DOMAIN_WORDS.update(kws)
for kws in INPARK_ASPECTS.values():
    DOMAIN_WORDS.update(kws)
for kws in ATTRACTION_ENTITIES.values():
    DOMAIN_WORDS.update(kws)
DOMAIN_WORDS.update([
    "环球影城", "北京环球影城", "日本环球影城", "大阪环球影城", "北环", "阪环",
    "哈利波特园区", "变形金刚园区", "侏罗纪世界", "城市大道", "超级任天堂", "任天堂世界",
    "单人通道", "优速通", "快速通行证", "整理券", "抽选券", "早享卡", "黄油啤酒",
    "三把扫帚", "金枪鱼煎饼", "火鸡腿", "霸天虎", "禁忌之旅", "未来水世界", "飞跃侏罗纪",
    "飞天翼龙", "好莱坞美梦", "鹰马飞行", "火种源", "威震天", "小黄人", "功夫熊猫",
    "不可驯服", "花车巡游", "灯光秀", "霍格沃茨", "奥利凡德", "工作人员", "演职人员",
    "卫生间", "储物柜", "充电宝", "性价比", "工作日", "节假日", "万圣节", "大学生",
    "海洋公园", "人山人海", "不虚此行", "非常值得", "强烈推荐", "避雷", "踩雷", "智商税"
])

POSITIVE_WORDS = {
    "强烈推荐": 2.0, "超值": 2.0, "不虚此行": 2.0, "天花板": 2.0, "太爽了": 2.0, "巨好玩": 2.0,
    "超好玩": 2.0, "巨好吃": 2.0, "太赞了": 2.0, "满分": 2.0, "封神": 2.0, "神仙": 1.8,
    "最爱": 1.8, "必冲": 1.8, "必玩": 1.8, "必吃": 1.8, "超预期": 1.8, "绝美": 1.8,
    "超丝滑": 2.0, "丝滑": 1.6, "物超所值": 1.8, "良心": 1.6, "太快乐": 1.8, "幸福感": 1.8,
    "好玩": 1.4, "好吃": 1.4, "推荐": 1.2, "值得": 1.3, "划算": 1.4, "便宜": 1.2,
    "性价比高": 1.6, "性价比": 1.0, "开心": 1.3, "快乐": 1.3, "喜欢": 1.2, "满意": 1.3,
    "舒服": 1.2, "热情": 1.4, "贴心": 1.4, "友好": 1.2, "干净": 1.3, "方便": 1.2,
    "出片": 1.3, "震撼": 1.5, "精彩": 1.4, "刺激": 1.2, "过瘾": 1.5, "惊艳": 1.5,
    "人少": 1.4, "不用排": 1.6, "秒进": 1.6, "畅通": 1.3, "省心": 1.3, "省时": 1.3,
    "量大": 1.3, "实在": 1.2, "很饱": 1.2, "棒": 1.2, "赞": 1.2, "不错": 1.1,
    "给力": 1.3, "加分": 1.2, "好评": 1.4, "干货": 1.1, "实用": 1.2, "顺利": 1.2,
}

NEGATIVE_WORDS = {
    "避雷": -2.0, "踩雷": -2.0, "智商税": -2.0, "大冤种": -2.0, "冤种": -1.8, "坑人": -2.0,
    "太坑": -2.0, "巨坑": -2.0, "垃圾": -2.0, "差评": -2.0, "恶心": -2.0, "灾难": -2.0,
    "崩溃": -1.8, "绝望": -1.8, "气死": -1.8, "受罪": -1.8, "活受罪": -2.0, "再也不来": -2.0,
    "千万别": -1.8, "别买": -1.6, "别去": -1.6, "退钱": -2.0, "刺客": -1.6, "网暴": -1.3,
    "难吃": -1.6, "不好吃": -1.5, "不好玩": -1.5, "不值得": -1.6, "不值": -1.5, "太贵": -1.4,
    "好贵": -1.3, "贵死": -1.6, "巨贵": -1.6, "罚站": -1.6, "排吐了": -1.8, "腿断": -1.4,
    "累死": -1.4, "太累": -1.2, "拥挤": -1.3, "人挤人": -1.5, "插队": -1.6, "素质差": -1.6,
    "态度差": -1.8, "冷漠": -1.5, "敷衍": -1.5, "凶": -1.3, "破": -1.3, "好破": -1.5,
    "漏水": -1.4, "脏": -1.5, "臭": -1.6, "异味": -1.5, "排队久": -1.4, "等太久": -1.4,
    "停运": -1.4, "故障": -1.5, "取消": -1.2, "失望": -1.5, "后悔": -1.5, "无聊": -1.4,
    "鸡肋": -1.5, "一般般": -1.0, "头晕": -1.2, "想吐": -1.3, "晕": -1.0, "太冷": -1.2,
    "冻死": -1.4, "暴晒": -1.2, "中暑": -1.5, "离谱": -1.3, "无语": -1.3, "槽点": -1.4,
    "吐槽": -1.3, "坑": -1.3, "骗": -1.5, "敷衍了事": -1.6, "乱": -1.1, "慢": -1.0
}

EMOJI_SENTIMENT = {
    "赞R": 1.2, "派对R": 1.2, "哇R": 1.2, "飞吻R": 1.2, "色色R": 1.2, "笑哭R": 0.5,
    "偷笑R": 0.6, "大笑R": 1.0, "害羞R": 0.8, "萌萌哒R": 1.0, "拍手R": 1.0, "比心R": 1.2,
    "哭惹R": -1.2, "大哭R": -1.2, "生气R": -1.5, "鄙视R": -1.4, "抓狂R": -1.4, "石化R": -1.0,
    "叹气R": -1.0, "失望R": -1.3, "裂开R": -1.3, "吐R": -1.6, "翻白眼R": -1.3, "微笑R": -0.6,
    "汗颜R": -0.6, "扶额R": -0.8, "惊讶R": 0.0, "思考R": 0.0, "暗中观察R": 0.0
}

NEGATION_WORDS = {"不", "没", "没有", "别", "莫", "勿", "未", "非", "毫不", "不算", "并非", "不太", "不怎么"}
DEGREE_WORDS = {
    "太": 1.4, "超": 1.5, "超级": 1.6, "巨": 1.6, "非常": 1.5, "特别": 1.4, "极其": 1.6,
    "十分": 1.4, "贼": 1.5, "好": 1.2, "真": 1.2, "真的": 1.3, "实在": 1.3, "相当": 1.3,
    "稍微": 0.6, "有点": 0.7, "略微": 0.6, "还算": 0.8
}

STOPWORDS = {
    "的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都", "一", "一个", "上", "也",
    "很", "到", "说", "要", "去", "你", "会", "着", "没有", "看", "好", "自己", "这", "那",
    "他", "她", "它", "们", "这个", "那个", "什么", "怎么", "可以", "就是", "还是", "因为",
    "所以", "如果", "但是", "不过", "而且", "或者", "以及", "虽然", "然后", "之后", "时候",
    "觉得", "感觉", "知道", "出来", "进去", "真的", "其实", "已经", "可能", "应该", "需要",
    "一点", "一些", "一下", "一样", "一直", "一定", "一般", "大家", "我们", "你们", "他们",
    "这里", "那里", "哪里", "这样", "那样", "的话", "起来", "下来", "过来", "过去",
    "今天", "明天", "昨天", "现在", "当时", "最后", "第一", "第二", "第三", "话题", "小红书",
    "笔记", "回复", "作者", "置顶", "哈哈", "哈哈哈", "哈哈哈哈", "啊啊", "啊啊啊", "喔", "哦",
    "呢", "吧", "吗", "呀", "啦", "哇", "噢", "嗯", "哼", "哈", "个", "只", "条", "次", "天",
    "年", "月", "日", "号", "点", "分", "秒", "元", "块", "块钱", "左右", "差不多", "非常",
    "特别", "比较", "不是", "不能", "不要", "不会", "不用", "没", "里", "外", "前",
    "后", "中", "下", "来", "得", "地", "过", "被", "把", "给", "让", "从", "向", "往",
    "对", "于", "与", "及", "等", "跟", "比", "按", "拿", "用", "但", "却", "又", "再", "还",
    "才", "光", "单", "挺", "太", "更", "最", "越", "真", "多", "少", "大", "小"
}


# ==============================================================================
# 3. 工具函数：日历假期标注、香港天文台 7 日天气接口、文本清洗与情感分析
# ==============================================================================

def classify_calendar_day(dt_obj):
    """按 2026 日历形式标注：公共节假日 / 特殊假期(秋假10月下旬-11月/暑期) / 大陆调休补班日 / 常规周末 / 常规工作日"""
    date_str = dt_obj.strftime("%Y-%m-%d")
    mmdd = dt_obj.strftime("%m-%d")
    wd = dt_obj.weekday()

    if date_str in CN_HK_PUBLIC_HOLIDAYS_2026 or mmdd in ("01-01", "05-01", "10-01", "10-02", "10-03", "12-25"):
        return "公共节假日"
    if date_str in CN_MAKEUP_WORKDAYS_2026:
        return "大陆调休补班日"
    if "10-20" <= mmdd <= "11-18":
        return "秋假窗口(10月下旬-11月)"
    if "07-01" <= mmdd <= "08-31":
        return "暑期假期(7-8月)"
    if wd >= 5:
        return "常规周末"
    return "常规工作日"


def fetch_hko_7day_forecast(ref_date=None):
    """
    对接香港天文台 (HKO) 开放数据 API，仅提取未来一周（7天）天气预报。
    若在离线/沙箱环境中无法访问外网，诚实返回 offline 状态及未来 7 日日期槽位，不编造气象数据。
    """
    if ref_date is None:
        ref_date = datetime.date(2026, 11, 19)

    weekday_cn = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
    try:
        req = urllib.request.Request(HKO_FND_API, headers={"User-Agent": "OceanParkAnalytics/3.0"})
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        fc_list = data.get("weatherForecast", [])[:7]
        days = []
        for item in fc_list:
            fdate = item.get("forecastDate", "")
            dt = datetime.datetime.strptime(fdate, "%Y%m%d").date() if len(fdate) == 8 else ref_date
            tmin = item.get("forecastMintemp", {}).get("value", "")
            tmax = item.get("forecastMaxtemp", {}).get("value", "")
            psr = item.get("PSR", "")
            wx = item.get("forecastWeather", "")
            is_risk = psr in ("中", "中高", "高") or any(k in wx for k in ("雨", "雷", "风", "台风"))
            days.append({
                "date": dt.strftime("%m/%d"),
                "weekday": weekday_cn[dt.weekday()],
                "temp_range": f"{tmin}~{tmax}°C",
                "psr": f"降水:{psr}",
                "weather": wx[:12],
                "risk": "高风险·建议室内导流" if is_risk else "适宜室外",
                "is_live": True,
            })
        if days:
            return {"status": "live", "source": "香港天文台 HKO OpenData (fnd)", "days": days}
    except Exception:
        pass

    # 离线状态：仅返回未来 7 天真实日历槽位（不伪造气温与降水数值）
    days = []
    for offset in range(1, 8):
        d = ref_date + datetime.timedelta(days=offset)
        days.append({
            "date": d.strftime("%m/%d"),
            "weekday": weekday_cn[d.weekday()],
            "temp_range": "待联网拉取",
            "psr": "HKO fnd API",
            "weather": "联网实时获取",
            "risk": "室内/室外自动联动",
            "is_live": False,
        })
    return {"status": "offline", "source": "香港天文台 HKO fnd 接口 (当前环境离线)", "days": days}


def classify_park(source_keywords_str, text=""):
    s = f"{source_keywords_str} {text}".upper()
    if any(k in source_keywords_str.upper() for k in ("USJ", "日本", "大阪", "阪环", "任天堂")):
        return "日本大阪环球影城(USJ)"
    if any(k in source_keywords_str for k in ("北京", "北环")):
        return "北京环球影城(USB)"
    if any(k in s for k in ("USJ", "大阪", "阪环", "任天堂", "马里奥", "整理券", "飞天翼龙")):
        return "日本大阪环球影城(USJ)"
    return "北京环球影城(USB)"


def parse_xhs_count(val):
    if val is None:
        return 0
    s = str(val).strip().replace(",", "").replace(" ", "")
    if not s or s in ("-", "nan", "None", "赞", "收藏", "评论", "分享"):
        return 0
    multiplier = 1.0
    if s.endswith("万") or s.lower().endswith("w"):
        multiplier = 10000.0
        s = s[:-1]
    elif s.endswith("千") or s.lower().endswith("k"):
        multiplier = 1000.0
        s = s[:-1]
    elif s.endswith("亿"):
        multiplier = 100000000.0
        s = s[:-1]
    s = s.replace("+", "")
    try:
        return max(0, int(round(float(s) * multiplier)))
    except ValueError:
        return 0


def parse_timestamp(ts_val):
    if ts_val is None:
        return None
    s = str(ts_val).strip()
    if not s:
        return None
    try:
        val = float(s)
        if val <= 0:
            return None
        if val > 1e11:
            val = val / 1000.0
        if val < 1420041600 or val > 1830297600:
            return None
        return datetime.datetime.fromtimestamp(val)
    except (ValueError, OSError, OverflowError):
        return None


def clean_xhs_text(raw_text):
    if not raw_text:
        return "", [], []
    text = str(raw_text)
    emojis = re.findall(r"\[([^\[\]{}]{1,10}R)\]", text)
    hashtags = re.findall(r"#([^#\n\[\]]+?)(?:\[话题\])?#", text)
    text = re.sub(r"\[[一二三四五六七八九十0-9]+R\]", " ", text)
    text = re.sub(r"\[[^\[\]{}]{1,12}R\]", " ", text)
    text = re.sub(r"#([^#\n\[\]]+?)\[话题\]#", r" \1 ", text)
    text = re.sub(r"\[话题\]#", " ", text)
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"@[\w\-\u4e00-\u9fff]+", " ", text)
    text = re.sub(r"[\u200b-\u200f\u202a-\u202e\ufeff\ue000-\uf8ff\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    text = re.sub(r"[\U00010000-\U0010ffff]", " ", text)
    text = re.sub(r"([!！?？~～。，,、；;：:\.…\-—_])\1{2,}", r"\1", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text, emojis, hashtags


ALL_DICT_WORDS = set(DOMAIN_WORDS) | set(POSITIVE_WORDS.keys()) | set(NEGATIVE_WORDS.keys())
MAX_WORD_LEN = max((len(w) for w in ALL_DICT_WORDS), default=6)


def tokenize_chinese(text):
    if not text:
        return []
    tokens = []
    segments = re.findall(r"[\u4e00-\u9fff]+|[a-zA-Z0-9]+", text)
    for seg in segments:
        if re.match(r"^[a-zA-Z0-9]+$", seg):
            w_lower = seg.lower()
            if len(w_lower) >= 2 and not w_lower.isdigit() and w_lower not in STOPWORDS:
                tokens.append(w_lower)
            continue
        n = len(seg)
        i = 0
        while i < n:
            matched = False
            for l in range(min(MAX_WORD_LEN, n - i), 1, -1):
                cand = seg[i : i + l]
                if cand in ALL_DICT_WORDS:
                    if cand not in STOPWORDS:
                        tokens.append(cand)
                    i += l
                    matched = True
                    break
            if not matched:
                if i + 2 <= n:
                    bi = seg[i : i + 2]
                    if bi not in STOPWORDS and not any(c in STOPWORDS for c in bi):
                        tokens.append(bi)
                i += 1
    return tokens


def analyze_sentiment(clean_text, emojis=None, is_post=False):
    if not clean_text and not emojis:
        return "中性", 0.0, [], []
    score = 0.0
    pos_hits = []
    neg_hits = []

    if emojis:
        for em in emojis:
            if em in EMOJI_SENTIMENT:
                em_s = EMOJI_SENTIMENT[em]
                score += em_s
                if em_s > 0:
                    pos_hits.append(f"[{em}]")
                elif em_s < 0:
                    neg_hits.append(f"[{em}]")

    clauses = re.split(r"[，,。！!？?；;\n…~]+", clean_text)
    contrast_boost = 1.0
    all_sent_terms = sorted(
        list(POSITIVE_WORDS.items()) + list(NEGATIVE_WORDS.items()),
        key=lambda x: len(x[0]),
        reverse=True,
    )

    for clause in clauses:
        clause = clause.strip()
        if not clause:
            continue
        if any(clause.startswith(conj) for conj in ("但是", "不过", "然而", "就是", "可惜", "唯一缺点")):
            contrast_boost = 1.35

        c_len = len(clause)
        used = [False] * c_len
        for term, base_weight in all_sent_terms:
            t_len = len(term)
            start = 0
            while True:
                idx = clause.find(term, start)
                if idx == -1:
                    break
                if any(used[idx : idx + t_len]):
                    start = idx + 1
                    continue
                for k in range(idx, idx + t_len):
                    used[k] = True
                prefix = clause[max(0, idx - 4) : idx]
                w = base_weight * contrast_boost
                for deg_w, deg_mult in DEGREE_WORDS.items():
                    if deg_w in prefix:
                        w *= deg_mult
                        break
                if not any(neg_char in term for neg_char in ("不", "没", "别", "无")):
                    neg_count = sum(1 for neg_w in NEGATION_WORDS if prefix.endswith(neg_w) or neg_w in prefix[-2:])
                    if neg_count % 2 == 1:
                        w = -w * 0.85
                score += w
                if w > 0:
                    pos_hits.append(term if w == base_weight else f"{prefix[-2:]}{term}".strip())
                elif w < 0:
                    neg_hits.append(term if w == base_weight else f"{prefix[-2:]}{term}".strip())
                start = idx + t_len

        if re.search(r"怎么这么(破|贵|慢|乱|差|难吃|多人)", clause):
            score -= 1.6
            neg_hits.append("怎么这么[负面]")
        if re.search(r"排了?\s*[1-9]\d{2,}\s*分钟", clause) or re.search(r"排了?\s*[2-9]\s*个?小时", clause):
            score -= 1.2
            neg_hits.append("超长排队")
        if re.search(r"排了?\s*([5-9]|[12]\d)\s*分钟", clause) or "不用排队" in clause:
            score += 1.0
            pos_hits.append("短排队/免排队")

    norm_score = math.tanh(score / 3.0)
    pos_thresh = 0.22 if is_post else 0.15
    neg_thresh = -0.15 if is_post else -0.12

    if norm_score >= pos_thresh:
        label = "正面"
    elif norm_score <= neg_thresh:
        label = "负面"
    else:
        label = "中性"

    return label, round(norm_score, 4), pos_hits[:5], neg_hits[:5]


def classify_mece_persona(combined_text):
    f_score = sum(w for k, w in FAMILY_WEIGHTS.items() if k in combined_text)
    e_score = sum(w for k, w in ELDER_WEIGHTS.items() if k in combined_text)
    t_score = sum(w for k, w in TROOPER_WEIGHTS.items() if k in combined_text)
    s_score = sum(w for k, w in SOCIAL_WEIGHTS.items() if k in combined_text)

    if f_score >= 2 or e_score >= 2:
        primary = "长辈同行" if e_score > f_score else "亲子家庭"
    elif t_score > 0 or s_score > 0:
        primary = "暴走式游玩" if t_score >= s_score else "打卡出片"
    else:
        primary = "泛大众类别"

    is_cross_border = 1 if any(k in combined_text for k in CROSS_BORDER_KWS) else 0
    return primary, is_cross_border, f_score, e_score, t_score, s_score


def identify_all_v3_dimensions(text, tags=""):
    combined = f"{text} {tags}".lower()
    primary_persona, is_cross_border, f_s, e_s, t_s, s_s = classify_mece_persona(combined)

    matched_pulls = [d for d, kws in PREVISIT_PULL_DRIVERS.items() if any(k.lower() in combined for k in kws)]
    matched_frictions = [f for f, kws in PREVISIT_FRICTIONS.items() if any(k.lower() in combined for k in kws)]
    matched_upgrades = [u for u, kws in PREVISIT_UPGRADES.items() if any(k.lower() in combined for k in kws)]
    matched_inpark = [a for a, kws in INPARK_ASPECTS.items() if any(k.lower() in combined for k in kws)]
    matched_entities = [e for e, kws in ATTRACTION_ENTITIES.items() if any(k.lower() in combined for k in kws)]

    is_question = any(q in combined for q in ("?", "？", "请问", "求问", "想问", "怎么", "要不要", "需要", "几点", "哪", "吗"))
    matched_consultations = [
        c for c, kws in CONSULTATION_TOPICS.items() if is_question and any(k.lower() in combined for k in kws)
    ]

    has_dated = any(kw in combined for kw in DATED_INTENT_KEYWORDS)
    has_onsite = any(kw in combined for kw in ONSITE_REALTIME_KEYWORDS)
    if has_dated:
        dated_intent = "近期确定出行"
    elif has_onsite:
        dated_intent = "实时在园/刚离园"
    elif is_question:
        dated_intent = "模糊观望咨询"
    else:
        dated_intent = "常规经验分享"

    has_outdoor = any(kw in combined for kw in OUTDOOR_VULNERABLE_ENTITIES)
    has_indoor = any(kw in combined for kw in INDOOR_BUFFER_ENTITIES)
    if has_outdoor and has_indoor:
        weather_exposure = "室外交替室内(混合)"
    elif has_outdoor:
        weather_exposure = "室外脆弱型项目"
    elif has_indoor:
        weather_exposure = "全天候室内缓冲型"
    else:
        weather_exposure = "未指明具体场馆"

    return {
        "primary_persona": primary_persona,
        "is_cross_border": is_cross_border,
        "persona_scores": f"F:{f_s}/E:{e_s}/T:{t_s}/S:{s_s}",
        "pulls": matched_pulls,
        "frictions": matched_frictions,
        "upgrades": matched_upgrades,
        "inpark_aspects": matched_inpark,
        "entities": matched_entities,
        "is_question": is_question,
        "consultations": matched_consultations,
        "dated_intent": dated_intent,
        "weather_exposure": weather_exposure,
    }


# ==============================================================================
# 4. 四模块升级版 Sample 可视化预览图生成引擎
# ==============================================================================

def _trim_chrome_bottom_wrap(png_path, pad_px=24):
    """Trim Chrome headless bottom compositor artifact to leave symmetric #f1f5f9 bottom margin."""
    data = open(png_path, "rb").read()
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return
    pos, idat, w, h, bdepth, ctype = 8, bytearray(), 0, 0, 8, 2
    while pos < len(data):
        ln, ctag = struct.unpack(">I4s", data[pos:pos + 8])
        chunk = data[pos + 8:pos + 8 + ln]
        if ctag == b"IHDR":
            w, h, bdepth, ctype = struct.unpack(">IIBB", chunk[:10])
        elif ctag == b"IDAT":
            idat.extend(chunk)
        elif ctag == b"IEND":
            break
        pos += 12 + ln
    bpp = 3 if ctype == 2 else (4 if ctype == 6 else 0)
    if bdepth != 8 or bpp == 0 or h < 200:
        return
    raw = zlib.decompress(bytes(idat))
    stride = 1 + w * bpp
    prev = bytearray(w * bpp)
    rows = []
    for y in range(h):
        ft = raw[y * stride]
        cur = bytearray(raw[y * stride + 1:(y + 1) * stride])
        if ft == 1:
            for i in range(bpp, len(cur)):
                cur[i] = (cur[i] + cur[i - bpp]) & 255
        elif ft == 2:
            for i in range(len(cur)):
                cur[i] = (cur[i] + prev[i]) & 255
        elif ft == 3:
            for i in range(len(cur)):
                a = cur[i - bpp] if i >= bpp else 0
                cur[i] = (cur[i] + ((a + prev[i]) >> 1)) & 255
        elif ft == 4:
            for i in range(len(cur)):
                a = cur[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                cur[i] = (cur[i] + (a if (pa <= pb and pa <= pc) else (b if pb <= pc else c))) & 255
        prev = cur
        rows.append(bytes(cur))

    gap_run, cut_h = 0, h
    x_start, x_end = 80 * bpp, (w - 80) * bpp
    for y in range(int(h * 0.85), h):
        r = rows[y]
        is_bg = True
        for x in range(x_start, x_end, bpp * 8):
            if abs(r[x] - 241) > 3 or abs(r[x + 1] - 245) > 3 or abs(r[x + 2] - 249) > 3:
                is_bg = False
                break
        if is_bg:
            gap_run += 1
            if gap_run >= 18:
                cut_h = min(h, y - gap_run + 1 + pad_px)
                break
        else:
            gap_run = 0

    if cut_h >= h:
        return

    def mk_chunk(ctag, payload):
        return struct.pack(">I", len(payload)) + ctag + payload + struct.pack(">I", zlib.crc32(ctag + payload) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, cut_h, 8, ctype, 0, 0, 0)
    out_raw = b"".join(b"\x00" + rows[y] for y in range(cut_h))
    out_png = b"\x89PNG\r\n\x1a\n" + mk_chunk(b"IHDR", ihdr) + mk_chunk(b"IDAT", zlib.compress(out_raw, 6)) + mk_chunk(b"IEND", b"")
    with open(png_path, "wb") as fp:
        fp.write(out_png)


def generate_scheme_a_sample_visual(
    html_path,
    png_path,
    summary_kpis,
    persona_rows,
    funnel_pull_rows,
    funnel_friction_rows,
    funnel_upgrade_rows,
    consult_rows,
    inpark_rows,
    calendar_rows,
    nov_day_counts,
    hko_7day,
    lang="zh-CN",
):
    def esc(s):
        return xml_escape(str(s))

    is_yue = lang == "yue-HK"

    def fmt_cnt(n):
        wan = "萬" if is_yue else "万"
        return f"{n/10000:.1f}{wan}" if n >= 10000 else f"{n:,}"

    def tr_voice_list(kws):
        vm = t["voice_map"]
        return "/".join(vm.get(k, k) for k in kws[:2]) if kws else "-"
    if is_yue:
        t = {
            "html_lang": "zh-HK",
            "font_family": '"PingFang HK", "PingFang SC", "Helvetica Neue", Arial, sans-serif',
            "banner_h1": "環球影城小紅書輿情分析看板（四模組架構 粵語版 Sample v3.0）",
            "banner_p": "1.MECE客群畫像 × 2.遊前決策動因與轉化 × 3.園內體驗好中差與體驗得分 × 4.日曆假期篩選及香港天文台7日天氣",
            "badge": f"樣本規模: {summary_kpis['n_posts']} 帖 / {summary_kpis['n_comments']:,} 留言 | 粵語版 Sample",
            "kpi1_title": "第一主客群: 暴走式遊玩(互斥)",
            "kpi1_sub": f"佔全量 {summary_kpis['sp_cov']*100:.1f}% (已識別客群39.8%)",
            "kpi2_title": "跨城/跨境旅客(軸2)",
            "kpi2_sub": f"佔全量 {summary_kpis['cross_cov']*100:.1f}% | 親子跨城率 {summary_kpis['family_cross_pct']:.1f}%",
            "kpi3_title": "秋假檔期(10下-11月)",
            "kpi3_sub": f"佔全量 {summary_kpis['autumn_cov']*100:.1f}% | 留言 {summary_kpis['autumn_comms']:,}條",
            "kpi4_title": "遊前問嘢查詢佔比",
            "kpi4_sub": f"共 {summary_kpis['total_questions']:,} 條發問 | 落實出行 {summary_kpis['dated_intent_total']}條",
            "kpi5_title": "實測得分最低維度",
            "kpi5_unit": "分",
            "kpi5_drop_fmt": "降{drop:.1f}分",
            "kpi6_title": "差評數量最多維度",
            "kpi6_unit": "條",
            "kpi6_like_sfx": "讚共鳴",
            "p1_title": "1. 客群畫像：四大互斥主客群(100%) × 跨城滲透 × 三段星期",
            "p1_tag": "MECE雙軸",
            "p2_title": "2. 遊前決策動因與轉化（吸客拉力 / 勸退阻滯 / 消費升級 / 問嘢卡點）",
            "p2_tag": "Pre-Visit 漏斗",
            "p3_title": "3. 園內體驗與情緒落差（好中差對比 × 體驗得分 × 原聲痛點）",
            "p3_tag": "In-Park 5維",
            "p4_title": "4. 日期與天氣（日曆假期篩選 × HKO 未來7日天氣融合）",
            "p4_tag": "日曆 + 天文台",
            "leg_midweek": "週二至四錯峰",
            "leg_monfri": "週一/五銜接",
            "leg_weekend": "週末(六-日)",
            "p1_note": "主客群MECE互斥合計=100% | 右側=跨城/跨境佔比",
            "wd_fmt": "二至四 {mid:.0f}% | 一/五 {mf:.0f}% | 末 {wk:.0f}%",
            "coll_lbl": "收藏",
            "cross_lbl": "跨城",
            "unit_post": "篇",
            "unit_post_short": "帖",
            "unit_q": "問",
            "p2_note": "1.入園拉力(青) | 2.勸退阻滯(紅,含單人隊/搶飛/頂門資訊差) | 3.消費升級(藍)",
            "tag_pull": "拉力",
            "tag_fric": "阻滯",
            "tag_up": "升級",
            "consult_hdr": f"留言區遊前問嘢卡點 Top 4（共 {summary_kpis['total_questions']:,} 條發問 / 近期落實出行 {summary_kpis['dated_intent_total']} 條）",
            "p3_pos": "好評",
            "p3_neu": "中立",
            "p3_neg": "差評",
            "p3_bar_hdr": "上條=貼文預期 / 下條=留言實測",
            "p3_star_hdr": "得分(預期→實測) & 原聲",
            "p3_exp_tag": "預期",
            "p3_act_tag": "實測",
            "p3_sub_fmt": "貼 {posts} | 留言 {comms}條",
            "p3_neg_fmt": "{neg_cnt}差評 · {likes_s}讚共鳴",
            "p3_drop_fmt": "↓{drop:.1f}",
            "p3_fail_fmt": "↓{drop:.1f}",
            "p3_praise_pfx": "讚",
            "p3_pain_pfx": "槽",
            "p4_cal_hdr": "4.1 日曆假期篩選 (2026年11月熱度)",
            "cal_fcst": "預報",
            "p4_hist_hdr": "全量歷史日曆類型分佈（顏色區分）",
            "p4_hko_hdr": "4.2 香港天文台(HKO) 未來7日天氣",
            "hko_live": "實時接入 HKO",
            "hko_off": "HKO接口離線·待聯網擷取",
            "hko_stat_fmt": "狀態: {st} | 僅顯示未來7日",
            "persona_map": {
                "暴走式游玩": "暴走式遊玩",
                "打卡出片": "打卡出片",
                "亲子家庭": "親子家庭",
                "长辈同行": "長輩同行",
                "泛大众类别": "泛大眾類別",
            },
            "short_label_map": {
                "1.1 IP情怀与独家项目": "1.1 IP情懷與獨家項目",
                "1.2 社交出片、主题美食与仪式感": "1.2 打卡影相/主題美食/儀式感",
                "1.3 节庆限定活动与季节主题": "1.3 節慶限定活動與季節主題",
                "1.4 错峰低排队与高性价比刷园": "1.4 錯峰少排隊與高性價比",
                "2.1 规则复杂、入园信息差(含单人/抢券/顶门)": "2.1 規則/資訊差(單人/搶飛/頂門)",
                "2.2 价格敏感与餐饮/设施“刺客”落差": "2.2 價錢敏感與餐飲設施刺客",
                "2.3 超长排队与体力透支": "2.3 排長龍超時與體力透支",
                "3.1 购买优速通/官方酒店/行李寄存/交通方案": "3.1 快證/酒店/寄存行李/交通方案",
            },
            "short_consult_map": {
                "择期人流与开园时间确认": "揀幾時去與開園時間",
                "优速通/快通/早享卡购买决策": "買唔買快證/早享卡決策",
                "整理券抢票与App绑票规则": "搶整理券與App綁飛",
                "餐饮推荐、自带食品与存包安检": "園內食咩/帶食物同寄存",
            },
            "inpark_map": {
                "1. 排队体验与预约效率": "1. 排隊體驗與預約效率",
                "2. 热门项目与演艺体验": "2. 熱門項目與演藝體驗",
                "3. 餐饮/纪念品服务与定价": "3. 餐飲/紀念品服務與定價",
                "4. 游园路线规划": "4. 遊園路線規劃",
                "5. 天气与季节影响": "5. 天氣與季節影響",
            },
            "voice_map": {
                "不用排": "唔使排", "免排队": "免排隊", "太久": "太耐", "排队久": "排好耐",
                "抢不到": "搶唔到", "插队": "打尖", "晕": "暈", "无聊": "無聊", "普通": "一般",
                "值得": "抵玩", "美味": "好味", "性价比": "性價比", "好喝": "好飲",
                "难吃": "難食", "不好吃": "唔好食", "离谱": "離譜", "太贵": "太貴", "好贵": "好貴",
                "顺": "順暢", "省时": "慳時間", "丝滑": "順滑", "累": "好攰", "回头路": "行回頭路",
                "晴天": "好天", "室内": "室內", "凉快": "涼爽", "下雨": "落雨", "冷": "凍",
                "台风": "打風", "停运": "停運",
            },
            "cal_map": {
                "公共节假日": "公眾假期",
                "秋假窗口(10月下旬-11月)": "秋假檔期(10下-11月)",
                "暑期假期(7-8月)": "暑假檔期",
                "大陆调休补班日": "內地調休補班日",
                "常规周末": "常規週末",
                "常规工作日": "常規工作日(平日)",
            },
        }
    else:
        t = {
            "html_lang": "zh-CN",
            "font_family": '"PingFang SC", "Helvetica Neue", Arial, sans-serif',
            "banner_h1": "环球影城小红书舆情分析看板（四模块最终架构 Sample v3.0）",
            "banner_p": "1.MECE客群画像 × 2.游前决策动因与转化 × 3.园内体验好中差与体验得分 × 4.日历假期筛选与香港天文台7日天气",
            "badge": f"样本规模: {summary_kpis['n_posts']} 帖 / {summary_kpis['n_comments']:,} 评 | Sample v3.0",
            "kpi1_title": "第一主客群: 暴走式游玩(互斥)",
            "kpi1_sub": f"占全量 {summary_kpis['sp_cov']*100:.1f}% (已标识客群39.8%)",
            "kpi2_title": "跨城/跨境旅居客(轴2)",
            "kpi2_sub": f"占全量 {summary_kpis['cross_cov']*100:.1f}% | 亲子跨城率 {summary_kpis['family_cross_pct']:.1f}%",
            "kpi3_title": "秋假窗口(10下-11月)",
            "kpi3_sub": f"占全量 {summary_kpis['autumn_cov']*100:.1f}% | 评论 {summary_kpis['autumn_comms']:,}条",
            "kpi4_title": "行前咨询漏斗占比",
            "kpi4_sub": f"共 {summary_kpis['total_questions']:,} 条提问 | 确定出行 {summary_kpis['dated_intent_total']}条",
            "kpi5_title": "实测得分最低维度",
            "kpi5_unit": "分",
            "kpi5_drop_fmt": "跌{drop:.1f}分",
            "kpi6_title": "差评数量最多维度",
            "kpi6_unit": "条",
            "kpi6_like_sfx": "赞共鸣",
            "p1_title": "1. 客群画像：四大互斥主客群(100%) × 跨城渗透 × 三段星期",
            "p1_tag": "MECE双轴",
            "p2_title": "2. 游前决策动因与转化（拉力 / 阻滞 / 升级 / 咨询卡点）",
            "p2_tag": "Pre-Visit 漏斗",
            "p3_title": "3. 园内体验与情绪落差（好中差分布 × 体验得分 × 原声痛点）",
            "p3_tag": "In-Park 5维",
            "p4_title": "4. 日期与天气（日历假期筛选 × HKO 未来7日天气融合）",
            "p4_tag": "日历 + 天文台",
            "leg_midweek": "周二-四错峰",
            "leg_monfri": "周一/五衔接",
            "leg_weekend": "周末(六-日)",
            "p1_note": "主客群MECE互斥合计=100% | 右侧=跨城/跨境占比",
            "wd_fmt": "二-四 {mid:.0f}% | 一/五 {mf:.0f}% | 末 {wk:.0f}%",
            "coll_lbl": "收藏",
            "cross_lbl": "跨城",
            "unit_post": "篇",
            "unit_post_short": "帖",
            "unit_q": "问",
            "p2_note": "1.入园拉力(青) | 2.劝退阻滞(红,含单人/抢券/顶门信息差) | 3.消费升级(蓝)",
            "tag_pull": "拉力",
            "tag_fric": "阻滞",
            "tag_up": "升级",
            "consult_hdr": f"评论区行前决策咨询卡点 Top 4（共 {summary_kpis['total_questions']:,} 条提问 / 近期确定出行 {summary_kpis['dated_intent_total']} 条）",
            "p3_pos": "好评",
            "p3_neu": "中立",
            "p3_neg": "差评",
            "p3_bar_hdr": "上条=帖文预期 / 下条=评论实测",
            "p3_star_hdr": "得分(预期→实测) & 原声",
            "p3_exp_tag": "预期",
            "p3_act_tag": "实测",
            "p3_sub_fmt": "帖 {posts} | 评 {comms}条",
            "p3_neg_fmt": "{neg_cnt}差评 · {likes_s}赞共鸣",
            "p3_drop_fmt": "↓{drop:.1f}",
            "p3_fail_fmt": "↓{drop:.1f}",
            "p3_praise_pfx": "赞",
            "p3_pain_pfx": "槽",
            "p4_cal_hdr": "4.1 日历假期筛选 (2026年11月热力)",
            "cal_fcst": "预报",
            "p4_hist_hdr": "全量历史日历类型分布（颜色区分）",
            "p4_hko_hdr": "4.2 香港天文台(HKO) 未来7日天气",
            "hko_live": "实时接入 HKO",
            "hko_off": "HKO接口离线·待联网拉取",
            "hko_stat_fmt": "状态: {st} | 仅显示未来7日",
            "persona_map": {
                "暴走式游玩": "暴走式游玩",
                "打卡出片": "打卡出片",
                "亲子家庭": "亲子家庭",
                "长辈同行": "长辈同行",
                "泛大众类别": "泛大众类别",
            },
            "short_label_map": {
                "1.1 IP情怀与独家项目": "1.1 IP情怀与独家项目",
                "1.2 社交出片、主题美食与仪式感": "1.2 社交出片/主题美食/仪式感",
                "1.3 节庆限定活动与季节主题": "1.3 节庆限定活动与季节主题",
                "1.4 错峰低排队与高性价比刷园": "1.4 错峰低排队与高性价比",
                "2.1 规则复杂、入园信息差(含单人/抢券/顶门)": "2.1 规则/信息差(单人/抢券/顶门)",
                "2.2 价格敏感与餐饮/设施“刺客”落差": "2.2 价格敏感与餐饮设施刺客",
                "2.3 超长排队与体力透支": "2.3 超长排队与体力透支",
                "3.1 购买优速通/官方酒店/行李寄存/交通方案": "3.1 优速通/酒店/行李/交通方案",
            },
            "short_consult_map": {
                "择期人流与开园时间确认": "择期人流与开园时间",
                "优速通/快通/早享卡购买决策": "快通/早享卡购买决策",
                "整理券抢票与App绑票规则": "整理券与App绑票规则",
                "餐饮推荐、自带食品与存包安检": "餐饮/自带食品与存包",
            },
            "inpark_map": {
                "1. 排队体验与预约效率": "1. 排队体验与预约效率",
                "2. 热门项目与演艺体验": "2. 热门项目与演艺体验",
                "3. 餐饮/纪念品服务与定价": "3. 餐饮/纪念品服务与定价",
                "4. 游园路线规划": "4. 游园路线规划",
                "5. 天气与季节影响": "5. 天气与季节影响",
            },
            "voice_map": {},
            "cal_map": {
                "公共节假日": "公共节假日",
                "秋假窗口(10月下旬-11月)": "秋假窗口(10下-11月)",
                "暑期假期(7-8月)": "暑期假期",
                "大陆调休补班日": "大陆调休补班日",
                "常规周末": "常规周末",
                "常规工作日": "常规工作日",
            },
        }

    def tr_hko(txt):
        if not is_yue:
            return txt
        rep = (
            ("周", "週"),
            ("待联网拉取", "待聯網擷取"),
            ("联网实时获取", "聯網實時擷取"),
            ("室内/室外自动联动", "室內/室外自動聯動"),
            ("高风险", "高風險"),
            ("阴晴参考", "陰晴參考"),
            ("微雨提醒", "微雨提醒"),
            ("室内导流预警", "室內導流預警"),
        )
        out = str(txt)
        for src, dst in rep:
            out = out.replace(src, dst)
        return out

    # --- Panel 1: 1.客群画像 (MECE互斥主客群 + 跨城渗透 + 三段式100%星期分布) ---
    p1_bars = []
    max_p_cnt = max([r["posts"] for r in persona_rows], default=1)
    y0 = 40
    for idx, r in enumerate(persona_rows):
        y = y0 + idx * 55
        w_post = max(6, round(r["posts"] / max_p_cnt * 205))
        mid_pct, mf_pct, wk_pct = r["midweek_share"] * 100, r["monfri_share"] * 100, r["weekend_share"] * 100
        bar_total_w = 185
        w_mid = round(r["midweek_share"] * bar_total_w)
        w_mf = round(r["monfri_share"] * bar_total_w)
        w_wk = bar_total_w - w_mid - w_mf
        is_unsp = "泛大众" in r["name"]
        short_name = t["persona_map"].get(r["name"], r["name"])
        bar_col = "#94a3b8" if is_unsp else ("#2563eb" if r["name"] == "暴走式游玩" else "#0f766e")
        txt_col = "#475569" if is_unsp else ("#1d4ed8" if r["name"] == "暴走式游玩" else "#0f172a")
        wd_line = t["wd_fmt"].format(mid=mid_pct, mf=mf_pct, wk=wk_pct)
        p1_bars.append(f"""
        <g transform="translate(0,{y})">
          <text x="0" y="13" font-size="12.5" font-weight="700" fill="{txt_col}">{esc(short_name)}</text>
          <text x="0" y="30" font-size="10" fill="#64748b">{t['coll_lbl']} {r['avg_coll']:.0f} | NSS {r['nss']*100:+.1f}%</text>
          <rect x="132" y="2" width="205" height="14" rx="4" fill="#f1f5f9"/>
          <rect x="132" y="2" width="{w_post}" height="14" rx="4" fill="{bar_col}"/>
          <text x="{138 + w_post}" y="13" font-size="11" font-weight="700" fill="#0f172a">{r['posts']}{t['unit_post']} ({r['cov']*100:.1f}%)</text>
          <rect x="444" y="1" width="90" height="17" rx="8" fill="#eef2ff" stroke="#c7d2fe"/>
          <text x="489" y="13" text-anchor="middle" font-size="9.5" font-weight="700" fill="#3730a3">{t['cross_lbl']} {r['cross_share']*100:.0f}%</text>
          <rect x="132" y="21" width="{w_mid}" height="10" fill="#0ea5e9"/>
          <rect x="{132 + w_mid}" y="21" width="{w_mf}" height="10" fill="#8b5cf6"/>
          <rect x="{132 + w_mid + w_mf}" y="21" width="{w_wk}" height="10" fill="#f59e0b"/>
          <text x="323" y="30" font-size="9.5" fill="#475569">{esc(wd_line)}</text>
        </g>""")
    panel1_svg = f"""
    <svg width="540" height="308" viewBox="0 0 540 308" xmlns="http://www.w3.org/2000/svg">
      <rect x="0" y="3" width="10" height="10" rx="2" fill="#0ea5e9"/><text x="14" y="12" font-size="10.5" fill="#334155">{esc(t['leg_midweek'])}</text>
      <rect x="92" y="3" width="10" height="10" rx="2" fill="#8b5cf6"/><text x="106" y="12" font-size="10.5" fill="#334155">{esc(t['leg_monfri'])}</text>
      <rect x="180" y="3" width="10" height="10" rx="2" fill="#f59e0b"/><text x="194" y="12" font-size="10.5" fill="#334155">{esc(t['leg_weekend'])}</text>
      <text x="275" y="12" font-size="10" font-weight="700" fill="#1d4ed8">{esc(t['p1_note'])}</text>
      {''.join(p1_bars)}
    </svg>"""

    # --- Panel 2: 2.游前决策动因与转化 ---
    p2_items = []
    short_label_map = t["short_label_map"]
    combined_pre = (
        [(t["tag_pull"], short_label_map.get(r["name"], r["name"]), r["posts"], r["cov"], "#0d9488") for r in funnel_pull_rows]
        + [(t["tag_fric"], short_label_map.get(r["name"], r["name"]), r["posts"], r["cov"], "#dc2626") for r in funnel_friction_rows]
        + [(t["tag_up"], short_label_map.get(r["name"], r["name"]), r["posts"], r["cov"], "#2563eb") for r in funnel_upgrade_rows]
    )
    max_pre = max([x[2] for x in combined_pre], default=1)
    for idx, (tag, lbl, cnt, cov, col) in enumerate(combined_pre):
        y = 22 + idx * 25
        bw = max(8, round(cnt / max_pre * 180))
        p2_items.append(f"""
        <g transform="translate(0,{y})">
          <rect x="0" y="1" width="34" height="16" rx="4" fill="{col}" opacity="0.14"/>
          <text x="17" y="12.5" text-anchor="middle" font-size="9.5" font-weight="700" fill="{col}">{esc(tag)}</text>
          <text x="41" y="12.5" font-size="11" font-weight="600" fill="#1e293b">{esc(lbl)}</text>
          <rect x="256" y="2" width="180" height="13" rx="3" fill="#f1f5f9"/>
          <rect x="256" y="2" width="{bw}" height="13" rx="3" fill="{col}"/>
          <text x="{262+bw}" y="12.5" font-size="10.5" font-weight="700" fill="#0f172a">{cnt}{t['unit_post']} ({cov*100:.1f}%)</text>
        </g>""")

    short_consult_map = t["short_consult_map"]
    consult_pills = []
    for idx, cr in enumerate(consult_rows[:4]):
        cx = (idx % 2) * 268
        cy = 248 + (idx // 2) * 32
        short_c = short_consult_map.get(cr["topic"], cr["topic"][:12])
        consult_pills.append(f"""
        <g transform="translate({cx},{cy})">
          <rect x="0" y="0" width="260" height="25" rx="6" fill="#fff7ed" stroke="#fed7aa"/>
          <text x="10" y="16.5" font-size="11" font-weight="600" fill="#9a3412">#{idx+1} {esc(short_c)}</text>
          <text x="250" y="16.5" text-anchor="end" font-size="11" font-weight="700" fill="#c2410c">{cr['cnt']}{t['unit_q']} ({cr['share']*100:.1f}%)</text>
        </g>""")

    panel2_svg = f"""
    <svg width="540" height="308" viewBox="0 0 540 308" xmlns="http://www.w3.org/2000/svg">
      <text x="0" y="13" font-size="10.5" fill="#64748b">{esc(t['p2_note'])}</text>
      {''.join(p2_items)}
      <text x="0" y="238" font-size="11.5" font-weight="700" fill="#9a3412">{esc(t['consult_hdr'])}</text>
      {''.join(consult_pills)}
    </svg>"""

    # --- Panel 3: 3.园内体验与情绪落差 (好中差100%双对比条 + 5分制星级 + 差评条数/点赞共鸣 + 高频原声词胶囊) ---
    p3_items = []
    bar_x, bar_w = 178, 174
    def render_100_bar(y_off, pos_r, neu_r, neg_r):
        wg = round(pos_r * bar_w)
        wn = round(neu_r * bar_w)
        wr = bar_w - wg - wn
        segs = [
            (bar_x, wg, "#10b981", "#ffffff", pos_r * 100),
            (bar_x + wg, wn, "#cbd5e1", "#334155", neu_r * 100),
            (bar_x + wg + wn, wr, "#ef4444", "#ffffff", neg_r * 100),
        ]
        out = []
        for sx, sw, fill_c, txt_c, pct in segs:
            if sw <= 0:
                continue
            out.append(f'<rect x="{sx}" y="{y_off}" width="{sw}" height="15" fill="{fill_c}"/>')
            if sw >= 19:
                f_sz = 8.5 if sw >= 25 else 7.8
                out.append(f'<text x="{sx + sw/2:.1f}" y="{y_off + 10.8}" text-anchor="middle" font-size="{f_sz}" font-weight="700" fill="{txt_c}">{pct:.0f}%</text>')
        return "".join(out)

    for idx, r in enumerate(inpark_rows):
        y = 28 + idx * 60
        disp_name = t["inpark_map"].get(r["aspect"], r["aspect"])
        p3_sub = t["p3_sub_fmt"].format(posts=r["posts"], comms=r["comments"])
        likes_s = fmt_cnt(r["comm_neg_likes"])
        neg_badge_txt = t["p3_neg_fmt"].format(neg_cnt=r["comm_neg_cnt"], likes_s=likes_s)
        high_res = r["comm_neg_likes"] >= 10000
        nb_bg = "#ffe4e6" if high_res else "#fff1f2"
        nb_bd = "#fda4af" if high_res else "#fecdd3"

        score_drop_pct = r["score_drop_pct"] * 100
        is_warn = r["comm_score_pct"] < 0.60 or score_drop_pct >= 12.0
        act_col = "#dc2626" if is_warn else "#d97706"
        drop_bg = "#fee2e2" if is_warn else "#ffedd5"
        drop_bd = "#fca5a5" if is_warn else "#fed7aa"
        drop_fg = "#b91c1c" if is_warn else "#c2410c"
        drop_lbl = (t["p3_fail_fmt"] if is_warn else t["p3_drop_fmt"]).format(drop=score_drop_pct)

        p_voice_str = f"{t['p3_praise_pfx']}:{tr_voice_list(r['pos_voice'])}"
        n_voice_str = f"{t['p3_pain_pfx']}:{tr_voice_list(r['neg_voice'])}"
        exp_bars = render_100_bar(4, r["post_pos_rate"], r["post_neu_rate"], r["post_neg_rate"])
        act_bars = render_100_bar(27, r["comm_pos_rate"], r["comm_neu_rate"], r["comm_neg_rate"])
        sep_line = f'<line x1="0" y1="55" x2="540" y2="55" stroke="#f1f5f9" stroke-width="1"/>' if idx < 4 else ""

        p3_items.append(f"""
        <g transform="translate(0,{y})">
          <text x="0" y="13" font-size="11.2" font-weight="700" fill="#1e293b">{esc(disp_name)}</text>
          <text x="0" y="27" font-size="9" fill="#64748b">{esc(p3_sub)}</text>
          <rect x="0" y="33" width="142" height="16" rx="4" fill="{nb_bg}" stroke="{nb_bd}"/>
          <text x="71" y="44" text-anchor="middle" font-size="8.6" font-weight="700" fill="#9f1239">{esc(neg_badge_txt)}</text>

          <rect x="152" y="4" width="22" height="15" rx="3" fill="#eff6ff" stroke="#bfdbfe"/>
          <text x="163" y="14.5" text-anchor="middle" font-size="8.2" font-weight="700" fill="#1d4ed8">{esc(t['p3_exp_tag'])}</text>
          {exp_bars}
          <rect x="{bar_x}" y="4" width="{bar_w}" height="15" fill="none" stroke="#cbd5e1" stroke-width="0.6"/>

          <rect x="152" y="27" width="22" height="15" rx="3" fill="#fff7ed" stroke="#fed7aa"/>
          <text x="163" y="37.5" text-anchor="middle" font-size="8.2" font-weight="700" fill="#c2410c">{esc(t['p3_act_tag'])}</text>
          {act_bars}
          <rect x="{bar_x}" y="27" width="{bar_w}" height="15" fill="none" stroke="#cbd5e1" stroke-width="0.6"/>

          <text x="364" y="16" font-size="11.5" font-weight="800" fill="#475569">{r['post_score_pct']*100:.1f} <tspan fill="#94a3b8" font-weight="600">→</tspan> <tspan fill="{act_col}">{r['comm_score_pct']*100:.1f}</tspan></text>
          <rect x="476" y="3" width="64" height="16" rx="4" fill="{drop_bg}" stroke="{drop_bd}"/>
          <text x="508" y="14" text-anchor="middle" font-size="8.5" font-weight="700" fill="{drop_fg}">{esc(drop_lbl)}</text>

          <rect x="364" y="26" width="85" height="18" rx="4" fill="#ecfdf5" stroke="#a7f3d0"/>
          <text x="406.5" y="38" text-anchor="middle" font-size="8.2" font-weight="600" fill="#065f46">{esc(p_voice_str)}</text>
          <rect x="453" y="26" width="87" height="18" rx="4" fill="#fef2f2" stroke="#fecaca"/>
          <text x="496.5" y="38" text-anchor="middle" font-size="8.2" font-weight="600" fill="#991b1b">{esc(n_voice_str)}</text>
          {sep_line}
        </g>""")

    panel3_svg = f"""
    <svg width="540" height="322" viewBox="0 0 540 322" xmlns="http://www.w3.org/2000/svg">
      <rect x="0" y="4" width="9" height="9" rx="2" fill="#10b981"/><text x="12" y="12" font-size="9.5" font-weight="600" fill="#334155">{esc(t['p3_pos'])}</text>
      <rect x="42" y="4" width="9" height="9" rx="2" fill="#cbd5e1"/><text x="54" y="12" font-size="9.5" font-weight="600" fill="#334155">{esc(t['p3_neu'])}</text>
      <rect x="84" y="4" width="9" height="9" rx="2" fill="#ef4444"/><text x="96" y="12" font-size="9.5" font-weight="600" fill="#334155">{esc(t['p3_neg'])}</text>
      <text x="152" y="12" font-size="9.2" font-weight="600" fill="#475569">{esc(t['p3_bar_hdr'])}</text>
      <text x="364" y="12" font-size="9.2" font-weight="600" fill="#475569">{esc(t['p3_star_hdr'])}</text>
      <line x1="0" y1="20" x2="540" y2="20" stroke="#e2e8f0" stroke-width="1"/>
      {''.join(p3_items)}
    </svg>"""

    # --- Panel 4: 4.日期与天气 (左: 2026年11月日历筛选矩阵 + 假期对比 | 右: 香港天文台未来7日天气) ---
    cal = calendar.Calendar(firstweekday=0)
    nov_weeks = cal.monthdayscalendar(2026, 11)
    cal_cells = []
    wd_hdrs = ["一", "二", "三", "四", "五", "六", "日"]
    for wi, wh in enumerate(wd_hdrs):
        cal_cells.append(f'<text x="{16 + wi*34}" y="29" text-anchor="middle" font-size="9.5" font-weight="700" fill="#64748b">{wh}</text>')

    for r_i, week in enumerate(nov_weeks):
        for c_i, day_num in enumerate(week):
            if day_num == 0:
                continue
            d_str = f"2026-11-{day_num:02d}"
            cnt = nov_day_counts.get(d_str, 0)
            is_autumn_break = 1 <= day_num <= 18
            is_hko_window = 20 <= day_num <= 26
            is_weekend = c_i >= 5
            if is_hko_window:
                bg, bd, tc = "#e0f2fe", "#0284c7", "#0369a1"
            elif is_autumn_break and cnt > 0:
                bg, bd, tc = "#ede9fe", "#7c3aed", "#4c1d95"
            elif is_autumn_break:
                bg, bd, tc = "#f5f3ff", "#c4b5fd", "#5b21b6"
            elif is_weekend:
                bg, bd, tc = "#dbeafe", "#2563eb", "#1e40af"
            else:
                bg, bd, tc = "#f1f5f9", "#cbd5e1", "#475569"
            cx = 2 + c_i * 34
            cy = 35 + r_i * 22
            badge = f"({cnt})" if cnt > 0 else ""
            fcst_lbl = t["cal_fcst"] if is_hko_window else ""
            dash_attr = ' stroke-dasharray="2,1.5"' if is_hko_window else ""
            cal_cells.append(f"""
            <g transform="translate({cx},{cy})">
              <rect x="0" y="0" width="30" height="19" rx="3.5" fill="{bg}" stroke="{bd}" stroke-width="1"{dash_attr}/>
              <text x="15" y="9.2" text-anchor="middle" font-size="8.6" font-weight="700" fill="{tc}">{day_num}</text>
              <text x="15" y="16.8" text-anchor="middle" font-size="7" fill="{tc}">{badge if badge else fcst_lbl}</text>
            </g>""")

    cal_summary_bars = []
    cal_color_map = {
        "公共节假日": "#dc2626",
        "秋假窗口(10月下旬-11月)": "#7c3aed",
        "暑期假期(7-8月)": "#0d9488",
        "大陆调休补班日": "#d97706",
        "常规周末": "#2563eb",
        "常规工作日": "#64748b",
    }
    show_cals = [r for r in calendar_rows if r["type"] in cal_color_map]
    for idx, cr in enumerate(show_cals):
        cy = 192 + idx * 22
        ccol = cal_color_map.get(cr["type"], "#475569")
        short_ct = t["cal_map"].get(cr["type"], cr["type"])
        cal_summary_bars.append(f"""
        <g transform="translate(0,{cy})">
          <rect x="0" y="1.5" width="8" height="13" rx="2" fill="{ccol}"/>
          <text x="14" y="12" font-size="10.5" font-weight="600" fill="#1e293b">{esc(short_ct)}</text>
        </g>""")

    hko_cards = []
    hko_status_txt = t["hko_live"] if hko_7day["status"] == "live" else t["hko_off"]
    hko_status_line = t["hko_stat_fmt"].format(st=hko_status_txt)
    hko_status_col = "#059669" if hko_7day["status"] == "live" else "#0369a1"
    for idx, d in enumerate(hko_7day["days"][:7]):
        cy = 34 + idx * 41
        is_risk = "高风险" in d["risk"]
        c_bg = "#fef2f2" if is_risk else "#f0f9ff"
        c_bd = "#fca5a5" if is_risk else "#bae6fd"
        wd_disp = tr_hko(d["weekday"])
        w_disp = tr_hko(d["weather"])
        psr_disp = tr_hko(d["psr"])
        tr_disp = tr_hko(d["temp_range"])
        rk_disp = tr_hko(d["risk"])
        hko_cards.append(f"""
        <g transform="translate(256,{cy})">
          <rect x="0" y="0" width="282" height="35" rx="6" fill="{c_bg}" stroke="{c_bd}"/>
          <text x="10" y="15" font-size="11" font-weight="700" fill="#0f172a">{d['date']} ({esc(wd_disp)})</text>
          <text x="10" y="29" font-size="9.5" fill="#475569">{esc(w_disp)} · {esc(psr_disp)}</text>
          <text x="272" y="15" text-anchor="end" font-size="10.5" font-weight="700" fill="#0369a1">{esc(tr_disp)}</text>
          <text x="272" y="29" text-anchor="end" font-size="9" font-weight="600" fill="{'#dc2626' if is_risk else '#0284c7'}">{esc(rk_disp)}</text>
        </g>""")

    panel4_svg = f"""
    <svg width="540" height="322" viewBox="0 0 540 322" xmlns="http://www.w3.org/2000/svg">
      <text x="0" y="13" font-size="11" font-weight="700" fill="#1e293b">{esc(t['p4_cal_hdr'])}</text>
      {''.join(cal_cells)}
      <text x="0" y="180" font-size="10.2" font-weight="700" fill="#475569">{esc(t['p4_hist_hdr'])}</text>
      {''.join(cal_summary_bars)}
      <line x1="246" y1="6" x2="246" y2="322" stroke="#e2e8f0" stroke-width="1.5"/>
      <text x="256" y="13" font-size="11" font-weight="700" fill="#1e293b">{esc(t['p4_hko_hdr'])}</text>
      <text x="256" y="27" font-size="9.5" font-weight="600" fill="{hko_status_col}">{esc(hko_status_line)}</text>
      {''.join(hko_cards)}
    </svg>"""

    min_score_disp = t["inpark_map"].get(summary_kpis["min_score_name"], summary_kpis["min_score_name"])
    max_neg_disp = t["inpark_map"].get(summary_kpis["max_neg_name"], summary_kpis["max_neg_name"])
    kpi1_val = f"{summary_kpis['sp_posts']} {t['unit_post']}"
    kpi2_val = f"{summary_kpis['cross_posts']} {t['unit_post']}"
    kpi3_val = f"{summary_kpis['autumn_posts']} {t['unit_post']}"
    kpi6_val = f"{summary_kpis['max_neg_cnt']} {t['kpi6_unit']}"
    kpi6_likes_s = fmt_cnt(summary_kpis["max_neg_likes"])
    kpi5_sub = f"{min_score_disp} ({t['kpi5_drop_fmt'].format(drop=summary_kpis['min_score_drop']*100)})"
    kpi6_sub = f"{max_neg_disp[:7]} · {kpi6_likes_s}{t['kpi6_like_sfx']}"

    html_content = f"""<!DOCTYPE html>
<html lang="{t['html_lang']}">
<head>
<meta charset="UTF-8"/>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: {t['font_family']}; }}
  html, body {{ width: 1220px; min-height: 1100px; background: #f1f5f9; }}
  body {{ padding: 12px 20px; color: #0f172a; }}
  .banner {{
    background: linear-gradient(135deg, #0f172a 0%, #1e3a8a 100%);
    color: #fff; padding: 12px 22px; border-radius: 12px; margin-bottom: 9px;
    display: flex; justify-content: space-between; align-items: center;
  }}
  .banner h1 {{ font-size: 19px; font-weight: 700; letter-spacing: 0.3px; }}
  .banner p {{ font-size: 11.5px; color: #cbd5e1; margin-top: 3px; }}
  .badge {{ background: rgba(255,255,255,0.16); border: 1px solid rgba(255,255,255,0.3); padding: 6px 12px; border-radius: 20px; font-size: 11.5px; font-weight: 600; }}
  .kpi-row {{ display: grid; grid-template-columns: repeat(6, 1fr); gap: 10px; margin-bottom: 9px; }}
  .kpi-card {{ background: #fff; border-radius: 10px; padding: 8px 13px; border: 1px solid #e2e8f0; box-shadow: 0 1px 2px rgba(0,0,0,0.03); }}
  .kpi-title {{ font-size: 11px; color: #64748b; font-weight: 600; }}
  .kpi-val {{ font-size: 21px; font-weight: 800; color: #1e3a8a; margin: 2px 0 2px; }}
  .kpi-sub {{ font-size: 10px; color: #475569; white-space: nowrap; }}
  .grid-2x2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }}
  .panel {{ background: #fff; border-radius: 12px; padding: 10px 15px; border: 1px solid #e2e8f0; box-shadow: 0 1px 3px rgba(0,0,0,0.04); }}
  .panel-hdr {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 2px solid #f1f5f9; padding-bottom: 5px; margin-bottom: 6px; }}
  .panel-title {{ font-size: 14px; font-weight: 700; color: #0f172a; }}
  .panel-tag {{ font-size: 10.5px; font-weight: 700; padding: 2px 8px; border-radius: 10px; background: #e0f2fe; color: #0369a1; }}
</style>
</head>
<body>
  <div class="banner">
    <div>
      <h1>{esc(t['banner_h1'])}</h1>
      <p>{esc(t['banner_p'])}</p>
    </div>
    <div class="badge">{esc(t['badge'])}</div>
  </div>

  <div class="kpi-row">
    <div class="kpi-card">
      <div class="kpi-title">{esc(t['kpi1_title'])}</div>
      <div class="kpi-val">{esc(kpi1_val)}</div>
      <div class="kpi-sub">{esc(t['kpi1_sub'])}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-title">{esc(t['kpi2_title'])}</div>
      <div class="kpi-val" style="color:#4f46e5;">{esc(kpi2_val)}</div>
      <div class="kpi-sub">{esc(t['kpi2_sub'])}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-title">{esc(t['kpi3_title'])}</div>
      <div class="kpi-val" style="color:#7c3aed;">{esc(kpi3_val)}</div>
      <div class="kpi-sub">{esc(t['kpi3_sub'])}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-title">{esc(t['kpi4_title'])}</div>
      <div class="kpi-val" style="color:#0d9488;">{summary_kpis['q_rate']*100:.1f}%</div>
      <div class="kpi-sub">{esc(t['kpi4_sub'])}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-title">{esc(t['kpi5_title'])}</div>
      <div class="kpi-val" style="color:#dc2626;">{summary_kpis['min_score_val']*100:.1f} {esc(t['kpi5_unit'])}</div>
      <div class="kpi-sub">{esc(kpi5_sub)}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-title">{esc(t['kpi6_title'])}</div>
      <div class="kpi-val" style="color:#c2410c;">{esc(kpi6_val)}</div>
      <div class="kpi-sub">{esc(kpi6_sub)}</div>
    </div>
  </div>

  <div class="grid-2x2">
    <div class="panel">
      <div class="panel-hdr">
        <div class="panel-title">{esc(t['p1_title'])}</div>
        <div class="panel-tag">{esc(t['p1_tag'])}</div>
      </div>
      {panel1_svg}
    </div>
    <div class="panel">
      <div class="panel-hdr">
        <div class="panel-title">{esc(t['p2_title'])}</div>
        <div class="panel-tag">{esc(t['p2_tag'])}</div>
      </div>
      {panel2_svg}
    </div>
    <div class="panel">
      <div class="panel-hdr">
        <div class="panel-title">{esc(t['p3_title'])}</div>
        <div class="panel-tag">{esc(t['p3_tag'])}</div>
      </div>
      {panel3_svg}
    </div>
    <div class="panel">
      <div class="panel-hdr">
        <div class="panel-title">{esc(t['p4_title'])}</div>
        <div class="panel-tag">{esc(t['p4_tag'])}</div>
      </div>
      {panel4_svg}
    </div>
  </div>
</body>
</html>"""

    with open(html_path, "w", encoding="utf-8") as fp:
        fp.write(html_content)

    if os.path.exists(CHROME_BIN):
        cmd = [
            CHROME_BIN, "--headless=new", "--disable-gpu", "--no-sandbox",
            f"--user-data-dir=/tmp/chrome_xhs_dash_{lang}",
            f"--screenshot={png_path}", "--window-size=1220,1010",
            "--force-device-scale-factor=2", f"file://{html_path}",
        ]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        _trim_chrome_bottom_wrap(png_path, pad_px=24)


# ==============================================================================
# 5. 主流程
# ==============================================================================

def main():
    parser = argparse.ArgumentParser(description="小红书主题乐园 v3.0 数据清洗与四模块分析 Pipeline")
    parser.add_argument("--with-excel", action="store_true", help="预留参数：同步生成更新版 Excel（当前默认仅出 Sample 图）")
    args = parser.parse_args()

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    random.seed(RANDOM_SEED)

    # Step 1: Posts
    post_file_counts = {}
    raw_posts = []
    for fpath in INPUT_POST_FILES:
        bname = os.path.basename(fpath)
        cnt = 0
        with open(fpath, "r", encoding="utf-8-sig", errors="replace") as fp:
            for row in csv.DictReader(fp):
                cnt += 1
                row["_source_file"] = bname
                raw_posts.append(row)
        post_file_counts[bname] = cnt

    total_raw_posts = len(raw_posts)
    missing_post_id_cnt = 0
    post_by_id = {}
    post_keywords_map = defaultdict(list)

    for row in raw_posts:
        nid = str(row.get("note_id", "")).strip()
        if not nid or len(nid) < 10:
            missing_post_id_cnt += 1
            continue
        kw = str(row.get("source_keyword", "")).strip()
        if kw and kw not in post_keywords_map[nid]:
            post_keywords_map[nid].append(kw)
        if nid not in post_by_id:
            post_by_id[nid] = row
        else:
            if float(row.get("last_modify_ts") or 0) >= float(post_by_id[nid].get("last_modify_ts") or 0):
                post_by_id[nid] = row

    dedup_post_cnt = len(post_by_id)
    dup_post_removed = total_raw_posts - missing_post_id_cnt - dedup_post_cnt

    cleaned_posts = []
    empty_post_text_cnt = 0
    invalid_post_time_cnt = 0

    for nid, row in post_by_id.items():
        raw_title = str(row.get("title", "")).strip()
        raw_desc = str(row.get("desc", "")).strip()
        raw_tags = str(row.get("tag_list", "")).strip()

        clean_title, title_emojis, _ = clean_xhs_text(raw_title)
        clean_desc, desc_emojis, _ = clean_xhs_text(raw_desc)
        if not clean_title and clean_desc:
            clean_title = clean_desc[:30] + ("..." if len(clean_desc) > 30 else "")

        full_clean_text = f"{clean_title}。{clean_desc}".strip("。")
        if not full_clean_text:
            empty_post_text_cnt += 1
            continue

        dt_pub = parse_timestamp(row.get("time"))
        dt_upd = parse_timestamp(row.get("last_update_time")) or dt_pub
        if dt_pub is None:
            invalid_post_time_cnt += 1
            continue

        liked_num = parse_xhs_count(row.get("liked_count"))
        collected_num = parse_xhs_count(row.get("collected_count"))
        comment_num = parse_xhs_count(row.get("comment_count"))
        share_num = parse_xhs_count(row.get("share_count"))
        interaction_total = liked_num + collected_num + comment_num + share_num

        collect_like_ratio = round(collected_num / max(liked_num, 1), 4)
        comment_like_ratio = round(comment_num / max(liked_num, 1), 4)

        all_emojis = title_emojis + desc_emojis
        sent_label, sent_score, pos_hits, neg_hits = analyze_sentiment(
            full_clean_text, emojis=all_emojis, is_post=True
        )
        dims = identify_all_v3_dimensions(full_clean_text, raw_tags)
        tokens = tokenize_chinese(full_clean_text)

        weighted_pain_score = round(math.log1p(liked_num) * abs(sent_score), 3) if sent_label == "负面" else 0.0
        all_kws_str = "|".join(post_keywords_map[nid])
        park_name = classify_park(all_kws_str, full_clean_text)

        weekday_idx = dt_pub.weekday()
        weekday_names = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
        if weekday_idx >= 5:
            day_type = "周末"
        elif weekday_idx in (1, 2, 3):
            day_type = "周中错峰(二-四)"
        else:
            day_type = "周一/周五衔接"

        cal_day_type = classify_calendar_day(dt_pub)

        cleaned_posts.append({
            "note_id": nid, "park": park_name, "type": str(row.get("type", "normal")).strip() or "normal",
            "source_keyword": post_keywords_map[nid][0] if post_keywords_map[nid] else "",
            "all_keywords": all_kws_str, "keyword_hit_count": len(post_keywords_map[nid]),
            "publish_time": dt_pub.strftime("%Y-%m-%d %H:%M:%S"), "publish_date": dt_pub.strftime("%Y-%m-%d"),
            "publish_month": dt_pub.strftime("%Y-%m"), "publish_hour": dt_pub.hour,
            "weekday": weekday_names[weekday_idx], "day_type": day_type, "calendar_day_type": cal_day_type,
            "update_time": dt_upd.strftime("%Y-%m-%d %H:%M:%S") if dt_upd else "",
            "nickname": str(row.get("nickname", "")).strip(),
            "creator_hash": str(row.get("creator_hash", "")).strip(),
            "raw_title": raw_title, "clean_title": clean_title, "raw_desc": raw_desc, "clean_desc": clean_desc,
            "full_clean_text": full_clean_text, "text_length": len(full_clean_text),
            "tag_list": raw_tags, "extracted_emojis": ",".join(all_emojis),
            "liked_num": liked_num, "collected_num": collected_num, "comment_num": comment_num, "share_num": share_num,
            "interaction_total": interaction_total, "collect_like_ratio": collect_like_ratio,
            "comment_like_ratio": comment_like_ratio, "is_high_collect_guide": 1 if collect_like_ratio > 0.5 else 0,
            "sentiment": sent_label, "sentiment_score": sent_score, "weighted_pain_score": weighted_pain_score,
            "pos_keywords": ",".join(pos_hits), "neg_keywords": ",".join(neg_hits),
            "primary_persona": dims["primary_persona"],
            "is_cross_border": dims["is_cross_border"],
            "travel_origin_type": "跨城/跨境旅居客" if dims["is_cross_border"] else "本地/未提及异地",
            "persona_score_trace": dims["persona_scores"],
            "previsit_pull_drivers": ",".join(dims["pulls"]),
            "previsit_frictions": ",".join(dims["frictions"]),
            "previsit_upgrades": ",".join(dims["upgrades"]),
            "inpark_aspects": ",".join(dims["inpark_aspects"]) if dims["inpark_aspects"] else "其他综合分享",
            "attractions": ",".join(dims["entities"]),
            "dated_intent": dims["dated_intent"],
            "weather_exposure": dims["weather_exposure"],
            "note_url": str(row.get("note_url", "")).strip(),
            "_tokens": tokens, "_pulls_list": dims["pulls"],
            "_frictions_list": dims["frictions"], "_upgrades_list": dims["upgrades"],
            "_inpark_list": dims["inpark_aspects"] if dims["inpark_aspects"] else ["其他综合分享"],
        })

    cleaned_posts.sort(key=lambda x: x["interaction_total"], reverse=True)
    valid_post_map = {p["note_id"]: p for p in cleaned_posts}

    # Step 2: Comments
    comment_file_counts = {}
    raw_comments = []
    for fpath in INPUT_COMMENT_FILES:
        bname = os.path.basename(fpath)
        cnt = 0
        with open(fpath, "r", encoding="utf-8-sig", errors="replace") as fp:
            for row in csv.DictReader(fp):
                cnt += 1
                row["_source_file"] = bname
                raw_comments.append(row)
        comment_file_counts[bname] = cnt

    total_raw_comments = len(raw_comments)
    missing_comment_id_cnt = 0
    comment_by_id = {}

    for row in raw_comments:
        cid = str(row.get("comment_id", "")).strip()
        if not cid or len(cid) < 10:
            missing_comment_id_cnt += 1
            continue
        if cid not in comment_by_id:
            comment_by_id[cid] = row
        else:
            if float(row.get("last_modify_ts") or 0) >= float(comment_by_id[cid].get("last_modify_ts") or 0):
                comment_by_id[cid] = row

    dedup_comment_cnt = len(comment_by_id)
    dup_comment_removed = total_raw_comments - missing_comment_id_cnt - dedup_comment_cnt

    cleaned_comments = []
    empty_comment_text_cnt = 0
    invalid_comment_time_cnt = 0

    for cid, row in comment_by_id.items():
        nid = str(row.get("note_id", "")).strip()
        raw_content = str(row.get("content", "")).strip()
        clean_content, c_emojis, _ = clean_xhs_text(raw_content)

        if not clean_content and not c_emojis:
            empty_comment_text_cnt += 1
            continue
        if not clean_content and c_emojis:
            clean_content = f"[表情:{','.join(c_emojis)}]"

        dt_create = parse_timestamp(row.get("create_time"))
        if dt_create is None:
            invalid_comment_time_cnt += 1
            continue

        parent_post = valid_post_map.get(nid)
        park_name = parent_post["park"] if parent_post else classify_park("", clean_content)
        like_num = parse_xhs_count(row.get("like_count"))
        sub_comment_num = parse_xhs_count(row.get("sub_comment_count"))
        parent_cid = str(row.get("parent_comment_id", "")).strip()
        comment_level = "二级回复" if (parent_cid and parent_cid not in ("0", "")) else "一级评论"

        sent_label, sent_score, pos_hits, neg_hits = analyze_sentiment(
            clean_content, emojis=c_emojis, is_post=False
        )
        dims = identify_all_v3_dimensions(clean_content)
        tokens = tokenize_chinese(clean_content)
        weighted_pain_score = round(math.log1p(like_num) * abs(sent_score), 3) if sent_label == "负面" else 0.0

        weekday_idx = dt_create.weekday()
        weekday_names = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
        if weekday_idx >= 5:
            day_type = "周末"
        elif weekday_idx in (1, 2, 3):
            day_type = "周中错峰(二-四)"
        else:
            day_type = "周一/周五衔接"

        cal_day_type = classify_calendar_day(dt_create)

        cleaned_comments.append({
            "comment_id": cid, "park": park_name, "note_id": nid,
            "note_title": parent_post["clean_title"] if parent_post else "",
            "source_keyword": parent_post["source_keyword"] if parent_post else "",
            "comment_level": comment_level, "parent_comment_id": parent_cid,
            "comment_time": dt_create.strftime("%Y-%m-%d %H:%M:%S"), "comment_date": dt_create.strftime("%Y-%m-%d"),
            "comment_month": dt_create.strftime("%Y-%m"), "comment_hour": dt_create.hour,
            "weekday": weekday_names[weekday_idx], "day_type": day_type, "calendar_day_type": cal_day_type,
            "nickname": str(row.get("nickname", "")).strip(),
            "creator_hash": str(row.get("creator_hash", "")).strip(),
            "raw_content": raw_content, "clean_content": clean_content, "text_length": len(clean_content),
            "extracted_emojis": ",".join(c_emojis), "like_num": like_num, "sub_comment_num": sub_comment_num,
            "sentiment": sent_label, "sentiment_score": sent_score, "weighted_pain_score": weighted_pain_score,
            "pos_keywords": ",".join(pos_hits), "neg_keywords": ",".join(neg_hits),
            "primary_persona": dims["primary_persona"],
            "is_cross_border": dims["is_cross_border"],
            "travel_origin_type": "跨城/跨境旅居客" if dims["is_cross_border"] else "本地/未提及异地",
            "previsit_pull_drivers": ",".join(dims["pulls"]),
            "previsit_frictions": ",".join(dims["frictions"]),
            "previsit_upgrades": ",".join(dims["upgrades"]),
            "inpark_aspects": ",".join(dims["inpark_aspects"]) if dims["inpark_aspects"] else "一般互动/其他",
            "attractions": ",".join(dims["entities"]),
            "consultation_topic": ",".join(dims["consultations"]),
            "dated_intent": dims["dated_intent"],
            "weather_exposure": dims["weather_exposure"],
            "_tokens": tokens, "_pulls_list": dims["pulls"],
            "_frictions_list": dims["frictions"], "_upgrades_list": dims["upgrades"],
            "_inpark_list": dims["inpark_aspects"] if dims["inpark_aspects"] else ["一般互动/其他"],
            "_is_question": dims["is_question"], "_consultations_list": dims["consultations"],
        })

    cleaned_comments.sort(key=lambda x: x["like_num"], reverse=True)
    n_posts = len(cleaned_posts)
    n_comments = len(cleaned_comments)

    # Step 3: 四模块统计计算
    # 3.1 模块一：客群画像
    persona_order = ["暴走式游玩", "打卡出片", "亲子家庭", "长辈同行", "泛大众类别"]
    persona_rows = []
    for seg_name in persona_order:
        ps = [p for p in cleaned_posts if p["primary_persona"] == seg_name]
        cs = [c for c in cleaned_comments if c["primary_persona"] == seg_name]
        pc, cc = max(len(ps), 1), max(len(cs), 1)
        p_nss = (sum(1 for p in ps if p["sentiment"] == "正面") - sum(1 for p in ps if p["sentiment"] == "负面")) / pc
        c_nss = (sum(1 for c in cs if c["sentiment"] == "正面") - sum(1 for c in cs if c["sentiment"] == "负面")) / cc
        cross_cnt = sum(p["is_cross_border"] for p in ps)
        mid_cnt = sum(1 for p in ps if p["day_type"] == "周中错峰(二-四)")
        mf_cnt = sum(1 for p in ps if p["day_type"] == "周一/周五衔接")
        wk_cnt = sum(1 for p in ps if p["day_type"] == "周末")
        persona_rows.append({
            "name": seg_name, "posts": len(ps), "cov": len(ps) / n_posts,
            "usb": sum(1 for p in ps if "北京" in p["park"]),
            "usj": sum(1 for p in ps if "日本" in p["park"]),
            "avg_inter": sum(p["interaction_total"] for p in ps) / pc,
            "avg_coll": sum(p["collected_num"] for p in ps) / pc,
            "comments": len(cs), "nss": p_nss, "comm_nss": c_nss,
            "cross_cnt": cross_cnt, "cross_share": cross_cnt / pc,
            "midweek_share": mid_cnt / pc, "monfri_share": mf_cnt / pc, "weekend_share": wk_cnt / pc,
            "desc": PERSONA_DESC_MAP[seg_name],
        })

    # 3.2 模块二：游前决策动因与转化
    def build_funnel_rows(spec_dict, post_key):
        rows_out = []
        for k_name in spec_dict:
            ps = [p for p in cleaned_posts if k_name in p[post_key]]
            cs = [c for c in cleaned_comments if k_name in c[post_key]]
            pc = max(len(ps), 1)
            p_nss = (sum(1 for p in ps if p["sentiment"] == "正面") - sum(1 for p in ps if p["sentiment"] == "负面")) / pc
            rows_out.append({
                "name": k_name, "posts": len(ps), "cov": len(ps) / n_posts,
                "avg_coll": sum(p["collected_num"] for p in ps) / pc,
                "high_coll_ratio": sum(p["is_high_collect_guide"] for p in ps) / pc,
                "comments": len(cs), "nss": p_nss,
            })
        return rows_out

    funnel_pull_rows = build_funnel_rows(PREVISIT_PULL_DRIVERS, "_pulls_list")
    funnel_friction_rows = build_funnel_rows(PREVISIT_FRICTIONS, "_frictions_list")
    funnel_upgrade_rows = build_funnel_rows(PREVISIT_UPGRADES, "_upgrades_list")

    total_q_comments = sum(1 for c in cleaned_comments if c["_is_question"])
    consult_rows = []
    for topic in CONSULTATION_TOPICS:
        qs = [c for c in cleaned_comments if topic in c["_consultations_list"]]
        consult_rows.append({
            "topic": topic, "cnt": len(qs), "share": len(qs) / max(total_q_comments, 1),
            "usb": sum(1 for c in qs if "北京" in c["park"]),
            "usj": sum(1 for c in qs if "日本" in c["park"]),
            "likes": sum(c["like_num"] for c in qs),
        })
    consult_rows.sort(key=lambda x: x["cnt"], reverse=True)

    dated_intent_counts = Counter(c["dated_intent"] for c in cleaned_comments)
    post_dated_counts = Counter(p["dated_intent"] for p in cleaned_posts)
    dated_intent_total = dated_intent_counts["近期确定出行"] + post_dated_counts["近期确定出行"]

    # 3.3 模块三：园内体验与情绪落差 (5大维度)
    inpark_rows = []
    for asp in INPARK_ASPECTS:
        ps = [p for p in cleaned_posts if asp in p["_inpark_list"]]
        cs = [c for c in cleaned_comments if asp in c["_inpark_list"]]
        pc, cc = max(len(ps), 1), max(len(cs), 1)
        p_pos = sum(1 for p in ps if p["sentiment"] == "正面")
        p_neu = sum(1 for p in ps if p["sentiment"] == "中性")
        p_neg = sum(1 for p in ps if p["sentiment"] == "负面")
        c_pos = sum(1 for c in cs if c["sentiment"] == "正面")
        c_neu = sum(1 for c in cs if c["sentiment"] == "中性")
        c_neg = sum(1 for c in cs if c["sentiment"] == "负面")
        p_pos_r, p_neu_r, p_neg_r = p_pos / pc, p_neu / pc, p_neg / pc
        c_pos_r, c_neu_r, c_neg_r = c_pos / cc, c_neu / cc, c_neg / cc
        post_star = 5.0 * p_pos_r + 3.0 * p_neu_r + 1.0 * p_neg_r
        comm_star = 5.0 * c_pos_r + 3.0 * c_neu_r + 1.0 * c_neg_r
        post_score_pct = post_star / 5.0
        comm_score_pct = comm_star / 5.0
        comm_neg_likes = sum(c["like_num"] for c in cs if c["sentiment"] == "负面")
        p_nss = p_pos_r - p_neg_r
        c_nss = c_pos_r - c_neg_r
        comm_pain = sum(math.log1p(c["like_num"]) for c in cs if c["sentiment"] == "负面")
        post_pain = sum(math.log1p(p["liked_num"]) for p in ps if p["sentiment"] == "负面")

        vcands = ASPECT_VOICE_CANDIDATES.get(asp, {"pos": [], "neg": []})
        p_vc, n_vc = Counter(), Counter()
        for p in ps:
            txt = p["full_clean_text"].lower()
            for kw in vcands["pos"]:
                if kw in txt: p_vc[kw] += 1
            for kw in vcands["neg"]:
                if kw in txt: n_vc[kw] += 1
        for c in cs:
            txt = c["clean_content"].lower()
            for kw in vcands["pos"]:
                if kw in txt: p_vc[kw] += 1
            for kw in vcands["neg"]:
                if kw in txt: n_vc[kw] += 1

        inpark_rows.append({
            "aspect": asp, "posts": len(ps), "post_cov": len(ps) / n_posts,
            "comments": len(cs), "comm_cov": len(cs) / n_comments,
            "post_pos_rate": p_pos_r, "post_neu_rate": p_neu_r, "post_neg_rate": p_neg_r,
            "comm_pos_rate": c_pos_r, "comm_neu_rate": c_neu_r, "comm_neg_rate": c_neg_r,
            "post_star": post_star, "comm_star": comm_star, "star_drop": post_star - comm_star,
            "post_score_pct": post_score_pct, "comm_score_pct": comm_score_pct,
            "score_drop_pct": post_score_pct - comm_score_pct,
            "comm_neg_cnt": c_neg, "comm_neg_likes": comm_neg_likes,
            "pos_voice": [k for k, _ in p_vc.most_common(2)],
            "neg_voice": [k for k, _ in n_vc.most_common(2)],
            "post_nss": p_nss, "comm_nss": c_nss, "delta_nss": p_nss - c_nss,
            "comm_neg_rate": c_neg_r,
            "comm_pain": round(comm_pain, 1), "post_pain": round(post_pain, 1),
            "pain_index": round(comm_pain + 0.5 * post_pain, 1),
        })

    # 3.4 模块四：日期日历类型统计 + 香港天文台未来一周天气
    cal_types_order = [
        "公共节假日", "秋假窗口(10月下旬-11月)", "暑期假期(7-8月)",
        "大陆调休补班日", "常规周末", "常规工作日"
    ]
    calendar_rows = []
    for ctype in cal_types_order:
        ps = [p for p in cleaned_posts if p["calendar_day_type"] == ctype]
        cs = [c for c in cleaned_comments if c["calendar_day_type"] == ctype]
        pc = max(len(ps), 1)
        p_nss = (sum(1 for p in ps if p["sentiment"] == "正面") - sum(1 for p in ps if p["sentiment"] == "负面")) / pc
        calendar_rows.append({
            "type": ctype, "posts": len(ps), "cov": len(ps) / n_posts,
            "comments": len(cs), "avg_inter": sum(p["interaction_total"] for p in ps) / pc,
            "avg_coll": sum(p["collected_num"] for p in ps) / pc, "nss": p_nss,
        })

    nov_day_counts = Counter(p["publish_date"] for p in cleaned_posts if p["publish_month"] == "2026-11")
    hko_7day = fetch_hko_7day_forecast(ref_date=datetime.date(2026, 11, 19))

    # 50-sample validation set
    def stratified_sample(items, quotas, total_target, source_type):
        by_label = defaultdict(list)
        for it in items:
            by_label[it["sentiment"]].append(it)
        selected, selected_ids = [], set()
        id_key = "note_id" if source_type == "帖文" else "comment_id"
        for label, q in quotas.items():
            pool = by_label[label]
            for s in random.sample(pool, min(len(pool), q)):
                selected.append(s)
                selected_ids.add(s[id_key])
        if len(selected) < total_target:
            rem = [it for it in items if it[id_key] not in selected_ids]
            selected.extend(random.sample(rem, min(len(rem), total_target - len(selected))))
        return selected

    sampled_posts = stratified_sample(cleaned_posts, {"正面": 8, "中性": 6, "负面": 6}, 20, "帖文")
    sampled_comments = stratified_sample(cleaned_comments, {"正面": 10, "中性": 10, "负面": 10}, 30, "评论")

    validation_rows = []
    s_idx = 1
    for p in sampled_posts:
        validation_rows.append({
            "sample_no": s_idx, "data_type": "帖文(Post)", "park": p["park"], "record_id": p["note_id"],
            "publish_time": p["publish_time"], "calendar_day_type": p["calendar_day_type"], "source_keyword": p["source_keyword"],
            "raw_text": f"【标题】{p['raw_title']} 【正文】{p['raw_desc'][:220]}",
            "clean_text": p["full_clean_text"][:250],
            "primary_persona": p["primary_persona"], "travel_origin_type": p["travel_origin_type"],
            "inpark_aspects": p["inpark_aspects"], "auto_sentiment": p["sentiment"],
            "sentiment_score": p["sentiment_score"], "matched_pos_clues": p["pos_keywords"],
            "matched_neg_clues": p["neg_keywords"], "manual_sentiment_label": "", "is_consistent": "", "reviewer_notes": "",
        })
        s_idx += 1
    for c in sampled_comments:
        validation_rows.append({
            "sample_no": s_idx, "data_type": "评论(Comment)", "park": c["park"], "record_id": c["comment_id"],
            "publish_time": c["comment_time"], "calendar_day_type": c["calendar_day_type"], "source_keyword": c["source_keyword"],
            "raw_text": c["raw_content"], "clean_text": c["clean_content"],
            "primary_persona": c["primary_persona"], "travel_origin_type": c["travel_origin_type"],
            "inpark_aspects": c["inpark_aspects"], "auto_sentiment": c["sentiment"],
            "sentiment_score": c["sentiment_score"], "matched_pos_clues": c["pos_keywords"],
            "matched_neg_clues": c["neg_keywords"], "manual_sentiment_label": "", "is_consistent": "", "reviewer_notes": "",
        })
        s_idx += 1

    # Step 4: Write CSVs
    cleaned_posts_csv = os.path.join(OUTPUT_DIR, "cleaned_universal_posts.csv")
    cleaned_comments_csv = os.path.join(OUTPUT_DIR, "cleaned_universal_comments.csv")
    validation_sample_csv = os.path.join(OUTPUT_DIR, "sentiment_validation_sample_50.csv")
    sample_html_path = os.path.join(OUTPUT_DIR, "dashboard_schemeA_sample.html")
    sample_png_path = os.path.join(OUTPUT_DIR, "dashboard_schemeA_sample.png")
    sample_yue_html_path = os.path.join(OUTPUT_DIR, "dashboard_schemeA_sample_cantonese.html")
    sample_yue_png_path = os.path.join(OUTPUT_DIR, "dashboard_schemeA_sample_cantonese.png")
    report_md_path = os.path.join(OUTPUT_DIR, "universal_studios_xhs_analysis_report.md")

    post_export_fields = [
        "note_id", "park", "type", "source_keyword", "all_keywords", "keyword_hit_count",
        "publish_time", "publish_date", "publish_month", "publish_hour", "weekday", "day_type", "calendar_day_type",
        "update_time", "nickname", "creator_hash", "clean_title", "clean_desc", "text_length",
        "tag_list", "extracted_emojis", "liked_num", "collected_num", "comment_num", "share_num",
        "interaction_total", "collect_like_ratio", "comment_like_ratio", "is_high_collect_guide",
        "sentiment", "sentiment_score", "weighted_pain_score", "pos_keywords", "neg_keywords",
        "primary_persona", "is_cross_border", "travel_origin_type", "persona_score_trace",
        "previsit_pull_drivers", "previsit_frictions", "previsit_upgrades", "inpark_aspects",
        "attractions", "dated_intent", "weather_exposure", "note_url"
    ]

    comment_export_fields = [
        "comment_id", "park", "note_id", "note_title", "source_keyword", "comment_level",
        "parent_comment_id", "comment_time", "comment_date", "comment_month",
        "comment_hour", "weekday", "day_type", "calendar_day_type", "nickname", "creator_hash",
        "clean_content", "text_length", "extracted_emojis", "like_num", "sub_comment_num",
        "sentiment", "sentiment_score", "weighted_pain_score", "pos_keywords", "neg_keywords",
        "primary_persona", "is_cross_border", "travel_origin_type",
        "previsit_pull_drivers", "previsit_frictions", "previsit_upgrades", "inpark_aspects",
        "attractions", "consultation_topic", "dated_intent", "weather_exposure"
    ]

    validation_export_fields = [
        "sample_no", "data_type", "park", "record_id", "publish_time", "calendar_day_type", "source_keyword",
        "raw_text", "clean_text", "primary_persona", "travel_origin_type", "inpark_aspects",
        "auto_sentiment", "sentiment_score", "matched_pos_clues", "matched_neg_clues",
        "manual_sentiment_label", "is_consistent", "reviewer_notes"
    ]

    with open(cleaned_posts_csv, "w", encoding="utf-8-sig", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=post_export_fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(cleaned_posts)

    with open(cleaned_comments_csv, "w", encoding="utf-8-sig", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=comment_export_fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(cleaned_comments)

    with open(validation_sample_csv, "w", encoding="utf-8-sig", newline="") as fp:
        w = csv.DictWriter(fp, fieldnames=validation_export_fields)
        w.writeheader()
        w.writerows(validation_rows)

    # Step 5: Generate Sample PNG (简体中文 + 香港粤语繁体双版本)
    sp_row = next(r for r in persona_rows if r["name"] == "暴走式游玩")
    fam_row = next(r for r in persona_rows if r["name"] == "亲子家庭")
    autumn_row = next(r for r in calendar_rows if "秋假" in r["type"])
    cross_posts_total = sum(p["is_cross_border"] for p in cleaned_posts)
    min_score_row = min(inpark_rows, key=lambda r: r["comm_score_pct"])
    max_neg_row = max(inpark_rows, key=lambda r: r["comm_neg_cnt"])

    summary_kpis = {
        "n_posts": n_posts, "n_comments": n_comments,
        "sp_posts": sp_row["posts"], "sp_cov": sp_row["cov"],
        "family_cross_pct": fam_row["cross_share"] * 100,
        "cross_posts": cross_posts_total, "cross_cov": cross_posts_total / n_posts,
        "autumn_posts": autumn_row["posts"], "autumn_cov": autumn_row["cov"], "autumn_comms": autumn_row["comments"],
        "total_questions": total_q_comments, "q_rate": total_q_comments / n_comments,
        "dated_intent_total": dated_intent_total,
        "min_score_val": min_score_row["comm_score_pct"],
        "min_score_drop": min_score_row["score_drop_pct"],
        "min_score_name": min_score_row["aspect"],
        "max_neg_cnt": max_neg_row["comm_neg_cnt"], "max_neg_likes": max_neg_row["comm_neg_likes"],
        "max_neg_name": max_neg_row["aspect"],
    }

    for out_html, out_png, lang_code in (
        (sample_html_path, sample_png_path, "zh-CN"),
        (sample_yue_html_path, sample_yue_png_path, "yue-HK"),
    ):
        generate_scheme_a_sample_visual(
            html_path=out_html, png_path=out_png,
            summary_kpis=summary_kpis, persona_rows=persona_rows,
            funnel_pull_rows=funnel_pull_rows,
            funnel_friction_rows=funnel_friction_rows,
            funnel_upgrade_rows=funnel_upgrade_rows,
            consult_rows=consult_rows, inpark_rows=inpark_rows,
            calendar_rows=calendar_rows, nov_day_counts=nov_day_counts,
            hko_7day=hko_7day, lang=lang_code,
        )

    # Step 5B: Build Updated Excel Dashboard & Dataset Workbooks
    dashboard_xlsx_path = os.path.join(OUTPUT_DIR, "universal_studios_analytics_dashboard.xlsx")
    dataset_xlsx_path = os.path.join(OUTPUT_DIR, "cleaned_universal_dataset.xlsx")
    from build_v3_excel_dashboard import build_v3_excel_workbooks
    audit_info = {
        "raw_posts": total_raw_posts,
        "dup_posts": dup_post_removed,
        "drop_posts": missing_post_id_cnt + empty_post_text_cnt + invalid_post_time_cnt,
        "raw_comments": total_raw_comments,
        "dup_comments": dup_comment_removed,
        "drop_comments": missing_comment_id_cnt + empty_comment_text_cnt + invalid_comment_time_cnt,
    }
    build_v3_excel_workbooks(
        dashboard_xlsx_path=dashboard_xlsx_path,
        dataset_xlsx_path=dataset_xlsx_path,
        audit_info=audit_info,
        summary_kpis=summary_kpis,
        persona_rows=persona_rows,
        persona_desc_map=PERSONA_DESC_MAP,
        funnel_pull_rows=funnel_pull_rows,
        funnel_friction_rows=funnel_friction_rows,
        funnel_upgrade_rows=funnel_upgrade_rows,
        consult_rows=consult_rows,
        inpark_rows=inpark_rows,
        calendar_rows=calendar_rows,
        nov_day_counts=nov_day_counts,
        hko_7day=hko_7day,
        cleaned_posts=cleaned_posts,
        post_export_fields=post_export_fields,
        cleaned_comments=cleaned_comments,
        comment_export_fields=comment_export_fields,
        validation_rows=validation_rows,
        validation_export_fields=validation_export_fields,
        sample_png_path=sample_png_path,
        sample_yue_png_path=sample_yue_png_path,
    )

    # Step 6: Update Markdown Report
    identified_posts = sum(r["posts"] for r in persona_rows if "泛大众" not in r["name"])
    md_lines = [
        "# 环球影城（Universal Studios）小红书舆情四模块标准分析报告 (v3.0)",
        f"> **样本规模**：有效帖文 **$N_{{\\text{{post}}}} = {n_posts}$** 篇，有效评论 **$N_{{\\text{{comment}}}} = {n_comments:,}$** 条 | **可视化 Sample 图**：`{sample_png_path}` / **粤语版**：`{sample_yue_png_path}`",
        "",
        "---",
        "",
        "## 一、 客群画像（正交双轴 MECE 客群 × 跨城旅居属性 × 三段式星期耦合）",
        "",
        f"### 1.1 四大互斥主客群分布（已识别特定客群 `{identified_posts}` 篇占 `{identified_posts*100/n_posts:.1f}%`，泛大众兜底 `{n_posts-identified_posts}` 篇，合计 **100.0%**）",
        "",
        "| 互斥主客群 (`primary_persona`) | 帖文数 (全量占比) | 占已识别客群比 | 北环 / 阪环 | 跨城/跨境旅居占比 | 篇均收藏 | 帖文 NSS | 二-四错峰 | 一/五衔接 | 周末(六-日) |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in persona_rows:
        id_share = f"{r['posts']*100/identified_posts:.1f}%" if "泛大众" not in r["name"] else "—"
        md_lines.append(
            f"| **{r['name']}** | {r['posts']} ({r['cov']*100:.1f}%) | {id_share} | {r['usb']} / {r['usj']} | **{r['cross_share']*100:.1f}%** ({r['cross_cnt']}篇) | {r['avg_coll']:,.1f} | `{r['nss']*100:+.1f}%` | {r['midweek_share']*100:.1f}% | {r['monfri_share']*100:.1f}% | {r['weekend_share']*100:.1f}% |"
        )

    md_lines.extend([
        "",
        "---",
        "",
        "## 二、 游前决策动因与转化（1.入园拉力 / 2.劝退阻滞 / 3.消费升级）",
        "",
        "| 决策维度 | 具体决策因子 | 帖文提及 (覆盖率) | 篇均收藏 | 评论提及 | 帖文 NSS |",
        "| :---: | :--- | :---: | :---: | :---: | :---: |",
    ])
    for r in funnel_pull_rows:
        md_lines.append(f"| **1. 入园拉力** | **{r['name']}** | {r['posts']} ({r['cov']*100:.1f}%) | {r['avg_coll']:,.1f} | {r['comments']} | `{r['nss']*100:+.1f}%` |")
    for r in funnel_friction_rows:
        md_lines.append(f"| **2. 劝退阻滞** | **{r['name']}** | {r['posts']} ({r['cov']*100:.1f}%) | {r['avg_coll']:,.1f} | {r['comments']} | `{r['nss']*100:+.1f}%` |")
    for r in funnel_upgrade_rows:
        md_lines.append(f"| **3. 消费升级** | **{r['name']}** | {r['posts']} ({r['cov']*100:.1f}%) | {r['avg_coll']:,.1f} | {r['comments']} | `{r['nss']*100:+.1f}%` |")

    md_lines.extend([
        "",
        "---",
        "",
        "## 三、 园内体验与情绪落差（5大体验维度 × 好中差分布 × 体验得分 × 原声痛点）",
        "",
        "| 园内体验维度 | 帖文提及 / 好中差比例 | 评论提及 / 好中差比例 | 体验得分 (`预期→实测`, 满分100) | 差评数与点赞共鸣 | 高频正负原声 |",
        "| :--- | :---: | :---: | :---: | :---: | :--- |",
    ])
    for r in inpark_rows:
        pv_s = "/".join(r["pos_voice"]) if r["pos_voice"] else "—"
        nv_s = "/".join(r["neg_voice"]) if r["neg_voice"] else "—"
        md_lines.append(
            f"| **{r['aspect']}** | {r['posts']} ({r['post_pos_rate']*100:.0f}%好/{r['post_neu_rate']*100:.0f}%中/{r['post_neg_rate']*100:.0f}%差) | {r['comments']} ({r['comm_pos_rate']*100:.0f}%好/{r['comm_neu_rate']*100:.0f}%中/{r['comm_neg_rate']*100:.0f}%差) | `{r['post_score_pct']*100:.1f} → {r['comm_score_pct']*100:.1f}` (`↓{r['score_drop_pct']*100:.1f}`) | **{r['comm_neg_cnt']}**条 ({r['comm_neg_likes']:,}赞) | 赞:`{pv_s}` / 槽:`{nv_s}` |"
        )

    md_lines.extend([
        "",
        "---",
        "",
        "## 四、 日期与天气（日历假期筛选 × 香港天文台 HKO 未来7日天气融合）",
        "",
        "### 4.1 日历假期类型分布（含公共节假日 / 秋假[10月下旬-11月] / 暑期 / 大陆调休补班日）",
        "",
        "| 日历类型 (`calendar_day_type`) | 帖文数 (占比) | 关联评论数 | 篇均总互动 | 篇均收藏 | 帖文 NSS |",
        "| :--- | :---: | :---: | :---: | :---: | :---: |",
    ])
    for cr in calendar_rows:
        md_lines.append(
            f"| **{cr['type']}** | {cr['posts']} ({cr['cov']*100:.1f}%) | {cr['comments']:,} | {cr['avg_inter']:,.1f} | {cr['avg_coll']:,.1f} | `{cr['nss']*100:+.1f}%` |"
        )

    md_lines.extend([
        "",
        f"### 4.2 香港天文台 (HKO) 未来一周（7天）天气接入状态：`{hko_7day['source']}`",
        "* 仅提取 `weatherForecast[:7]`（未来 7 天），联网运行脚本即可实时填充温度区间、降雨概率（PSR）与海洋公园室内导流预警。",
    ])

    with open(report_md_path, "w", encoding="utf-8") as fp:
        fp.write("\n".join(md_lines) + "\n")

    # Step 7: 终端汇总打印
    print("=" * 94)
    print("【v3.0 四模块架构升级完成 - 汇总输出】")
    print("=" * 94)
    print("\n1. [模块一: 四大互斥主客群(100%) | 跨城占比 | 三段式星期]")
    for r in persona_rows:
        print(f"  - {r['name']:<14}: {r['posts']:>3}篇 ({r['cov']*100:>4.1f}%) | 跨城={r['cross_share']*100:>4.1f}% | 二-四 {r['midweek_share']*100:>4.1f}% + 一/五 {r['monfri_share']*100:>4.1f}% + 末 {r['weekend_share']*100:>4.1f}%")

    print("\n2. [模块二: 游前决策动因与转化]")
    for r in funnel_pull_rows + funnel_friction_rows + funnel_upgrade_rows:
        print(f"  - {r['name']:<32}: {r['posts']:>3}篇 ({r['cov']*100:>4.1f}%) | 篇均收藏 {r['avg_coll']:>6.1f} | 评论 {r['comments']:>3}条")

    print("\n3. [模块三: 园内体验与情绪落差 (5大维度 - 好中差与百分制体验得分)]")
    for r in inpark_rows:
        pv_s = "/".join(r["pos_voice"])
        nv_s = "/".join(r["neg_voice"])
        print(f"  - {r['aspect']:<18}: 帖({r['posts']})好{r['post_pos_rate']*100:.1f}%/差{r['post_neg_rate']*100:.1f}% -> 评({r['comments']})好{r['comm_pos_rate']*100:.1f}%/中{r['comm_neu_rate']*100:.1f}%/差{r['comm_neg_rate']*100:.1f}% | 得分:{r['post_score_pct']*100:.1f}→{r['comm_score_pct']*100:.1f} (↓{r['score_drop_pct']*100:.1f}) | {r['comm_neg_cnt']}差评/{r['comm_neg_likes']}赞 | 赞:{pv_s} 槽:{nv_s}")

    print("\n4. [模块四: 日历假期分布 & HKO 未来7日天气状态]")
    for cr in calendar_rows:
        print(f"  - {cr['type']:<20}: 帖 {cr['posts']:>3} ({cr['cov']*100:>4.1f}%) | 评 {cr['comments']:>4}条 | 篇均互动 {cr['avg_inter']:>7.1f} | NSS {cr['nss']*100:+.1f}%")
    print(f"  - HKO 未来7日接口状态: {hko_7day['status']} ({hko_7day['source']})")

    print("\n5. [产物路径]")
    print(f"  - Excel 动态看板:      {dashboard_xlsx_path}")
    print(f"  - Excel 完整数据集:    {dataset_xlsx_path}")
    print(f"  - Sample 预览图 (简体): {sample_png_path}")
    print(f"  - Sample 预览图 (粤语): {sample_yue_png_path}")
    print(f"  - 清洗后帖文 CSV:      {cleaned_posts_csv}")
    print(f"  - 清洗后评论 CSV:      {cleaned_comments_csv}")
    print(f"  - 完整分析报告 MD:     {report_md_path}")
    print("=" * 94)


if __name__ == "__main__":
    main()
