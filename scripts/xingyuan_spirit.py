#!/usr/bin/env python3
# Description: Look up Blue Star: Promilia (蓝色星原：旅谣) spirits (灵子/专属灵子) on BWIKI: list, search by name, or read stats and skill effects. Returns Chinese text.
# Display name: Promilia spirit lookup
# 显示名称：蓝色星原灵子图鉴
# Timeout: 90
# Parameters:
# {"type": "object", "properties": {"action": {"type": "string", "enum": ["detail", "search", "list"], "description": "detail=完整资料（默认）；search=按名称找；list=按条件列灵子"}, "query": {"type": "string", "description": "灵子名称、关键字，或相关角色名"}, "rarity": {"type": "string", "description": "稀有度：SSR/SR/5/4 等"}, "profession": {"type": "string", "description": "职业，如 破坏/增幅/赋予"}, "attribute": {"type": "string", "description": "属性，如 破韧值/攻击"}, "limit": {"type": "integer", "description": "列表条数，默认 30，最多 100"}}, "required": []}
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


def spirit_line(row):
    meta = row.get("meta", {})
    values = [
        xy._meta_value(meta, "名称") or row.get("page", ""),
        xy._meta_value(meta, "稀有度"),
        xy._meta_value(meta, "职业"),
        xy._meta_value(meta, "属性"),
    ]
    return "- " + " ｜ ".join(v for v in values if v)


def do_list(args):
    keyword = (args.get("query") or "").strip()
    rarity = str(args.get("rarity") or "").strip()
    profession = (args.get("profession") or "").strip()
    attribute = (args.get("attribute") or "").strip()
    limit = min(int(args.get("limit") or 30), 100)

    rows = xy.catalog_rows("spirit")
    filtered = []
    for row in rows:
        meta = row.get("meta", {})
        name = xy._meta_value(meta, "名称") or row.get("page", "")
        if keyword and keyword not in name and keyword not in row.get("page", ""):
            continue
        if rarity:
            rarity_text = xy._meta_value(meta, "稀有度")
            if not (rarity.upper() in rarity_text.upper() or
                    (rarity.isdigit() and xy.rarity_stars(rarity_text) == int(rarity))):
                continue
        if profession and profession not in xy._meta_value(meta, "职业"):
            continue
        if attribute and attribute not in xy._meta_value(meta, "属性"):
            continue
        filtered.append(row)

    filtered.sort(key=lambda r: str(r.get("id") or r.get("page", "")))
    shown = filtered[:limit]
    if not shown:
        return "没有符合条件的灵子。可以放宽筛选条件，或先用 `search` 按名称找。"
    lines = ["共 %d 个灵子，显示 %d 个：" % (len(filtered), len(shown))]
    lines.extend(spirit_line(row) for row in shown)
    if len(filtered) > len(shown):
        lines.append("……还有 %d 个，可用 limit 或加筛选条件。" % (len(filtered) - len(shown)))
    return "\n".join(lines)


def attr_rows(params):
    keys = [
        ("基础生命", "生命"),
        ("基础攻击", "攻击"),
        ("基础防御", "防御"),
        ("基础物理防御", "物理防御"),
        ("基础魔法防御", "魔法防御"),
    ]
    lines = []
    seen = set()
    for key, label in keys:
        level1 = params.get(key, "").strip()
        top = params.get("100" + key, "").strip() or params.get("80" + key, "").strip()
        if level1 or top:
            lines.append("- %s：%s → %s" % (label, level1 or "?", top or "?"))
            seen.add(label)
    extra = params.get("属性", "").strip()
    if extra and extra not in seen:
        level1 = params.get("属性值", "").strip() or params.get(extra, "").strip()
        top = (params.get("100属性值", "").strip() or params.get("100" + extra, "").strip()
               or params.get("80" + extra, "").strip())
        if level1 or top:
            lines.append("- %s：%s → %s" % (extra, level1 or "?", top or "?"))
    return "\n".join(lines)


def do_detail(args):
    name = (args.get("query") or "").strip()
    if not name:
        return "请给出灵子名，例如「汁石就是力量」。"
    page, template, params = xy.detail("spirit", name)

    title = params.get("名称") or page
    rarity = params.get("稀有度", "")
    stars = xy.rarity_stars(rarity)
    head = ["# %s（灵子 · #%s）" % (title, params.get("id") or "?")]
    tags = [rarity + ("（%d星）" % stars if stars else ""), params.get("职业", ""),
            params.get("属性", ""), ("实装 " + params["实装版本"]) if params.get("实装版本") else ""]
    if any(tags):
        head.append(" ｜ ".join(t for t in tags if t))
    if params.get("相关角色"):
        head.append("相关角色：" + params["相关角色"])
    head.append("BWIKI：" + xy.wiki_url(page))
    if params.get("描述"):
        head.append("\n> " + xy.strip_html(params["描述"]).replace("\n", "\n> "))

    blocks = ["\n".join(head)]
    attrs = attr_rows(params)
    if attrs:
        blocks.append("## 属性\n" + attrs)

    skill_name = params.get("技能", "").strip()
    skill_desc = xy.strip_html(params.get("技能描述", ""))
    max_desc = xy.strip_html(params.get("满星技能描述", ""))
    if skill_name or skill_desc or max_desc:
        lines = []
        if skill_name:
            lines.append("**%s**" % skill_name)
        if skill_desc:
            lines.append(skill_desc)
        if max_desc and max_desc != skill_desc:
            lines.append("满星：" + max_desc)
        blocks.append("## 技能\n" + "\n".join(lines))

    return "\n\n".join(blocks)


def main():
    args = load_args()
    action = (args.get("action") or "").strip()
    if not action:
        action = "detail" if (args.get("query") or "").strip() else "list"
    try:
        if action == "search":
            output = do_list({"query": args.get("query"), "limit": args.get("limit") or 30,
                              "rarity": args.get("rarity"), "profession": args.get("profession"),
                              "attribute": args.get("attribute")})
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
