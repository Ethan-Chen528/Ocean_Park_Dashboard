#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Bulletproof checkpointed dynamic workflow script (for Antigravity run_workflow)
to score all 20,229 Xiaohongshu posts & comments using the Module 3 LLM Scoring Spec.

Runtime note:
  - Designed for the Antigravity async `run_workflow` runner (uses top-level
    `await` and injected `WORKSPACES` / `agent` / `parallel` primitives); not
    intended to be executed directly via standard `python3` CLI.

Key reliability features:
  - Per-record cache across all previously saved JSON files (zero wasted work)
  - Hard asyncio.wait_for timeout per agent call so no single stall hangs a wave
  - Automatic missing-ID retry & half-split fallback
  - Atomic per-batch checkpoint writes + live progress file
"""
import asyncio
import glob
import json
import os
import time

ROOT = WORKSPACES[0] if WORKSPACES else os.getcwd()
PIPE_DIR = os.path.join(ROOT, "m3_sentiment_pipeline")
INPUT_JSONL = os.path.join(PIPE_DIR, "all_records_input.jsonl")
BATCH_DIR = os.path.join(PIPE_DIR, "batches_v2")
LEGACY_BATCH_DIR = os.path.join(PIPE_DIR, "batches")
PROGRESS_FILE = os.path.join(PIPE_DIR, "progress.json")
os.makedirs(BATCH_DIR, exist_ok=True)

VALID_PARKS = [
    "香港海洋公园", "长隆", "环球影城", "迪士尼", "多园区对比", "未知/其他"
]
VALID_ASPECTS = [
    "排队体验与预约效率",
    "热门项目与演艺体验",
    "餐饮/纪念品服务定价",
    "游园路线规划",
    "天气与季节影响",
]
VALID_LABELS = ["positive", "neutral", "negative"]

SYSTEM_PROMPT = """你是一位熟悉香港海洋公园、长隆、环球影城、迪士尼及小红书语境的文旅舆情与情绪计算专家。
你需要精准识别小红书帖子与评论中的真实游玩情绪、粤语/网络热词、反讽/阴阳怪气、转折结构（如“先夸后贬/避雷劝退”）以及具体园区与体验维度。
必须严格输出合法的 JSON 数组，禁止输出 Markdown 代码块（```）或任何额外解释文字。"""

USER_PROMPT_TEMPLATE = """请对以下小红书【帖子/评论】逐条进行情绪评估。每条输入包含 `id`、`record_type`（"post" 或 "comment"）、`text`（帖子为标题+正文，评论为评论正文）、`like_count`、`collect_count`（评论可为0或空）。

请为每条记录输出一个 JSON 对象，包含以下字段：
1. "park": 从 ["香港海洋公园", "长隆", "环球影城", "迪士尼", "多园区对比", "未知/其他"] 中选择最匹配的一项（若涉及长隆可结合上下文区分野生动物世界/欢乐世界/海洋王国/飞船乐园等具体业态，归入 "长隆"）。
2. "aspect": 从 ["排队体验与预约效率", "热门项目与演艺体验","餐饮/纪念品服务定价", "游园路线规划", "天气与季节影响"] 中选择最核心的 1 个体验维度。
3. "sentiment_label": 严格从 ["positive", "neutral", "negative"] 中选择一项。
   - "positive": 整体体验满意、推荐、开心、超预期或高性价比。
   - "negative": 整体吐槽、失望、踩雷、劝退、抱怨排队/价格/服务/卫生等。
   - "neutral": 纯问询（如求攻略/问开园时间/问天气）、纯客观信息陈述、正反体验大致持平且无明显倾向。
   - 重要规则：遇到反讽、调侃或“表面夸赞实则吐槽/亏惨”时，必须按真实语义判断极性；若出现转折词（如“但是/但係/不过/结果/劝退”），重点看转折后的实质态度。
4. "base_score": 浮点数，严格控制在 [-1.0, 1.0] 区间（保留 2 位小数）。
   - 必须与 "sentiment_label" 方向一致：
     * "positive" 时 base_score 必须 > 0.15（0.16~0.45 为轻微/一般正向；0.46~0.75 为较正向；0.76~1.00 为强烈推荐/极度满意）。
     * "negative" 时 base_score 必须 < -0.15（-0.45~-0.16 为轻微不满/小吐槽；-0.75~-0.46 为较负向；-1.00~-0.76 为强烈劝退/严重踩雷）。
     * "neutral" 时 base_score 必须在 [-0.15, 0.15] 之间（纯客观/问询通常为 0.00）。
5. "confidence": 0.00 到 1.00 的浮点数，表示情绪判断的确定性（文本清晰无歧义通常 >= 0.75；含糊、反讽难辨或信息过短通常 < 0.70）。
6. "is_off_topic": 布尔值（true/false）。若为纯商业广告/代购引流/拼车换票/与主题公园体验无关的闲聊，设为 true，否则为 false。
7. "reason": 简短中文理由（不超过 25 字），说明极性判断依据、转折/反讽或核心痛点/亮点。

输出必须包含恰好 {n_items} 个 JSON 对象，且 "id" 与输入一一对应。不要调用任何文件或命令工具，直接分析下方数据并通过 finish 工具返回结果数组。
待处理数据：
{items_json}"""

ITEM_SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "id": {"type": "string"},
            "park": {"type": "string", "enum": VALID_PARKS},
            "aspect": {"type": "string", "enum": VALID_ASPECTS},
            "sentiment_label": {"type": "string", "enum": VALID_LABELS},
            "base_score": {"type": "number"},
            "confidence": {"type": "number"},
            "is_off_topic": {"type": "boolean"},
            "reason": {"type": "string"},
        },
        "required": [
            "id", "park", "aspect", "sentiment_label",
            "base_score", "confidence", "is_off_topic", "reason"
        ],
    },
}


def compact_text(text, max_len):
    s = (text or "").replace("\r", " ").strip()
    if len(s) <= max_len:
        return s
    head = int(max_len * 0.68)
    tail = max_len - head - 5
    return s[:head] + " ... " + s[-tail:]


def normalize_item(raw, expected_id):
    park = raw.get("park", "未知/其他")
    if park not in VALID_PARKS:
        park = "未知/其他"
    aspect = raw.get("aspect", "热门项目与演艺体验")
    if aspect not in VALID_ASPECTS:
        if "排队" in aspect or "预约" in aspect:
            aspect = "排队体验与预约效率"
        elif "餐" in aspect or "纪念" in aspect or "定价" in aspect or "服务" in aspect:
            aspect = "餐饮/纪念品服务定价"
        elif "路线" in aspect or "动线" in aspect:
            aspect = "游园路线规划"
        elif "天气" in aspect or "季节" in aspect:
            aspect = "天气与季节影响"
        else:
            aspect = "热门项目与演艺体验"

    label = str(raw.get("sentiment_label", "neutral")).lower().strip()
    if label not in VALID_LABELS:
        label = "neutral"

    try:
        bs = float(raw.get("base_score", 0.0))
    except (TypeError, ValueError):
        bs = 0.0
    bs = max(-1.0, min(1.0, bs))

    if label == "positive":
        if bs <= 0.15:
            bs = 0.25
    elif label == "negative":
        if bs >= -0.15:
            bs = -0.25
    else:
        if bs > 0.15:
            bs = 0.15
        elif bs < -0.15:
            bs = -0.15
    bs = round(bs, 2)

    try:
        conf = float(raw.get("confidence", 0.70))
    except (TypeError, ValueError):
        conf = 0.70
    conf = round(max(0.0, min(1.0, conf)), 2)

    off = bool(raw.get("is_off_topic", False))
    reason = str(raw.get("reason", "")).strip()[:40]

    return {
        "id": expected_id,
        "park": park,
        "aspect": aspect,
        "sentiment_label": label,
        "base_score": bs,
        "confidence": conf,
        "is_off_topic": off,
        "reason": reason,
    }


def load_all_records():
    recs = []
    with open(INPUT_JSONL, "r", encoding="utf-8") as fp:
        for line in fp:
            if line.strip():
                recs.append(json.loads(line))
    return recs


def load_existing_cache():
    cache = {}
    for folder in (LEGACY_BATCH_DIR, BATCH_DIR):
        if not os.path.isdir(folder):
            continue
        for p in sorted(glob.glob(os.path.join(folder, "*.json"))):
            try:
                data = json.load(open(p, "r", encoding="utf-8"))
                if isinstance(data, list):
                    for obj in data:
                        if isinstance(obj, dict) and obj.get("id"):
                            cache[obj["id"]] = obj
            except Exception:
                pass
    return cache


def make_batches(records, post_bs, cmt_bs):
    posts = [r for r in records if r["record_type"] == "post"]
    cmts = [r for r in records if r["record_type"] == "comment"]
    batches = []
    for i in range(0, len(posts), post_bs):
        batches.append((f"post_{i // post_bs:04d}", posts[i : i + post_bs], 520))
    for i in range(0, len(cmts), cmt_bs):
        batches.append((f"cmt_{i // cmt_bs:04d}", cmts[i : i + cmt_bs], 220))
    return batches


def build_prompt(items, max_len):
    payload = [
        {
            "id": r["id"],
            "record_type": r["record_type"],
            "text": compact_text(r["text"], max_len),
            "like_count": r["like_count"],
            "collect_count": r["collect_count"],
        }
        for r in items
    ]
    items_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return (
        f"[System]\n{SYSTEM_PROMPT}\n\n"
        f"[User]\n"
        + USER_PROMPT_TEMPLATE.format(n_items=len(payload), items_json=items_json)
    )


async def call_agent_with_timeout(prompt, role, model_tier, timeout_sec):
    async def _run():
        return await agent(
            prompt,
            schema=ITEM_SCHEMA,
            role=role,
            type_name="research",
            model=model_tier,
        )
    return await asyncio.wait_for(_run(), timeout=timeout_sec)


async def score_one_batch(batch_tuple, model_tier, pre_cache, timeout_sec):
    batch_id, items, max_len = batch_tuple
    out_path = os.path.join(BATCH_DIR, f"{batch_id}.json")
    expected_ids = [r["id"] for r in items]
    expected_set = set(expected_ids)

    results_by_id = {}
    for rid in expected_ids:
        if rid in pre_cache:
            results_by_id[rid] = pre_cache[rid]

    if len(results_by_id) == len(items):
        if not os.path.exists(out_path):
            ordered = [results_by_id[rid] for rid in expected_ids]
            with open(out_path, "w", encoding="utf-8") as fp:
                json.dump(ordered, fp, ensure_ascii=False)
        return {"batch_id": batch_id, "status": "cached", "count": len(items)}

    remaining = [r for r in items if r["id"] not in results_by_id]

    # Attempt 1: full remaining batch
    try:
        resp = await call_agent_with_timeout(
            build_prompt(remaining, max_len),
            f"M3 {batch_id} (n={len(remaining)})",
            model_tier,
            timeout_sec,
        )
        if isinstance(resp, list):
            for obj in resp:
                if isinstance(obj, dict):
                    oid = str(obj.get("id", "")).strip()
                    if oid in expected_set and oid not in results_by_id:
                        results_by_id[oid] = normalize_item(obj, oid)
    except Exception as e:
        log(f"[{batch_id}] try1 error/timeout: {type(e).__name__}: {str(e)[:120]}")

    remaining = [r for r in items if r["id"] not in results_by_id]

    # Attempt 2: split remaining into sub-chunks of <= 25 items if needed
    if remaining:
        sub_size = 25 if len(remaining) > 25 else len(remaining)
        for s_idx in range(0, len(remaining), sub_size):
            sub = remaining[s_idx : s_idx + sub_size]
            try:
                sub_resp = await call_agent_with_timeout(
                    build_prompt(sub, max_len),
                    f"M3 {batch_id} retry-{s_idx // sub_size} (n={len(sub)})",
                    model_tier,
                    timeout_sec,
                )
                if isinstance(sub_resp, list):
                    for obj in sub_resp:
                        if isinstance(obj, dict):
                            oid = str(obj.get("id", "")).strip()
                            if oid in expected_set and oid not in results_by_id:
                                results_by_id[oid] = normalize_item(obj, oid)
            except Exception as e:
                log(f"[{batch_id}] retry error: {type(e).__name__}: {str(e)[:120]}")
        remaining = [r for r in items if r["id"] not in results_by_id]

    # Save whatever we got so progress is never lost
    if results_by_id:
        ordered_partial = [results_by_id[rid] for rid in expected_ids if rid in results_by_id]
        tmp_path = out_path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as fp:
            json.dump(ordered_partial, fp, ensure_ascii=False)
        os.replace(tmp_path, out_path)

    if len(results_by_id) == len(items):
        return {"batch_id": batch_id, "status": "ok", "count": len(items)}
    return {
        "batch_id": batch_id,
        "status": "incomplete",
        "count": len(results_by_id),
        "missing": len(items) - len(results_by_id),
    }


post_bs = int(args.get("post_batch_size", 40))
cmt_bs = int(args.get("comment_batch_size", 60))
concurrency = int(args.get("concurrency", 25))
model_tier = args.get("model", "flash_lite")
timeout_sec = int(args.get("timeout_sec", 120))
max_waves = int(args.get("max_waves", 0))

t0 = time.time()
records = load_all_records()
pre_cache = load_existing_cache()
all_batches = make_batches(records, post_bs, cmt_bs)

pending = []
cached_batches = 0
for b in all_batches:
    bid, items, _ = b
    if all(r["id"] in pre_cache for r in items):
        cached_batches += 1
        out_p = os.path.join(BATCH_DIR, f"{bid}.json")
        if not os.path.exists(out_p):
            with open(out_p, "w", encoding="utf-8") as fp:
                json.dump([pre_cache[r["id"]] for r in items], fp, ensure_ascii=False)
    else:
        pending.append(b)

log(
    f"Full run | total_records={len(records)} | pre_cached_records={len(pre_cache)} | "
    f"total_batches={len(all_batches)} | cached_batches={cached_batches} | pending_batches={len(pending)} | "
    f"model={model_tier} | wave={concurrency} | timeout={timeout_sec}s"
)

ok_cnt = 0
fail_list = []
waves_run = 0

for w_idx in range(0, len(pending), concurrency):
    if max_waves > 0 and waves_run >= max_waves:
        break
    wave = pending[w_idx : w_idx + concurrency]
    waves_run += 1
    phase(f"Wave {waves_run}/{(len(pending) + concurrency - 1) // concurrency} ({len(wave)} batches)")
    t_w = time.time()
    wave_res = await parallel(wave, lambda b: score_one_batch(b, model_tier, pre_cache, timeout_sec))
    w_ok = sum(1 for r in wave_res if r["status"] in ("ok", "cached"))
    w_fail = [r for r in wave_res if r["status"] not in ("ok", "cached")]
    ok_cnt += w_ok
    fail_list.extend(w_fail)
    elapsed_w = time.time() - t_w
    log(f"Wave {waves_run} done in {elapsed_w:.1f}s | ok={w_ok}/{len(wave)} | incomplete={len(w_fail)}")
    with open(PROGRESS_FILE, "w", encoding="utf-8") as fp:
        json.dump({
            "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "waves_run": waves_run,
            "total_batches": len(all_batches),
            "cached_before": cached_batches,
            "ok_this_run": ok_cnt,
            "incomplete_this_run": len(fail_list),
            "elapsed_sec": round(time.time() - t0, 1),
        }, fp, ensure_ascii=False, indent=2)

# Final coverage count
final_cache = load_existing_cache()
expected_all = {r["id"] for r in records}
covered = len(expected_all & set(final_cache.keys()))
missing_total = len(expected_all) - covered

print(json.dumps({
    "elapsed_sec": round(time.time() - t0, 1),
    "total_records": len(records),
    "covered_records": covered,
    "missing_records": missing_total,
    "waves_run": waves_run,
    "ok_batches_this_run": ok_cnt,
    "incomplete_batches": fail_list[:30],
    "incomplete_batch_count": len(fail_list),
}, ensure_ascii=False, indent=2))
