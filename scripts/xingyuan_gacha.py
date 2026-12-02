#!/usr/bin/env python3
# Description: Analyze a Blue Star: Promilia (蓝色星原：旅谣) gacha record exported by yoyo-gate (yoyo-data JSON), or simulate pulls with the public 1.0 pity rules. Returns Chinese text. Needs a local JSON file path or raw JSON for analysis.
# Display name: Promilia gacha
# 显示名称：蓝色星原抽卡记录
# Timeout: 120
# Parameters:
# {"type": "object", "properties": {"action": {"type": "string", "enum": ["analyze", "simulate"], "description": "analyze=分析抽卡记录 JSON；simulate=模拟抽卡"}, "file": {"type": "string", "description": "yoyo-data JSON 路径（工作区/状态目录），analyze 用"}, "json": {"type": "string", "description": "直接传入 JSON 文本，analyze 用（与 file 二选一）"}, "pool": {"type": "string", "enum": ["character_limited", "character_standard", "beginner", "spirit_limited", "spirit_standard"], "description": "simulate 的卡池，默认 character_limited"}, "count": {"type": "integer", "description": "simulate 抽数，默认 10，最多 100"}, "pity": {"type": "integer", "description": "simulate 起始已垫抽数，默认 0"}, "up": {"type": "string", "description": "simulate 的当期五星名称（可选）"}, "seed": {"type": "integer", "description": "simulate 随机种子（可选，便于复现）"}}, "required": ["action"]}
import json
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))

import xingyuan as xy

ITEM_TYPE_SPIRIT = 9

POOLS = {
    1: {"name": "限定角色池", "alias": "弦定观测", "max_pity": 90, "lucky": 30,
        "good": 45, "mid": 69, "limited": True, "kind": "character"},
    9: {"name": "常驻角色池", "alias": "恒常观测", "max_pity": 90, "lucky": 30,
        "good": 45, "mid": 69, "limited": False, "kind": "character"},
    8: {"name": "新手池", "alias": "始源观测", "max_pity": 30, "lucky": 15,
        "good": 15, "mid": 24, "limited": False, "kind": "character"},
    2: {"name": "限定灵子池", "alias": "羁点观测", "max_pity": 80, "lucky": 25,
        "good": 40, "mid": 60, "limited": True, "kind": "spirit"},
    10: {"name": "常驻灵子池", "alias": "恒序观测", "max_pity": 80, "lucky": 25,
         "good": 40, "mid": 60, "limited": False, "kind": "spirit"},
}

CHARACTER_ORDER = [1, 8, 9]
SPIRIT_ORDER = [2, 10]
ALL_ORDER = [1, 8, 9, 2, 10]

SIM_POOLS = {
    "character_limited": 1,
    "character_standard": 9,
    "beginner": 8,
    "spirit_limited": 2,
    "spirit_standard": 10,
}


def load_args():
    raw = os.environ.get("MIYU_ARGS_JSON")
    if not raw:
        try:
            raw = sys.stdin.read()
        except Exception:
            raw = "{}"
    try:
        return json.loads(raw or "{}")
    except Exception:
        return {}


# --------------------------------------------------------------------------
# data loading


def read_payload(args):
    if args.get("json"):
        return args["json"]
    path = (args.get("file") or "").strip()
    if not path:
        raise xy.WikiError("请用 file 指定 yoyo-gate 导出的 yoyo-data JSON 路径（也可以直接传 json 文本）")
    candidates = [os.path.expanduser(path)]
    for base_key in ("MIYU_STATE_DIR", "MIYU_CACHE_DIR"):
        base = os.environ.get(base_key)
        if base:
            candidates.append(os.path.join(base, path))
    for candidate in candidates:
        if os.path.isfile(candidate):
            with open(candidate, "r", encoding="utf-8-sig") as fh:
                return fh.read()
    raise xy.WikiError("找不到文件「%s」。请把导出的 JSON 放到工作区再传路径。" % path)


def parse_payload(raw):
    data = json.loads(raw[raw.find("{"):]) if raw.lstrip().startswith("{") else json.loads(raw)
    if isinstance(data, list):
        return {"account": {}, "gacha": data}
    if not isinstance(data, dict):
        raise xy.WikiError("JSON 结构不对：顶层应为对象")
    if "gacha" not in data and "records" in data:
        data["gacha"] = data["records"]
    if not isinstance(data.get("gacha"), list):
        raise xy.WikiError("JSON 里没有 gacha 数组，这不是 yoyo-data 抽卡记录")
    return data


def _record_sort_key(record):
    record_id = str(record.get("record_id") or "")
    return (
        int(record.get("gacha_time_raw") or 0),
        (len(record_id), record_id) if record_id.isdigit() else (0, record_id),
        int(record.get("reward_index") or 1),
    )


def wiki_maps():
    heroes, spirits = {}, {}
    try:
        for row in xy.catalog_rows("hero"):
            item_id = str(row.get("id") or "")
            if item_id:
                meta = row.get("meta", {})
                heroes[item_id] = {
                    "name": xy._meta_value(meta, "名称") or row.get("page", ""),
                    "stars": xy.rarity_stars(xy._meta_value(meta, "稀有度")),
                }
    except Exception:
        pass
    try:
        for row in xy.catalog_rows("spirit"):
            item_id = str(row.get("id") or "")
            if item_id:
                meta = row.get("meta", {})
                spirits[item_id] = {
                    "name": xy._meta_value(meta, "名称") or row.get("page", ""),
                    "stars": xy.rarity_stars(xy._meta_value(meta, "稀有度")),
                }
    except Exception:
        pass
    return heroes, spirits


# --------------------------------------------------------------------------
# analyze


def pity_tier(pity, meta):
    if pity <= meta["good"]:
        return "欧"
    if pity <= meta["mid"]:
        return "一般"
    return "接近保底"


def luck_rank(avg, five_count):
    if not five_count or avg is None:
        return "蓄力待发星旅人", "还没有出金，下一抽必闪金光！"
    if avg <= 35:
        return "终极无敌至尊欧皇", "你就是星原唯一指定欧皇！"
    if avg <= 45:
        return "天选星原大欧皇", "金光追着你跑，保底是什么？"
    if avg <= 55:
        return "星光眷顾小欧皇", "运气稳稳在线，出金节奏很舒服！"
    if avg <= 65:
        return "稳健前行旅谣人", "不偏不倚，属于标准星原水平~"
    if avg <= 75:
        return "保底常客非酋苗", "虽迟但到，下一次一定提前出金！"
    return "星原苦行大非酋", "把非气都用完了，欧气正在路上！"


def analyze(args):
    data = parse_payload(read_payload(args))
    raw_records = data.get("gacha") or []
    account = data.get("account") if isinstance(data.get("account"), dict) else {}
    uid = str(data.get("uid") or account.get("uid") or "").strip()
    nickname = str(data.get("nickname") or account.get("nickname") or "").strip()

    heroes, spirits = wiki_maps()
    records = []
    for raw in raw_records:
        if not isinstance(raw, dict) or raw.get("record_id") is None:
            continue
        item_id = str(raw.get("item_id") or "")
        item_type = int(raw.get("item_type") or 0)
        hero = heroes.get(item_id)
        spirit = spirits.get(item_id)
        name = (spirit if item_type == ITEM_TYPE_SPIRIT else hero)
        if not name:
            name = hero or spirit
        record = {
            "record_id": str(raw["record_id"]),
            "category": int(raw.get("category") or 0),
            "item_id": item_id,
            "item_type": item_type,
            "reward_index": int(raw.get("reward_index") or 1),
            "gacha_time_raw": int(raw.get("gacha_time_raw") or 0),
            "time": str(raw.get("time") or ""),
            "name": (name or {}).get("name") or raw.get("item_name") or ("角色%s" % item_id),
            "stars": int((name or {}).get("stars") or raw.get("stars") or 0),
        }
        records.append(record)
    records.sort(key=_record_sort_key)

    by_category = {cat: [] for cat in ALL_ORDER}
    for record in records:
        if record["category"] in by_category:
            by_category[record["category"]].append(record)

    pool_stats = []
    five_all = []
    five_by_record = {}
    for category in ALL_ORDER:
        meta = POOLS[category]
        pity = 0
        four_count = 0
        fives = []
        for record in by_category[category]:
            pity += 1
            if record["stars"] == 4:
                four_count += 1
            elif record["stars"] >= 5:
                entry = {
                    "name": record["name"],
                    "pity": pity,
                    "tier": pity_tier(pity, meta),
                    "time": record["time"],
                }
                fives.append(entry)
                five_all.append(entry)
                five_by_record[record["record_id"]] = five_by_record.get(record["record_id"], 0) + 1
                pity = 0
        pulls = len(by_category[category])
        avg = round(sum(x["pity"] for x in fives) / len(fives), 1) if fives else None
        pool_stats.append({
            "category": category, "meta": meta, "pulls": pulls, "fives": fives,
            "four_count": four_count, "avg": avg, "current_pity": pity,
        })

    total_pulls = sum(stat["pulls"] for stat in pool_stats)
    if total_pulls == 0:
        return "这条记录里还没有角色池或灵子池的抽卡数据。"

    # 灵子池独立统计
    spirit_fives = []
    for stat in pool_stats:
        if stat["meta"]["kind"] == "spirit":
            spirit_fives.extend(stat["fives"])
            # 广场里误入角色池的灵子不单独算，保持简单
    char_pool_fives = []
    for stat in pool_stats:
        if stat["meta"]["kind"] == "character":
            char_pool_fives.extend(stat["fives"])
            for entry in stat["fives"]:
                entry["category"] = stat["category"]

    five_count = len(char_pool_fives)
    avg = round(sum(x["pity"] for x in char_pool_fives) / five_count, 1) if five_count else None
    title, subtitle = luck_rank(avg, five_count)
    four_total = sum(stat["four_count"] for stat in pool_stats)

    lines = ["# 抽卡记录分析"]
    owner = "UID " + (uid or "?")
    if nickname:
        owner += " · " + nickname
    lines.append(owner)
    lines.append("")
    lines.append("总抽 %d ｜ 五星角色 %d ｜ 平均 %s 抽/金 ｜ 四星 %d" % (
        total_pulls, five_count, ("%.1f" % avg) if avg is not None else "—", four_total))
    lines.append("称号：**%s** —— %s" % (title, subtitle))

    if char_pool_fives:
        luckiest = min(char_pool_fives, key=lambda x: x["pity"])
        lines.append("高光：%s 第 %d 抽就来了" % (luckiest["name"], luckiest["pity"]))

    lines.append("\n## 分池")
    for stat in pool_stats:
        if stat["pulls"] == 0:
            continue
        meta = stat["meta"]
        header = "### %s（%s · %d 抽保底）" % (meta["name"], meta["alias"], meta["max_pity"])
        lines.append(header)
        avg_text = "%.1f" % stat["avg"] if stat["avg"] is not None else "—"
        line = "- 抽数 %d ｜ 五星 %d ｜ 平均 %s 抽" % (stat["pulls"], len(stat["fives"]), avg_text)
        if stat["current_pity"] > 0:
            line += " ｜ 当前垫 %d 抽（距保底 %d）" % (
                stat["current_pity"], max(0, meta["max_pity"] - stat["current_pity"]))
        lines.append(line)
        if stat["fives"]:
            trail = "；".join("%s 第 %d 抽（%s）" % (x["name"], x["pity"], x["tier"])
                             for x in stat["fives"])
            lines.append("- 出金：" + trail)

    if char_pool_fives:
        summary = {}
        for entry in char_pool_fives:
            key = entry["name"]
            summary[key] = summary.get(key, 0) + 1
        lines.append("\n## 五星角色汇总")
        for name, count in sorted(summary.items(), key=lambda item: (-item[1], item[0])):
            lines.append("- %s ×%d" % (name, count))
    if spirit_fives:
        summary = {}
        for entry in spirit_fives:
            summary[entry["name"]] = summary.get(entry["name"], 0) + 1
        lines.append("\n## 五星灵子汇总")
        for name, count in sorted(summary.items(), key=lambda item: (-item[1], item[0])):
            lines.append("- %s ×%d" % (name, count))

    badges = []
    multi = max(five_by_record.values()) if five_by_record else 0
    if multi >= 2:
        badges.append("十连%d金" % multi)
    if char_pool_fives and max((sum(1 for x in char_pool_fives if x["name"] == n) for n in
                                set(x["name"] for x in char_pool_fives)), default=0) >= 3:
        badges.append("一往情深")
    if any(x["pity"] <= 15 for x in char_pool_fives):
        badges.append("欧气爆棚")
    if sum(1 for x in char_pool_fives if x["category"] == 1) >= 5:
        badges.append("限定满载")
    if spirit_fives:
        badges.append("灵子到手")
    if five_count == 0:
        badges.append("首金蓄力中")
    if badges:
        lines.append("\n徽章：" + "、".join(badges[:4]))

    current = sorted(pool_stats, key=lambda s: -s["current_pity"])
    if current and current[0]["current_pity"] > 0:
        top = current[0]
        lines.append("\n当前垫抽最多：%s %d 抽（距保底 %d）" % (
            top["meta"]["name"], top["current_pity"],
            max(0, top["meta"]["max_pity"] - top["current_pity"])))

    lines.append("\n数据来自 yoyo-gate 导出的 yoyo-data；角色名/星级按 BWIKI 图鉴回填，未收录的显示 ID。")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# simulate


def sim_five_rate(pool_key, pity):
    """pity = 已经垫了多少抽；本次是第 pity+1 抽。"""
    n = pity + 1
    if pool_key in ("character_limited", "character_standard"):
        if n >= 90:
            return 1.0
        if n <= 70:
            return 0.008
        if n <= 80:
            return 0.008 + 0.02 * (n - 70)
        return 0.008 + 0.20 + 0.08 * (n - 80)
    if pool_key in ("spirit_limited", "spirit_standard"):
        if n >= 80:
            return 1.0
        if n <= 60:
            return 0.008
        if n <= 70:
            return 0.008 + 0.02 * (n - 60)
        return 0.008 + 0.20 + 0.08 * (n - 70)
    if n >= 30:
        return 1.0
    return 0.008


def pool_names(kind):
    fives, fours = [], []
    if kind == "character":
        rows = xy.catalog_rows("hero")
    else:
        rows = xy.catalog_rows("spirit")
    for row in rows:
        meta = row.get("meta", {})
        name = xy._meta_value(meta, "名称") or row.get("page", "")
        stars = xy.rarity_stars(xy._meta_value(meta, "稀有度"))
        if stars >= 5:
            fives.append(name)
        elif stars == 4:
            fours.append(name)
    return fives, fours


def simulate(args):
    pool_key = (args.get("pool") or "character_limited").strip()
    if pool_key not in SIM_POOLS:
        pool_key = "character_limited"
    category = SIM_POOLS[pool_key]
    meta = POOLS[category]
    count = max(1, min(int(args.get("count") or 10), 100))
    pity = max(0, int(args.get("pity") or 0))
    seed = args.get("seed")
    if seed is not None:
        random.seed(int(seed))
    up = (args.get("up") or "").strip()

    try:
        five_names, four_names = pool_names(meta["kind"])
    except Exception:
        five_names, four_names = [], []

    results = []
    for _ in range(count):
        pity += 1
        rate = sim_five_rate(pool_key, pity - 1)
        roll = random.random()
        if roll < rate or pity >= meta["max_pity"]:
            if up and meta["limited"]:
                name = up
            elif five_names:
                name = random.choice(five_names)
            else:
                name = "五星"
            results.append({"stars": 5, "name": name, "pity": pity})
            pity = 0
        elif roll < rate + 0.051:
            name = random.choice(four_names) if four_names else ""
            results.append({"stars": 4, "name": name, "pity": pity})
        else:
            results.append({"stars": 3, "name": "", "pity": pity})

    lines = ["# 模拟抽卡 · %s（%s，%d 抽保底）" % (meta["name"], meta["alias"], meta["max_pity"])]
    if up:
        lines.append("当期五星：%s（限定池不歪）" % up)
    lines.append("")
    for start in range(0, len(results), 10):
        chunk = results[start:start + 10]
        parts = []
        for offset, item in enumerate(chunk):
            index = start + offset + 1
            if item["stars"] == 5:
                parts.append("%d 抽 **5★ %s**（第 %d 抽）" % (index, item["name"], item["pity"]))
            else:
                parts.append("%d 抽 %d★" % (index, item["stars"]))
        lines.append("- " + " ｜ ".join(parts))

    five_count = sum(1 for x in results if x["stars"] == 5)
    four_count = sum(1 for x in results if x["stars"] == 4)
    lines.append("")
    lines.append("结果：%d 抽 ｜ 五星 %d ｜ 四星 %d" % (count, five_count, four_count))
    if five_count:
        five_pities = [x["pity"] for x in results if x["stars"] == 5]
        lines.append("平均出金：%.1f 抽" % (sum(five_pities) / len(five_pities)))
    lines.append("当前垫抽：%d（距保底 %d）" % (pity, max(0, meta["max_pity"] - pity)))
    lines.append("\n概率按公测公开规则估算：五星基础 0.8%，角色池 71 抽起每抽 +2%、81 抽起每抽 +8%，90 抽必出；"
                 "灵子池 61 抽起、71 抽起递增，80 抽必出。四星/三星分布为娱乐近似。")
    return "\n".join(lines)


def main():
    args = load_args()
    action = (args.get("action") or "").strip() or "analyze"
    try:
        if action == "simulate":
            output = simulate(args)
        else:
            output = analyze(args)
    except xy.WikiError as exc:
        print("查询失败：" + str(exc))
        return 1
    except json.JSONDecodeError as exc:
        print("查询失败：JSON 解析失败（%s）" % exc)
        return 1
    except Exception as exc:
        print("查询失败：%s（%s）" % (exc, type(exc).__name__))
        return 1
    print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
