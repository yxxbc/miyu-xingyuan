"""Shared helpers for the miyu-xingyuan package.

Data source: BWIKI  https://wiki.biligame.com/ap/
All catalog/detail data is fetched live from the MediaWiki + Semantic MediaWiki
API, then cached under MIYU_CACHE_DIR.  Only the Python standard library is
used so the tools run on any machine that has python3.
"""

import hashlib
import html
import json
import os
import re
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

WIKI_API = "https://wiki.biligame.com/ap/api.php"
WIKI_ORIGIN = "https://wiki.biligame.com/ap/"
UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
HEADERS = {
    "User-Agent": UA,
    "Referer": WIKI_ORIGIN,
    "Accept": "application/json,text/plain,*/*",
    "Accept-Language": "zh-CN,zh;q=0.9",
}

PKG_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# name -> (category, template, smw fields, sort by id works?)
CATALOGS = {
    "hero": {
        "label": "角色",
        "category": "角色",
        "template": "角色图鉴",
        "fields": ["id", "名称", "稀有度", "元素", "职业", "阵营", "种族", "介绍"],
        "sort": True,
    },
    "kibo": {
        "label": "奇波",
        "category": "奇波",
        "template": "奇波图鉴",
        "fields": ["id", "名称", "元素", "种族", "阶段", "标签", "进化下级"],
        "sort": True,
    },
    "spirit": {
        "label": "灵子",
        "category": "灵子",
        "template": "灵子图鉴",
        "fields": ["id", "名称", "稀有度", "职业", "属性", "图片"],
        "sort": True,
    },
    "gear": {
        "label": "装备",
        "category": "装备",
        "template": "装备图鉴",
        # 装备页没有 SMW 的 id 属性，带 sort=id 会让查询返回空
        "fields": ["id", "名称", "稀有度", "类型", "图片", "描述", "套装"],
        "sort": False,
    },
    "item": {
        "label": "物品",
        "category": "物品",
        "template": "物品图鉴",
        "fields": ["id", "名称", "稀有度", "类型", "图片"],
        "sort": True,
    },
}

LORE_PAGES = [
    ("普罗米利亚", "世界观 · 普罗米利亚"),
    ("游戏信息整理合集", "游戏信息整理合集"),
]

ELEMENTS = ["火", "水", "风", "地", "木", "冰", "雷", "光", "暗", "无"]


# --------------------------------------------------------------------------
# cache


def _cache_root():
    for key in ("MIYU_CACHE_DIR", "MIYU_STATE_DIR"):
        value = os.environ.get(key)
        if value:
            path = os.path.join(value, "xingyuan")
            os.makedirs(path, exist_ok=True)
            return path
    path = os.path.join(tempfile.gettempdir(), "miyu-xingyuan-cache")
    os.makedirs(path, exist_ok=True)
    return path


def _cache_path(key):
    digest = hashlib.sha1(key.encode("utf-8")).hexdigest()
    return os.path.join(_cache_root(), digest + ".json")


def cache_get(key, max_age):
    path = _cache_path(key)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            item = json.load(fh)
        if item.get("key") != key:
            return None
        if time.time() - float(item.get("t", 0)) > max_age:
            return None
        return item.get("v")
    except Exception:
        return None


def cache_set(key, value):
    path = _cache_path(key)
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"key": key, "t": time.time(), "v": value}, fh, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception:
        pass


# --------------------------------------------------------------------------
# http


class WikiError(Exception):
    pass


def _request_json(url, attempts=3):
    last = None
    for attempt in range(attempts):
        if attempt:
            time.sleep(0.8 * attempt)
        req = urllib.request.Request(url, headers=HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                return json.loads(resp.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code not in (429, 567, 503):
                raise WikiError("BWIKI 返回 HTTP %s" % exc.code)
        except urllib.error.URLError as exc:
            last = exc
        except ValueError as exc:
            last = exc
    raise WikiError("无法连接 BWIKI（%s），请稍后再试" % last)


def wiki_api(params):
    query = urllib.parse.urlencode(params)
    return _request_json(WIKI_API + "?" + query)


def _smw_query(params):
    """Append limit/offset the way the yoyo-plugin client does."""
    query = params["query"]
    limit = params.get("limit", 50)
    if re.search(r"\|limit=\d+", query):
        query = re.sub(r"\|limit=\d+", "|limit=%d" % limit, query)
    else:
        query = query + "|limit=%d" % limit
    if params.get("offset"):
        query = query + "|offset=%d" % params["offset"]
    return wiki_api({"action": "ask", "query": query, "format": "json"})


def smw_ask(query, limit=50, offset=0):
    data = _smw_query({"query": query, "limit": limit, "offset": offset})
    if data.get("error"):
        raise WikiError(data["error"].get("info") or "SMW 查询失败")
    return data.get("query", {}).get("results", {}) or {}


def smw_all(query, page_size=100):
    rows = []
    offset = 0
    for _ in range(30):
        batch = smw_ask(query, limit=page_size, offset=offset)
        entries = list(batch.items())
        if not entries:
            break
        rows.extend(entries)
        if len(entries) < page_size:
            break
        offset += page_size
    return rows


def category_members(category, limit=500):
    titles = []
    cont = None
    for _ in range(20):
        params = {
            "action": "query",
            "list": "categorymembers",
            "cmtitle": "分类:" + category,
            "cmlimit": str(limit),
            "format": "json",
        }
        if cont:
            params["cmcontinue"] = cont
        data = wiki_api(params)
        titles.extend(x.get("title", "") for x in data.get("query", {}).get("categorymembers", []))
        cont = data.get("continue", {}).get("cmcontinue")
        if not cont:
            break
    return [t for t in titles if t]


def search_pages(text, limit=8):
    data = wiki_api(
        {
            "action": "query",
            "list": "search",
            "srsearch": text,
            "srlimit": str(limit),
            "format": "json",
            "formatversion": "2",
        }
    )
    return [x.get("title", "") for x in data.get("query", {}).get("search", [])]


def get_wikitext(titles):
    """Fetch wikitext for titles, using the on-disk page cache."""
    wanted = []
    out = {}
    for title in dict.fromkeys(t for t in titles if t):
        cached = cache_get("page:" + title, 24 * 3600)
        if cached:
            out[title] = cached
        else:
            wanted.append(title)

    for start in range(0, len(wanted), 50):
        chunk = wanted[start:start + 50]
        data = wiki_api(
            {
                "action": "query",
                "titles": "|".join(chunk),
                "prop": "revisions",
                "rvprop": "content",
                "rvslots": "main",
                "format": "json",
                "formatversion": "2",
            }
        )
        normalized = {}
        for item in data.get("query", {}).get("normalized", []) or []:
            normalized[item.get("from", "")] = item.get("to", "")
        for item in data.get("query", {}).get("redirects", []) or []:
            normalized[item.get("from", "")] = item.get("to", "")
        for page in data.get("query", {}).get("pages", []):
            title = page.get("title", "")
            content = ""
            try:
                content = page["revisions"][0]["slots"]["main"].get("content", "") or ""
            except Exception:
                content = ""
            out[title] = content
            cache_set("page:" + title, content)
        for source, target in normalized.items():
            if target in out and source not in out:
                out[source] = out[target]
                cache_set("page:" + source, out[target])
    return out


# --------------------------------------------------------------------------
# wikitext parsing


def parse_first_template(wikitext):
    """Return (template_name, params) for the first template on a page.

    Parameters of game pages are flat key=value lines; nested templates inside a
    value are rare and left as-is.  Brace counting keeps us from stopping at the
    first inner ``}}``.
    """
    start = wikitext.find("{{")
    if start < 0:
        return "", {}
    depth = 0
    i = start
    end = -1
    while i < len(wikitext) - 1:
        pair = wikitext[i:i + 2]
        if pair == "{{":
            depth += 1
            i += 2
            continue
        if pair == "}}":
            depth -= 1
            i += 2
            if depth == 0:
                end = i
                break
            continue
        i += 1
    if end < 0:
        return "", {}
    block = wikitext[start + 2:end - 2]
    name = block.split("|", 1)[0].split("\n", 1)[0].strip()

    params = {}
    body = block
    # split on newline+| so values containing a single "|" survive
    parts = re.split(r"\n\s*\|", body)
    if parts and "=" not in parts[0]:
        parts = parts[1:]
    for part in parts:
        if "=" not in part:
            continue
        key, value = part.split("=", 1)
        key = key.strip()
        if not key:
            continue
        params[key] = value.strip()
    return name, params


def strip_html(text):
    if text is None:
        return ""
    text = str(text)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</(p|div|li|tr)>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    text = text.replace("\u00a0", " ")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _strip_templates(text):
    out = []
    depth = 0
    i = 0
    while i < len(text):
        pair = text[i:i + 2]
        if pair == "{{":
            depth += 1
            i += 2
            continue
        if pair == "}}":
            if depth:
                depth -= 1
            i += 2
            continue
        if depth == 0:
            out.append(text[i])
        i += 1
    return "".join(out)


def strip_wiki(text):
    text = _strip_templates(text or "")
    text = re.sub(r"<ref\b[^>]*>.*?</ref>", "", text, flags=re.S | re.I)
    text = re.sub(r"<ref\b[^>]*/>", "", text, flags=re.I)
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"\[\[(?:file|File|文件|Image|image):[^\]]+\]\]", "", text)
    text = re.sub(r"\{\|[\s\S]*?\|\}", " ", text)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</?(center|poem|big|font)[^>]*>", "\n", text, flags=re.I)
    text = re.sub(r"'''(.+?)'''", r"\1", text)
    text = re.sub(r"''(.+?)''", r"\1", text)
    text = re.sub(r"\[\[(?:[^\]|#]*#)?(?:[^\]|]*\|)?([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"\[(https?://\S+)\s+([^\]]+)\]", r"\2", text)
    text = re.sub(r"^\s*[:\*#;]+", "", text, flags=re.M)
    text = re.sub(r"^\s*\|[-+]+\|.*$", "", text, flags=re.M)
    text = re.sub(r"^\s*\|", "", text, flags=re.M)
    text = strip_html(text)
    text = re.sub(r"[：:]\s*、+", "：", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_sections(wikitext):
    heading = re.compile(r"^(={2,6})\s*(.+?)\s*\1\s*$")
    sections = []
    current = {"title": "概述", "level": 0, "lines": []}
    for line in (wikitext or "").split("\n"):
        match = heading.match(line)
        if match:
            if current["lines"] or current["title"] != "概述":
                sections.append(current)
            current = {"title": match.group(2).strip(), "level": len(match.group(1)), "lines": []}
            continue
        current["lines"].append(line)
    sections.append(current)
    out = []
    for sec in sections:
        body = strip_wiki("\n".join(sec["lines"]))
        if not body and sec["title"] == "概述":
            continue
        out.append({"title": sec["title"], "level": sec["level"], "text": body})
    return out


# --------------------------------------------------------------------------
# catalog + detail


def _meta_value(meta, *names):
    for name in names:
        if name in meta:
            value = meta[name]
            if isinstance(value, list):
                return "、".join(str(v) for v in value if str(v).strip())
            return "" if value is None else str(value)
    lowered = {str(k).lower(): v for k, v in meta.items()}
    for name in names:
        value = lowered.get(name.lower())
        if value is None:
            continue
        if isinstance(value, list):
            return "、".join(str(v) for v in value if str(v).strip())
        return "" if value is None else str(value)
    return ""


def catalog_rows(kind, max_age=6 * 3600):
    cfg = CATALOGS[kind]
    cached = cache_get("catalog2:" + kind, max_age)
    if cached is not None:
        return cached

    query = "[[分类:%s]]" % cfg["category"]
    query += "".join("|?%s" % field for field in cfg["fields"])
    if cfg["sort"]:
        query += "|sort=id|order=asc"

    rows = []
    try:
        raw = smw_all(query, page_size=100)
        for page, row in raw:
            printouts = row.get("printouts", {}) or {}
            meta = {}
            for key, value in printouts.items():
                if isinstance(value, list) and len(value) == 1:
                    meta[key] = value[0]
                else:
                    meta[key] = value
            rows.append({
                "page": row.get("fulltext") or page,
                "id": _meta_value(meta, "id", "Id"),
                "meta": meta,
            })
    except WikiError:
        rows = []

    if not rows:
        rows = [{"page": title, "id": "", "meta": {}} for title in category_members(cfg["category"])]

    cache_set("catalog2:" + kind, rows)
    return rows


def _row_name(kind, row):
    cfg = CATALOGS[kind]
    name = _meta_value(row.get("meta", {}), "名称")
    return name or row.get("page", "")


def aliases():
    path = os.path.join(PKG_ROOT, "data", "aliases.json")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def _alias_lookup(kind, text):
    if kind != "hero":
        return ""
    for page, names in aliases().items():
        if text == page or text in names:
            return page
    return ""


def find_page(kind, name):
    """Resolve a human name to a wiki page title."""
    if not name:
        raise WikiError("请提供名称")
    name = name.strip()
    cfg = CATALOGS[kind]

    alias = _alias_lookup(kind, name)
    if alias:
        name = alias

    rows = catalog_rows(kind)
    exact = [row for row in rows if _row_name(kind, row) == name or row.get("page") == name]
    if exact:
        return exact[0]["page"]

    # MediaWiki-level exact / fuzzy search limited to the category
    for filter_text in ("[[名称::%s]]" % name, "[[名称::~*%s*]]" % name):
        try:
            found = smw_ask("[[分类:%s]]%s|?名称" % (cfg["category"], filter_text), limit=10)
        except WikiError:
            found = {}
        if found:
            best = next(iter(found))
            return found[best].get("fulltext") or best

    for title in search_pages(name, limit=8):
        return title

    raise WikiError("没有找到「%s」（分类：%s）。可以先用 list/search 看看准确名称。" % (name, cfg["label"]))


def detail(kind, name):
    page = find_page(kind, name)
    wikitext = get_wikitext([page]).get(page, "")
    if not wikitext:
        raise WikiError("页面「%s」是空的或不存在" % page)
    template, params = parse_first_template(wikitext)
    if not params:
        params = {}
    return page, template, params


def wiki_url(page):
    return WIKI_ORIGIN + urllib.parse.quote(page.replace(" ", "_"))


# --------------------------------------------------------------------------
# formatting helpers


def rarity_stars(text):
    text = str(text or "")
    match = re.search(r"(\d+)\s*星", text)
    if match:
        return int(match.group(1))
    upper = text.upper()
    if "SSR" in upper:
        return 5
    if "SR" in upper:
        return 4
    if upper.strip() == "R":
        return 3
    return 0


def stars_text(n):
    return ("★" * n) if n else ""


def split_multi(text):
    return [x.strip() for x in re.split(r"[,、，/]", str(text or "")) if x.strip()]


def fmt_list(items, limit=None):
    items = [i for i in items if i]
    if limit and len(items) > limit:
        items = items[:limit]
    return "、".join(items)


def six(value):
    try:
        number = float(value)
    except Exception:
        return None
    if number == int(number):
        return str(int(number))
    return ("%.1f" % number).rstrip("0").rstrip(".")


def first_nonempty(params, *keys):
    for key in keys:
        value = params.get(key)
        if value:
            return value
    return ""


def section_text(output):
    return output.strip() + "\n"
