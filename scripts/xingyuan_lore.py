#!/usr/bin/env python3
# Description: Read Blue Star: Promilia (蓝色星原：旅谣) lore and reference pages from BWIKI (world, regions, factions, system info). List sections, read one section, or search the lore text. Returns Chinese text.
# Display name: Promilia lore
# 显示名称：蓝色星原世界观资料
# Timeout: 120
# Parameters:
# {"type": "object", "properties": {"action": {"type": "string", "enum": ["read", "toc", "search", "list"], "description": "list=资料页列表；toc=章节目录；read=读某一节（默认）；search=在资料里搜关键字"}, "title": {"type": "string", "description": "Wiki 页面名，默认「普罗米利亚」；也可用「游戏信息整理合集」或任意 BWIKI 页面"}, "section": {"type": "string", "description": "章节名（可模糊），read 时使用"}, "query": {"type": "string", "description": "search 的关键字"}, "max_chars": {"type": "integer", "description": "最多返回多少字，默认 4000，最多 12000"}}, "required": []}
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "lib"))

import xingyuan as xy

MAX_CHARS_LIMIT = 12000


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


def sections_for(title):
    cached = xy.cache_get("sections:" + title, 7 * 24 * 3600)
    if cached is not None:
        return cached
    wikitext = xy.get_wikitext([title]).get(title, "")
    if not wikitext:
        raise xy.WikiError("页面「%s」不存在或没有内容" % title)
    sections = xy.split_sections(wikitext)
    xy.cache_set("sections:" + title, sections)
    return sections


def clip(text, limit):
    text = text.strip()
    if len(text) <= limit:
        return text, False
    return text[:limit].rstrip() + "\n……（已截断）", True


def do_list(args):
    lines = ["BWIKI 资料页："]
    for title, label in xy.LORE_PAGES:
        try:
            sections = sections_for(title)
            chars = sum(len(s["text"]) for s in sections)
            lines.append("- %s（%s）：%d 节，约 %d 字" % (label, title, len(sections), chars))
        except xy.WikiError as exc:
            lines.append("- %s（%s）：读取失败（%s）" % (label, title, exc))
    lines.append("\n用 action=toc 看章节目录，用 action=read&section=章节名 读正文。")
    return "\n".join(lines)


def do_toc(args):
    title = (args.get("title") or xy.LORE_PAGES[0][0]).strip()
    sections = sections_for(title)
    lines = ["# %s · 章节目录（%d 节）" % (title, len(sections))]
    for sec in sections:
        indent = "  " * max(0, sec["level"] - 2)
        lines.append("%s- %s（%d 字）" % (indent, sec["title"], len(sec["text"])))
    lines.append("\n读正文：action=read，section=章节名。")
    return "\n".join(lines)


def do_read(args):
    title = (args.get("title") or xy.LORE_PAGES[0][0]).strip()
    section = (args.get("section") or "").strip()
    limit = min(int(args.get("max_chars") or 4000), MAX_CHARS_LIMIT)
    sections = sections_for(title)

    if not section:
        toc = ["# %s（%d 节）" % (title, len(sections))]
        toc.append("章节：" + "、".join(s["title"] for s in sections[:40]))
        if len(sections) > 40:
            toc.append("……共 %d 节" % len(sections))
        intro = sections[0] if sections else None
        if intro and intro["text"]:
            text, _ = clip(intro["text"], min(1200, limit))
            toc.append("\n## %s\n%s" % (intro["title"], text))
        toc.append("\n要看某一节，传 section=章节名。")
        return "\n".join(toc)

    matched = [s for s in sections if s["title"] == section]
    if not matched:
        matched = [s for s in sections if section in s["title"]]
    if not matched:
        matched = [s for s in sections if section in s["text"]]
    if not matched:
        raise xy.WikiError("「%s」里没有找到章节「%s」。可以先用 action=toc 看目录" % (title, section))

    body = []
    for sec in matched:
        body.append("## " + sec["title"])
        body.append(sec["text"])
    text, _ = clip("\n\n".join(body), limit)
    return "# %s\n\n%s" % (title, text)


def do_search(args):
    query = (args.get("query") or "").strip()
    if not query:
        return "请给出要搜索的关键字。"
    limit = min(int(args.get("max_chars") or 6000), MAX_CHARS_LIMIT)
    results = []
    for title, _label in xy.LORE_PAGES:
        try:
            sections = sections_for(title)
        except xy.WikiError:
            continue
        for sec in sections:
            if not sec["text"]:
                continue
            position = sec["text"].find(query)
            score = sec["text"].count(query)
            if sec["title"].find(query) >= 0:
                score += 5
            if position >= 0 or query in sec["title"]:
                start = max(0, position - 60) if position >= 0 else 0
                snippet = sec["text"][start:start + 200].replace("\n", " ")
                results.append({"title": title, "section": sec["title"],
                                "score": score, "snippet": snippet})

    if not results:
        return "资料里没有找到「%s」。可以换个说法，或用 action=toc 直接看目录。" % query
    results.sort(key=lambda item: -item["score"])
    lines = ["在资料里找到 %d 处「%s」：" % (len(results), query)]
    for item in results[:8]:
        lines.append("- **%s**（%s）：…%s…" % (item["section"], item["title"], item["snippet"]))
    lines.append("\n用 action=read&section=章节名 读完整内容。")
    text, _ = clip("\n".join(lines), limit)
    return text


def main():
    args = load_args()
    action = (args.get("action") or "").strip() or ("read" if args.get("section") else "list")
    try:
        if action == "list":
            output = do_list(args)
        elif action == "toc":
            output = do_toc(args)
        elif action == "search":
            output = do_search(args)
        else:
            output = do_read(args)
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
