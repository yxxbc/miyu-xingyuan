#!/usr/bin/env python3
# Description: Look up Blue Star: Promilia (蓝色星原：旅谣) heroes on BWIKI. Search or list heroes, or get one hero's skills, star gifts, story and profile. Returns Chinese text.
# Display name: Promilia hero lookup
# 显示名称：蓝色星原角色图鉴
# Timeout: 90
# Parameters:
# {"type": "object", "properties": {"action": {"type": "string", "enum": ["detail", "search", "list"], "description": "detail=完整资料（默认）；search=按名称/别名/关键字找；list=按条件列角色"}, "query": {"type": "string", "description": "角色名、别名或关键字"}, "element": {"type": "string", "description": "元素筛选：火/水/风/地/木/冰/雷/光/暗"}, "profession": {"type": "string", "description": "职业筛选：增幅/赋予/破坏/防护/治疗等"}, "rarity": {"type": "integer", "description": "星级筛选，如 4 或 5"}, "group": {"type": "string", "description": "阵营关键字，如 辰王朝"}, "limit": {"type": "integer", "description": "列表条数，默认 30，最多 100"}}, "required": []}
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


def hero_line(row):
    meta = row.get("meta", {})
    name = xy._meta_value(meta, "名称") or row.get("page", "")
    rarity = xy._meta_value(meta, "稀有度")
    element = xy._meta_value(meta, "元素").replace(",", "/")
    profession = xy._meta_value(meta, "职业")
    group = xy._meta_value(meta, "阵营").replace("、", "-")
    parts = [name, rarity, element, profession, group]
    return "- " + " ｜ ".join(p for p in parts if p)


def do_list(args):
    rows = xy.catalog_rows("hero")
    element = (args.get("element") or "").strip()
    profession = (args.get("profession") or "").strip()
    group = (args.get("group") or "").strip()
    rarity = args.get("rarity")
    keyword = (args.get("query") or "").strip()
    limit = min(int(args.get("limit") or 30), 100)

    filtered = []
    for row in rows:
        meta = row.get("meta", {})
        name = xy._meta_value(meta, "名称") or row.get("page", "")
        if keyword and keyword not in name and keyword not in row.get("page", ""):
            continue
        if element and element not in xy.split_multi(xy._meta_value(meta, "元素")):
            continue
        if profession and profession not in xy._meta_value(meta, "职业"):
            continue
        if group and group not in xy._meta_value(meta, "阵营"):
            continue
        if rarity and xy.rarity_stars(xy._meta_value(meta, "稀有度")) != int(rarity):
            continue
        filtered.append(row)

    filtered.sort(key=lambda r: (-xy.rarity_stars(xy._meta_value(r.get("meta", {}), "稀有度")),
                                 str(r.get("id") or "999999")))
    shown = filtered[:limit]
    if not shown:
        return "没有符合条件的角色。可以放宽筛选条件，或先用 `search` 按名称找。"
    lines = ["共 %d 个角色，显示 %d 个：" % (len(filtered), len(shown))]
    lines.extend(hero_line(row) for row in shown)
    if len(filtered) > len(shown):
        lines.append("……还有 %d 个，可用 limit 或加筛选条件。" % (len(filtered) - len(shown)))
    return "\n".join(lines)


def do_search(args):
    keyword = (args.get("query") or "").strip()
    if not keyword:
        return "请给出要搜索的角色名或关键字。"
    return do_list({"query": keyword, "limit": args.get("limit") or 30,
                    "element": args.get("element"), "profession": args.get("profession"),
                    "rarity": args.get("rarity"), "group": args.get("group")})


def skill_block(params):
    lines = []
    for index in range(1, 7):
        name = params.get("技能%d名" % index, "").strip()
        if not name or name == "0":
            continue
        desc = xy.strip_html(params.get("技能%d描述" % index, ""))
        if not desc:
            template = params.get("技能%d模板" % index, "")
            if template:
                desc = xy.strip_html(template)
        lines.append("### " + name)
        if desc:
            lines.append(desc)
        attr_names = xy.split_multi(params.get("技能%d属性名" % index, ""))
        levels = params.get("技能%d属性值" % index, "")
        if attr_names and levels:
            last = [x for x in levels.split("/") if x.strip()]
            if last:
                values = [v.strip() for v in last[-1].split(",")]
                pairs = []
                for pos, attr in enumerate(attr_names):
                    if pos < len(values) and values[pos]:
                        pairs.append("%s %s" % (attr, values[pos]))
                if pairs:
                    lines.append("满级数值：" + "、".join(pairs))
        extra = []
        cooldown = xy.six(params.get("技能%d冷却" % index, ""))
        energy = xy.six(params.get("技能%d能量消耗" % index, ""))
        if cooldown and cooldown != "0":
            extra.append("冷却 %ss" % cooldown)
        if energy and energy != "0":
            extra.append("能量 %s" % energy)
        if extra:
            lines.append(" ｜ ".join(extra))
        lines.append("")
    return "\n".join(lines).strip()


def talent_block(params):
    lines = []
    for level in range(1, 13):
        names = params.get("星赐%d名" % level, "").strip()
        upgrade = params.get("星赐%d升阶" % level, "").strip()
        if not names and not upgrade:
            continue
        text = "%d阶：%s" % (level, names.replace("、", "、"))
        if upgrade:
            text += "（升阶 %s）" % xy.strip_html(upgrade)
        lines.append(text)
    return "\n".join(lines)


def story_block(params):
    lines = []
    for index in range(1, 7):
        title = params.get("故事%d标题" % index, "").strip()
        text = xy.strip_html(params.get("故事%d文本" % index, ""))
        if not title and not text:
            continue
        lines.append("- **%s**：%s" % (title or ("故事%d" % index), text))
    return "\n".join(lines)


def voice_block(params):
    lines = []
    for prefix, count_key, label in (
        ("角色语音", "角色语音数", "角色语音"),
        ("战斗语音", "战斗语音数", "战斗语音"),
        ("探索语音", "探索语音数", "探索语音"),
    ):
        count = int(params.get(count_key) or 0)
        if not count:
            continue
        items = []
        for index in range(1, count + 1):
            name = params.get("%s%d名" % (prefix, index), "").strip()
            text = xy.strip_html(params.get("%s%d文本" % (prefix, index), ""))
            if name or text:
                items.append("%s：%s" % (name, text))
        if items:
            lines.append("**%s**" % label)
            lines.extend("- " + item for item in items)
    return "\n".join(lines)


def do_detail(args):
    name = (args.get("query") or "").strip()
    if not name:
        return "请给出角色名，例如「寒悠悠」或别名「小姨妈」。"
    page, template, params = xy.detail("hero", name)

    title = params.get("名称") or page
    rarity = params.get("稀有度", "")
    stars = xy.rarity_stars(rarity)
    head = ["# %s（角色 · #%s）" % (title, params.get("id") or "?")]
    tags = [
        (rarity + (" " + xy.stars_text(stars) if stars else "")).strip(),
        params.get("元素", "").replace(",", "、").replace("、", "/"),
        params.get("职业", ""),
        (params.get("阵营", "").replace(",", "-").replace("、", "-") or ""),
        params.get("种族", ""),
    ]
    head.append(" ｜ ".join(t for t in tags if t))
    info = []
    if params.get("武器"):
        info.append("武器 " + params["武器"])
    if params.get("生日"):
        info.append("生日 " + params["生日"])
    if params.get("角色类型"):
        info.append("类型 " + params["角色类型"])
    if params.get("实装版本") or params.get("实装日期"):
        info.append("实装 " + "/".join(x for x in (params.get("实装版本"), params.get("实装日期")) if x))
    if info:
        head.append(" ｜ ".join(info))
    cvs = []
    for key in ("汉语CV", "日语CV", "韩语CV", "英语CV"):
        if params.get(key):
            cvs.append("%s %s" % (key.replace("CV", ""), params[key]))
    if cvs:
        head.append("CV：" + " ｜ ".join(cvs))
    head.append("BWIKI：" + xy.wiki_url(page))

    if params.get("描述"):
        head.append("\n> " + xy.strip_html(params["描述"]).replace("\n", "\n> "))
    if params.get("介绍"):
        head.append("\n介绍：" + xy.strip_html(params["介绍"]))
    if params.get("战斗定位"):
        head.append("战斗定位：" + xy.strip_html(params["战斗定位"]).replace(",", "、"))

    blocks = ["\n".join(head)]
    skills = skill_block(params)
    if skills:
        blocks.append("## 技能\n" + skills)
    talents = talent_block(params)
    if talents:
        blocks.append("## 星赐\n" + talents)
    story = story_block(params)
    if story:
        blocks.append("## 故事\n" + story)
    voices = voice_block(params)
    if voices:
        blocks.append("## 语音\n" + voices)

    letters = []
    for index in range(1, 7):
        letter_title = params.get("信件牵绊%d标题" % index, "").strip()
        if letter_title:
            letters.append(letter_title)
    if letters:
        blocks.append("## 信件牵绊\n" + "、".join(letters))

    return "\n\n".join(blocks)


def main():
    args = load_args()
    action = (args.get("action") or "").strip()
    if not action:
        action = "detail" if (args.get("query") or "").strip() else "list"
    try:
        if action == "search":
            output = do_search(args)
        elif action == "list":
            output = do_list(args)
        else:
            output = do_detail(args)
    except xy.WikiError as exc:
        print("查询失败：" + str(exc))
        return 1
    except Exception as exc:  # keep the tool friendly instead of a traceback
        print("查询失败：%s（%s）" % (exc, type(exc).__name__))
        return 1
    print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
