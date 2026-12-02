#!/usr/bin/env python3
# Description: Look up Blue Star: Promilia (蓝色星原：旅谣) gear (装备) and gear sets (套装) on BWIKI, including main stats, substats, set effects and sources. Returns Chinese text.
# Display name: Promilia gear lookup
# 显示名称：蓝色星原装备图鉴
# Timeout: 90
# Parameters:
# {"type": "object", "properties": {"action": {"type": "string", "enum": ["detail", "search", "list", "suit"], "description": "detail=单件装备（默认，需 query）；list=按条件列装备；suit=套装效果（可选 query 指定套装）"}, "query": {"type": "string", "description": "装备名、套装名或关键字"}, "type": {"type": "string", "description": "装备类型：武器/上装/下装/耳环/戒指"}, "rarity": {"type": "integer", "description": "星级筛选，如 4 或 5"}, "limit": {"type": "integer", "description": "列表条数，默认 30，最多 100"}}, "required": []}
import json
import os
import re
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


def gear_line(row):
    meta = row.get("meta", {})
    values = [
        xy._meta_value(meta, "名称") or row.get("page", ""),
        xy._meta_value(meta, "稀有度"),
        xy._meta_value(meta, "类型"),
        xy._meta_value(meta, "套装"),
    ]
    return "- " + " ｜ ".join(v for v in values if v)


def do_list(args):
    keyword = (args.get("query") or "").strip()
    gear_type = (args.get("type") or "").strip()
    rarity = args.get("rarity")
    limit = min(int(args.get("limit") or 30), 100)

    rows = xy.catalog_rows("gear")
    filtered = []
    for row in rows:
        meta = row.get("meta", {})
        name = xy._meta_value(meta, "名称") or row.get("page", "")
        if keyword and keyword not in name and keyword not in row.get("page", ""):
            continue
        if gear_type and gear_type != xy._meta_value(meta, "类型"):
            continue
        if rarity and xy.rarity_stars(xy._meta_value(meta, "稀有度")) != int(rarity):
            continue
        filtered.append(row)

    type_order = {"武器": 1, "上装": 2, "下装": 3, "耳环": 4, "戒指": 5}
    filtered.sort(key=lambda r: (-xy.rarity_stars(xy._meta_value(r.get("meta", {}), "稀有度")),
                                 type_order.get(xy._meta_value(r.get("meta", {}), "类型"), 99),
                                 str(r.get("page", ""))))
    shown = filtered[:limit]
    if not shown:
        return "没有符合条件的装备。可以放宽筛选条件，或先用 `search` 按名称找。"
    lines = ["共 %d 件装备，显示 %d 件：" % (len(filtered), len(shown))]
    lines.extend(gear_line(row) for row in shown)
    if len(filtered) > len(shown):
        lines.append("……还有 %d 件，可用 limit 或加筛选条件。" % (len(filtered) - len(shown)))
    return "\n".join(lines)


def parse_switch_block(text, label):
    match = re.search(r"\|%s=\{\{#switch:[^\n]*\n(.*?)\n\}\}" % re.escape(label), text, re.S)
    return match.group(1) if match else ""


def load_template_suits():
    page = "Template:装备图鉴/套装"
    wikitext = xy.get_wikitext([page]).get(page, "")
    if not wikitext:
        return []
    names_block = parse_switch_block(wikitext, "名字")
    effect_block = parse_switch_block(wikitext, "技能描述")
    pet_block = parse_switch_block(wikitext, "相关奇波")

    names = {}
    for line in names_block.split("\n"):
        match = re.match(r"^\|(\d+)=(.*)$", line.strip())
        if match:
            names[int(match.group(1))] = match.group(2).strip()

    effects = {}
    for line in effect_block.split("\n"):
        match = re.match(r"^\|([^=]+)=(.*)$", line.strip())
        if not match:
            continue
        keys = [k.strip() for k in match.group(1).split("|") if k.strip().isdigit()]
        value = match.group(2).strip()
        parts = re.split(r"<br\s*/?>\s*4件套：", value)
        effect2 = parts[0].replace("2件套：", "").strip()
        effect4 = (parts[1] if len(parts) > 1 else "").strip()
        for key in keys:
            effects[int(key)] = (effect2, effect4)

    pets = {}
    for line in pet_block.split("\n"):
        match = re.match(r"^\|([^=]+)=(.*)$", line.strip())
        if not match:
            continue
        keys = [k.strip() for k in match.group(1).split("|") if k.strip().isdigit()]
        for key in keys:
            pets[int(key)] = match.group(2).strip()

    suits = []
    for suit_id in sorted(names):
        effect2, effect4 = effects.get(suit_id, ("", ""))
        suits.append({
            "id": suit_id,
            "name": names[suit_id],
            "effect2": xy.strip_html(effect2),
            "effect4": xy.strip_html(effect4),
            "pet": pets.get(suit_id, ""),
        })
    return suits


def load_suits():
    """套装模板（老数据）+ 装备页上的 套装2件/4件（新数据）合并。"""
    cached = xy.cache_get("suits:all", 7 * 24 * 3600)
    if cached is not None:
        return cached

    suits = {s["name"]: s for s in load_template_suits()}
    pieces_by_suit = {}
    for row in xy.catalog_rows("gear"):
        name = xy._meta_value(row.get("meta", {}), "套装")
        if not name:
            continue
        pieces_by_suit.setdefault(name, []).append(row)

    pages = [row.get("page", "") for rows in pieces_by_suit.values() for row in rows]
    texts = xy.get_wikitext(pages)
    for suit_name, rows in pieces_by_suit.items():
        for row in rows:
            _template, params = xy.parse_first_template(texts.get(row.get("page", ""), ""))
            if not params:
                continue
            effect2 = xy.strip_html(params.get("套装2件", ""))
            effect4 = xy.strip_html(params.get("套装4件", ""))
            if not effect2 and not effect4:
                continue
            suit = suits.setdefault(suit_name, {"id": 0, "name": suit_name,
                                                 "effect2": "", "effect4": "", "pet": ""})
            if not suit.get("effect2"):
                suit["effect2"] = effect2
            if not suit.get("effect4"):
                suit["effect4"] = effect4
            break

    for name, rows in pieces_by_suit.items():
        suit = suits.setdefault(name, {"id": 0, "name": name,
                                       "effect2": "", "effect4": "", "pet": ""})
        rows.sort(key=lambda r: str(r.get("page", "")))
        suit["pieces"] = rows

    result = list(suits.values())
    xy.cache_set("suits:all", result)
    return result


def suit_block(suit, with_pieces=True):
    lines = ["# %s（套装）" % suit["name"]]
    if suit.get("pet"):
        lines.append("相关奇波：" + suit["pet"])
    if suit.get("effect2"):
        lines.append("2件套：" + suit["effect2"])
    if suit.get("effect4"):
        lines.append("4件套：" + suit["effect4"])
    if with_pieces and suit.get("pieces"):
        lines.append("\n## 组成（%d 件）" % len(suit["pieces"]))
        for row in suit["pieces"]:
            meta = row.get("meta", {})
            lines.append("- %s ｜ %s ｜ %s" % (
                xy._meta_value(meta, "名称") or row.get("page", ""),
                xy._meta_value(meta, "稀有度"),
                xy._meta_value(meta, "类型"),
            ))
    return "\n".join(lines)


def do_suit(args):
    suits = load_suits()
    keyword = (args.get("query") or "").strip()
    if not keyword:
        lines = ["共 %d 个套装：" % len(suits)]
        for suit in suits:
            summary = "；".join(x for x in (
                ("2件套：" + suit["effect2"]) if suit.get("effect2") else "",
                ("4件套：" + suit["effect4"]) if suit.get("effect4") else "",
            ) if x)
            lines.append("- **%s**%s" % (
                suit["name"],
                ("（" + summary + "）") if summary else "",
            ))
        return "\n".join(lines)

    exact = [s for s in suits if s["name"] == keyword]
    found = exact or [s for s in suits if keyword in s["name"]]
    if not found:
        raise xy.WikiError("没有找到套装「%s」" % keyword)
    return "\n\n".join(suit_block(s) for s in found)


def main_attr_lines(params):
    lines = []
    for index in (1, 2):
        name = params.get("主属性%d" % index, "").strip()
        if not name:
            continue
        base = params.get("主属性%d初始" % index, "").strip()
        top = params.get("主属性%d满级" % index, "").strip()
        if not base and not top and params.get("主属性%d值" % index):
            parts = [x.strip() for x in params["主属性%d值" % index].split(",") if x.strip()]
            base = parts[0] if parts else ""
            top = parts[-1] if parts else ""
        name = name.replace("%", "")
        if base or top:
            lines.append("- %s：%s → %s" % (name, base or "?", top or "?"))
    return lines


def sub_attr_lines(params):
    lines = []
    for index in range(1, 5):
        name = params.get("固定副属性%d名" % index, "").strip()
        value = xy.strip_html(params.get("固定副属性%d数值" % index, ""))
        if name or value:
            lines.append("- %s：%s" % (name or "副属性", value or "?"))
    if lines:
        return lines
    for index in range(1, 5):
        name = params.get("副属性%d" % index, "").strip()
        value = xy.strip_html(params.get("副属性%d值" % index, ""))
        if name:
            suffix = "（+%d）" % ((index - 1) * 3) if index > 1 else ""
            lines.append("- %s%s：%s" % (name, suffix, value or "?"))
    return lines


def affix_lines(params):
    lines = []
    for star in range(0, 7):
        name = params.get("词条%d名" % star, "").strip()
        value = xy.strip_html(params.get("词条%d数值" % star, ""))
        level = params.get("词条%d等级" % star, "").strip()
        if not name and not value:
            continue
        prefix = "%s Lv%s" % (name, level) if level else name
        lines.append("- %s：%s" % (prefix, value or "?"))
    return lines


def do_detail(args):
    name = (args.get("query") or "").strip()
    if not name:
        return "请给出装备名，例如「不熄的炎光」；查套装用 action=suit。"
    page, template, params = xy.detail("gear", name)

    title = params.get("名称") or page
    rarity = params.get("稀有度", "")
    head = ["# %s（装备 · #%s）" % (title, params.get("id") or "?")]
    tags = [rarity, params.get("类型", ""), ("套装 " + params["套装"]) if params.get("套装") else "",
            ("最高强化 +" + params["最高强化"]) if params.get("最高强化") else ""]
    if any(tags):
        head.append(" ｜ ".join(t for t in tags if t))
    if params.get("适配职业"):
        head.append("适配职业：" + params["适配职业"])
    if params.get("实装版本"):
        head.append("实装：" + params["实装版本"])
    head.append("BWIKI：" + xy.wiki_url(page))

    blocks = ["\n".join(head)]
    mains = main_attr_lines(params)
    if mains:
        blocks.append("## 主属性\n" + "\n".join(mains))
    subs = sub_attr_lines(params)
    if subs:
        blocks.append("## 副属性\n" + "\n".join(subs))
    affixes = affix_lines(params)
    if affixes:
        blocks.append("## 词条\n" + "\n".join(affixes))

    suit_name = params.get("套装", "").strip()
    if suit_name:
        effect2 = xy.strip_html(params.get("套装2件", ""))
        effect4 = xy.strip_html(params.get("套装4件", ""))
        if not effect2 and not effect4:
            for suit in load_template_suits():
                if suit["name"] == suit_name:
                    effect2, effect4 = suit["effect2"], suit["effect4"]
                    break
        if effect2 or effect4:
            blocks.append("## 套装效果\n2件套：%s\n4件套：%s" % (effect2 or "?", effect4 or "?"))

    if params.get("描述"):
        blocks.append("## 描述\n" + xy.strip_html(params["描述"]))
    if params.get("获取方式"):
        blocks.append("## 获取方式\n" + xy.strip_html(params["获取方式"]).replace("、", "\n- "))

    return "\n\n".join(blocks)


def main():
    args = load_args()
    action = (args.get("action") or "").strip()
    if not action:
        action = "detail" if (args.get("query") or "").strip() else "list"
    try:
        if action == "suit":
            output = do_suit(args)
        elif action == "search":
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
