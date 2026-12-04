#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Prepare unified 4-park Xiaohongshu input dataset (1,976 posts + 18,253 comments = 20,229 records)
for Module 3 LLM sentiment scoring.
"""
import csv
import json
import os
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "m3_sentiment_pipeline")
os.makedirs(OUT_DIR, exist_ok=True)


def parse_num(val):
    if val is None:
        return 0
    s = str(val).strip().replace(",", "").replace(" ", "")
    if not s or s.lower() in ("nan", "none", "-", "null"):
        return 0
    mult = 1.0
    if s.endswith("万") or s.lower().endswith("w"):
        mult = 10000.0
        s = s[:-1]
    elif s.endswith("千") or s.lower().endswith("k"):
        mult = 1000.0
        s = s[:-1]
    elif s.endswith("亿"):
        mult = 100000000.0
        s = s[:-1]
    s = s.replace("+", "")
    try:
        return max(0, int(round(float(s) * mult)))
    except ValueError:
        return 0


def main():
    specs = [
        ("op", "香港海洋公园", "post", "ocean_park/cleaned_oceanpark_posts.csv"),
        ("op", "香港海洋公园", "comment", "ocean_park/cleaned_oceanpark_comments.csv"),
        ("hkdl", "迪士尼", "post", "disneyland_hk/data/hkdl_posts.csv"),
        ("hkdl", "迪士尼", "comment", "disneyland_hk/data/hkdl_comments.csv"),
        ("us", "环球影城", "post", "universal_studios/output/cleaned_universal_posts.csv"),
        ("us", "环球影城", "comment", "universal_studios/output/cleaned_universal_comments.csv"),
        ("cl", "长隆", "post", "chimelong/cleaned_chimelong_posts.csv"),
        ("cl", "长隆", "comment", "chimelong/cleaned_chimelong_comments.csv"),
    ]

    records = []
    seen_ids = set()
    stats = Counter()

    for pk, park_cn, rtype, rel_path in specs:
        abs_path = os.path.join(ROOT, rel_path)
        with open(abs_path, "r", encoding="utf-8-sig", errors="replace") as fp:
            reader = csv.DictReader(fp)
            for idx, r in enumerate(reader):
                if pk == "op":
                    raw_id = (r.get("id") or r.get("note_id") or f"{idx}").strip()
                    note_id = (r.get("note_id") or raw_id).strip()
                    text = (r.get("text") or "").strip()
                    likes = parse_num(r.get("likes"))
                    collects = parse_num(r.get("collects")) if rtype == "post" else 0
                    pub_date = (r.get("date") or "").strip()
                    old_sent = (r.get("sentiment") or "").strip()
                    old_aspect = (r.get("dimensions") or "").strip()
                elif pk in ("hkdl", "us"):
                    if rtype == "post":
                        raw_id = (r.get("note_id") or f"{idx}").strip()
                        note_id = raw_id
                        t1 = (r.get("clean_title") or "").strip()
                        t2 = (r.get("clean_desc") or "").strip()
                        em = (r.get("extracted_emojis") or "").strip()
                        text = f"{t1}\n{t2}".strip() if (t1 and t2) else (t1 or t2)
                        if em and not text:
                            text = f"[表情:{em}]"
                        likes = parse_num(r.get("liked_num"))
                        collects = parse_num(r.get("collected_num"))
                        pub_date = (r.get("publish_date") or "").strip()
                    else:
                        raw_id = (r.get("comment_id") or f"{idx}").strip()
                        note_id = (r.get("note_id") or "").strip()
                        text = (r.get("clean_content") or "").strip()
                        em = (r.get("extracted_emojis") or "").strip()
                        if em and not text:
                            text = f"[表情:{em}]"
                        elif em and len(text) <= 8:
                            text = f"{text} [{em}]"
                        likes = parse_num(r.get("like_num"))
                        collects = 0
                        pub_date = (r.get("comment_date") or "").strip()
                    old_sent = (r.get("sentiment") or "").strip()
                    old_aspect = (r.get("inpark_aspects") or "").strip()
                else:  # cl
                    if rtype == "post":
                        raw_id = (r.get("note_id") or f"{idx}").strip()
                        note_id = raw_id
                        t1 = (r.get("title_clean") or "").strip()
                        t2 = (r.get("desc_clean") or "").strip()
                        em = (r.get("emojis") or "").strip()
                        text = f"{t1}\n{t2}".strip() if (t1 and t2) else (t1 or t2)
                        if em and not text:
                            text = f"[表情:{em}]"
                        likes = parse_num(r.get("liked_count"))
                        collects = parse_num(r.get("collected_count"))
                        pub_date = (r.get("publish_date") or "").strip()
                    else:
                        raw_id = (r.get("comment_id") or f"{idx}").strip()
                        note_id = (r.get("note_id") or "").strip()
                        text = (r.get("content_clean") or "").strip()
                        em = (r.get("emojis") or "").strip()
                        if em and not text:
                            text = f"[表情:{em}]"
                        elif em and len(text) <= 8:
                            text = f"{text} [{em}]"
                        likes = parse_num(r.get("like_count"))
                        collects = 0
                        pub_date = (r.get("create_date") or "").strip()
                    old_sent = (r.get("sentiment_label") or "").strip()
                    old_aspect = ""

                uid = f"{pk}_{'p' if rtype == 'post' else 'c'}_{raw_id}"
                if uid in seen_ids:
                    uid = f"{uid}_{idx}"
                seen_ids.add(uid)

                rec = {
                    "id": uid,
                    "raw_id": raw_id,
                    "note_id": note_id,
                    "park_key": pk,
                    "source_park": park_cn,
                    "record_type": rtype,
                    "text": text,
                    "like_count": likes,
                    "collect_count": collects,
                    "date": pub_date,
                    "old_sentiment": old_sent,
                    "old_aspect": old_aspect,
                }
                records.append(rec)
                stats[(pk, rtype)] += 1

    out_jsonl = os.path.join(OUT_DIR, "all_records_input.jsonl")
    with open(out_jsonl, "w", encoding="utf-8") as fp:
        for rec in records:
            fp.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"Wrote {len(records)} total records to {out_jsonl}")
    for (pk, rtype), cnt in sorted(stats.items()):
        sub = [r for r in records if r["park_key"] == pk and r["record_type"] == rtype]
        empty_cnt = sum(1 for r in sub if not r["text"])
        max_l = max(r["like_count"] for r in sub)
        max_c = max(r["collect_count"] for r in sub)
        print(f"  {pk:4s} {rtype:7s}: {cnt:5d} rows | empty={empty_cnt} | max_like={max_l} | max_collect={max_c}")


if __name__ == "__main__":
    main()
