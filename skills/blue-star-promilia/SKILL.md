---
name: blue-star-promilia
description: "Answer questions about Blue Star: Promilia (蓝色星原：旅谣): heroes, kibos, spirits, gear sets, items, world lore and gacha records. Use when asked about 蓝色星原、悠悠助手、角色图鉴、奇波、灵子、装备、抽卡记录、模拟抽卡."
metadata:
  display_name: "Blue Star: Promilia"
  display_name_zh: 蓝色星原资料
  summary: Look up Promilia heroes, gear, lore and gacha on BWIKI
  summary_zh: 查蓝色星原图鉴、世界观和抽卡记录
---

# Blue Star: Promilia

Answer from the tools, not from memory. BWIKI is the source; game facts change with patches.

## Which tool

| Question | Tool | Call |
|---|---|---|
| 角色属性、技能、星赐、故事、CV | `xingyuan_hero` | `action=detail`, `query=名字/别名` |
| 有哪些角色 / 按元素职业筛 | `xingyuan_hero` | `action=list`, `element=火`, `profession=增幅`, `rarity=5` |
| 奇波技能、特性、进化 | `xingyuan_kibo` | `action=detail`, `query=迅狼` |
| 灵子属性、满星效果、给谁用 | `xingyuan_spirit` | `action=detail`, `query=汁石就是力量` |
| 装备主副词条、套装效果 | `xingyuan_gear` | `action=detail` 或 `action=suit` |
| 物品、素材、料理、采集工具 | `xingyuan_item` | `action=detail`, `query=尘石斧` |
| 世界观、地区、阵营、系统说明 | `xingyuan_lore` | `action=search` → `action=read&section=` |
| 抽卡记录分析 | `xingyuan_gacha` | `action=analyze`, `file=路径` |
| 模拟抽卡 | `xingyuan_gacha` | `action=simulate`, `pool=...`, `count=10` |

Rules:

1. Exact name unknown → `search` or `list` first; aliases such as 小姨妈/唐悠悠/小玉/千代 are built in.
2. Detail tools return long Chinese text. Summarise for the user; do not paste everything unless asked.
3. If a tool returns 查询失败 / 没有找到, say so and suggest the accurate name or a list call. Never invent stats.
4. Include the BWIKI page link when the answer is about one entry.
5. For team-building or "值不值得抽" questions, give the wiki facts first, then clearly separate any opinion.
6. 抽卡分析 needs a `yoyo-data` JSON exported by yoyo-gate (the Yunzai plugin's collector). If the user has no file, explain that the collector must export it first; do not guess their records.
7. 模拟抽卡 is entertainment. Rates follow the public 1.0 rules; say so when quoting odds.

## Note

Data is fetched live from `wiki.biligame.com/ap` and cached for a few hours. If the wiki is rate-limited (HTTP 567/503), the tool says so; wait and retry instead of retelling old data.
