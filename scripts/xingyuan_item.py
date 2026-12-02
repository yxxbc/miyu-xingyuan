#!/usr/bin/env python3
# Description: Look up Blue Star: Promilia (蓝色星原：旅谣) items (物品/素材/料理/任务道具) on BWIKI: search by name or list by type and rarity, with descriptions and sources. Returns Chinese text.
# Display name: Promilia item lookup
# 显示名称：蓝色星原物品图鉴
# Timeout: 90
# Parameters:
# {"type": "object", "properties": {"action": {"type": "string", "enum": ["detail", "search", "list"], "description": "detail=单件物品（默认，需 query）；search=按名称找；list=按条件列物品"}, "query": {"type": "string", "description": "物品名称或关键字"}, "type": {"type": "string", "description": "类型筛选，如 素材/料理/任务/纪念品"}, "rarity": {"type": "integer", "description": "星级筛选，如 3 或 5"}, "limit": {"type": "integer", "description": "列表条数，默认 30，最多 100"}}, "required": []}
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


def item_line(row):
    meta = row.get("meta", {})
    values = [
        xy._meta_value(meta, "名称") or row.get("page", ""),
        xy._meta_value(meta, "稀有度"),
        xy._meta_value(meta, "类型"),
    ]
    return "- " + " ｜ ".join(v for v in values if v)


def do_list(args):
    keyword = (args.get("query") or "").strip()
    item_type = (args.get("type") or "").strip()
    rarity = args.get("rarity")
    limit = min(int(args.get("limit") or 30), 100)

    rows = xy.catalog_rows("item")
    filtered = []
    for row in rows:
        meta = row.get("meta", {})
        name = xy._meta_value(meta, "名称") or row.get("page", "")
        if keyword and keyword not in name and keyword not in row.get("page", ""):
            continue
        if item_type and item_type not in xy._meta_value(meta, "类型"):
            continue
        if rarity and xy.rarity_stars(xy._meta_value(meta, "稀有度")) != int(rarity):
            continue
        filtered.append(row)

    shown = filtered[:limit]
    if not shown:
        return "没有符合条件的物品。可以放宽筛选条件，或先用 `search` 按名称找。"
    lines = ["共 %d 件物品，显示 %d 件：" % (len(filtered), len(shown))]
    lines.extend(item_line(row) for row in shown)
    if len(filtered) > len(shown):
        lines.append("……还有 %d 件，可用 limit 或加筛选条件。" % (len(filtered) - len(shown)))
    return "\n".join(lines)


def do_detail(args):
    name = (args.get("query") or "").strip()
    if not name:
        return "请给出物品名，例如「尘石斧」。"
    page, template, params = xy.detail("item", name)

    title = params.get("名称") or page
    head = ["# %s（物品 · #%s）" % (title, params.get("id") or "?")]
    tags = [params.get("稀有度", ""), params.get("类型", ""), params.get("标签", ""),
            ("实装 " + params["实装版本"]) if params.get("实装版本") else ""]
    if any(tags):
        head.append(" ｜ ".join(t for t in tags if t))
    head.append("BWIKI：" + xy.wiki_url(page))

    blocks = ["\n".join(head)]
    if params.get("描述"):
        blocks.append("## 描述\n" + xy.strip_wiki(params["描述"]))
    if params.get("特殊描述"):
        blocks.append("## 特殊描述\n" + xy.strip_wiki(params["特殊描述"]))
    if params.get("效果"):
        blocks.append("## 效果\n" + xy.strip_wiki(params["效果"]))
    if params.get("获取方式"):
        blocks.append("## 获取方式\n" + xy.strip_html(params["获取方式"]))

    known = {"id", "名称", "图片", "图片2", "稀有度", "类型", "类型id", "标签",
             "实装版本", "描述", "特殊描述", "效果", "获取方式", "名称2"}
    extras = []
    for key, value in params.items():
        if key in known or key.startswith("_"):
            continue
        text = xy.strip_html(value)
        if text and len(text) <= 200:
            extras.append("- %s：%s" % (key, text))
    if extras and not (params.get("描述") or params.get("特殊描述") or params.get("效果")):
        blocks.append("## 其他信息\n" + "\n".join(extras[:20]))

    return "\n\n".join(blocks)


def main():
    args = load_args()
    action = (args.get("action") or "").strip()
    if not action:
        action = "detail" if (args.get("query") or "").strip() else "list"
    try:
        if action == "search":
            output = do_list({"query": args.get("query"), "limit": args.get("limit") or 30,
                              "type": args.get("type"), "rarity": args.get("rarity")})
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
