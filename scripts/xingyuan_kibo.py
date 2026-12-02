#!/usr/bin/env python3
# Description: Look up Blue Star: Promilia (蓝色星原：旅谣) kibos (奇波/宠物) on BWIKI: list by element and stage, or read one kibo's traits, skills and evolution. Returns Chinese text.
# Display name: Promilia kibo lookup
# 显示名称：蓝色星原奇波图鉴
# Timeout: 90
# Parameters:
# {"type": "object", "properties": {"action": {"type": "string", "enum": ["detail", "search", "list"], "description": "detail=完整资料（默认）；search=按名称找；list=按条件列奇波"}, "query": {"type": "string", "description": "奇波名称或关键字"}, "element": {"type": "string", "description": "元素筛选：火/水/风/地/木/冰/雷/光/暗"}, "stage": {"type": "string", "description": "阶段筛选：幼年期/成长期/成熟期等"}, "tag": {"type": "string", "description": "战斗标签：输出/守护/侵扰/独猎等"}, "limit": {"type": "integer", "description": "列表条数，默认 30，最多 100"}}, "required": []}
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))

import xingyuan as xy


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


def kibo_line(row):
    meta = row.get("meta", {})
    values = [
        xy._meta_value(meta, "名称") or row.get("page", ""),
        xy._meta_value(meta, "阶段"),
        xy._meta_value(meta, "元素").replace(",", "/").replace("、", "/"),
        xy._meta_value(meta, "标签"),
        xy._meta_value(meta, "种族").replace("、", "·"),
    ]
    return "- " + " ｜ ".join(v for v in values if v)


def do_list(args):
    keyword = (args.get("query") or "").strip()
    element = (args.get("element") or "").strip()
    stage = (args.get("stage") or "").strip()
    tag = (args.get("tag") or "").strip()
    limit = min(int(args.get("limit") or 30), 100)

    rows = xy.catalog_rows("kibo")
    filtered = []
    for row in rows:
        meta = row.get("meta", {})
        name = xy._meta_value(meta, "名称") or row.get("page", "")
        if keyword and keyword not in name and keyword not in row.get("page", ""):
            continue
        if element and element not in xy.split_multi(xy._meta_value(meta, "元素")):
            continue
        if stage and stage not in xy._meta_value(meta, "阶段"):
            continue
        if tag and tag not in xy._meta_value(meta, "标签"):
            continue
        filtered.append(row)

    filtered.sort(key=lambda r: str(r.get("id") or r.get("page", "")))
    shown = filtered[:limit]
    if not shown:
        return "没有符合条件的奇波。可以放宽筛选条件，或先用 `search` 按名称找。"
    lines = ["共 %d 只奇波，显示 %d 只：" % (len(filtered), len(shown))]
    lines.extend(kibo_line(row) for row in shown)
    if len(filtered) > len(shown):
        lines.append("……还有 %d 只，可用 limit 或加筛选条件。" % (len(filtered) - len(shown)))
    return "\n".join(lines)


def skill_levels(params, prefix):
    levels = []
    for index in range(1, 6):
        value = params.get("%s描述%d" % (prefix, index), "")
        if value:
            levels.append(value)
    return levels


def skill_block(params):
    lines = []
    specs = [
        ("固定技能", "固定技能"),
        ("技能1", "技能"),
        ("技能2", "技能"),
        ("合击技能", "合击技能"),
    ]
    for prefix, label in specs:
        name = params.get(prefix, "").strip()
        if not name:
            continue
        element = params.get(prefix + "元素", "").strip()
        heading = "### %s（%s%s）" % (name, label, (" · " + element) if element else "")
        lines.append(heading)
        levels = skill_levels(params, prefix)
        desc = xy.strip_html(levels[-1]) if levels else ""
        if desc:
            lines.append("最高等级：" + desc)
        lines.append("")
    return "\n".join(lines).strip()


def do_detail(args):
    name = (args.get("query") or "").strip()
    if not name:
        return "请给出奇波名，例如「迅狼」。"
    page, template, params = xy.detail("kibo", name)

    title = params.get("名称") or page
    head = ["# %s（奇波 · #%s）" % (title, params.get("id") or "?")]
    tags = [
        params.get("阶段", ""),
        params.get("元素", "").replace(",", "/").replace("、", "/"),
        params.get("标签", ""),
        params.get("体型", ""),
        params.get("身高", ""),
    ]
    if any(tags):
        head.append(" ｜ ".join(t for t in tags if t))
    info = []
    if params.get("种族"):
        info.append("种族 " + params["种族"].replace("·", "·"))
    if params.get("特征"):
        info.append("特征 " + params["特征"])
    if params.get("家园工种"):
        info.append("家园工种 " + params["家园工种"])
    if params.get("掉落素材"):
        info.append("掉落 " + params["掉落素材"].replace("、", "/"))
    if info:
        head.append(" ｜ ".join(info))
    if params.get("实装版本"):
        head.append("实装 " + params["实装版本"])
    head.append("BWIKI：" + xy.wiki_url(page))
    if params.get("描述"):
        head.append("\n> " + xy.strip_html(params["描述"]).replace("\n", "\n> "))

    blocks = ["\n".join(head)]

    traits = []
    for index in range(1, 4):
        trait_name = params.get("特性%d" % index, "").strip()
        if trait_name:
            trait_desc = xy.strip_html(params.get("特性%d描述" % index, ""))
            traits.append("- **%s**：%s" % (trait_name, trait_desc))
    if traits:
        blocks.append("## 特性\n" + "\n".join(traits))

    skills = skill_block(params)
    if skills:
        blocks.append("## 技能\n" + skills)

    evolution = []
    if params.get("进化系列"):
        evolution.append("进化系列：" + params["进化系列"])
    if params.get("进化下级"):
        evolution.append("进化下级：" + params["进化下级"])
    if params.get("进化下级等级"):
        evolution.append("需要等级：" + params["进化下级等级"])
    if params.get("进化下级材料"):
        evolution.append("进化材料：" + params["进化下级材料"])
    if evolution:
        blocks.append("## 进化\n" + "\n".join(evolution))

    return "\n\n".join(blocks)


def main():
    args = load_args()
    action = (args.get("action") or "").strip()
    if not action:
        action = "detail" if (args.get("query") or "").strip() else "list"
    try:
        if action == "search":
            output = do_list({"query": args.get("query"), "limit": args.get("limit") or 30,
                              "element": args.get("element"), "stage": args.get("stage"),
                              "tag": args.get("tag")})
        elif action == "list":
            output = do_list(args)
        else:
            output = do_detail(args)
    except xy.WikiError as exc:
        print("查询失败：" + str(exc))
        return 1
    except Exception as exc:
        print("查询失败：%s（%s）" % (exc, type(exc).__name__))
        return 1
    print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
