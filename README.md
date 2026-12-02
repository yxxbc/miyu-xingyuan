# 蓝色星原：旅谣 for Miyu

把 [yoyo-plugin](https://github.com/ZyeAlex/yoyo-plugin)（Yunzai QQ 机器人插件）里真正通用的查询能力，做成 Miyu 包：

- **图鉴**：角色、奇波、灵子、装备/套装、物品
- **资料**：BWIKI 世界观页（普罗米利亚、游戏信息整理合集）按章节阅读与搜索
- **抽卡**：分析 yoyo-gate 导出的 `yoyo-data` 记录；按公测规则模拟抽卡

数据实时取自 [蓝色星原 BWIKI](https://wiki.biligame.com/ap/)，本地缓存几小时。只依赖 `python3` 标准库，不需要 Node、不需要浏览器、也不出图。

## 安装

```sh
miyu pkg info ./miyu-xingyuan     # 检查
miyu pkg install ./miyu-xingyuan  # 安装（会先问你）
```

装好后直接问：

- 「寒悠悠什么技能？」
- 「5 星角色都有谁？」
- 「迅狼怎么进化？」
- 「有哪些套装，蝶语迷梦什么效果？」
- 「普罗米利亚有哪些地区？」
- 「帮我分析抽卡记录，文件在 ~/Downloads/yoyo-data.json」

## 工具

| 工具 | 用途 |
|---|---|
| `xingyuan_hero` | 角色：详情/搜索/列表，支持元素、职业、星级、阵营筛选与别名 |
| `xingyuan_kibo` | 奇波：特性、技能、进化链 |
| `xingyuan_spirit` | 灵子：属性、满星技能、相关角色 |
| `xingyuan_gear` | 装备主副词条、套装效果与组成 |
| `xingyuan_item` | 物品/素材/料理/任务道具 |
| `xingyuan_lore` | BWIKI 资料页：目录、章节、全文搜索 |
| `xingyuan_gacha` | 抽卡记录分析、模拟抽卡 |

每个工具都接受 `action`，不传 `query` 时默认列列表。详细参数见脚本顶部注释。

## 抽卡记录从哪来

`xingyuan_gacha` 读取的是 yoyo-gate 采集器导出的 `yoyo-data` JSON（`format: "yoyo-data"`，含 `gacha` 数组）。原插件在 Yunzai 里把记录存在 `data/yoyo-plugin/data/uid/<uid>/data.json`，把该文件复制到工作区即可分析。

## 说明

- 这是重写，不是把 Yunzai 插件原样塞进 Miyu：QQ 群聊 Chat Brain、Web 面板、TTS、签到、渲染图这些依赖 Yunzai/QQ 运行时的功能没有移植。
- 游戏资料版权归《蓝色星原：旅谣》与 BWIKI 贡献者；本项目只做查询与整理。
- 原插件作者：子叶Alex（[@ZyeAlex](https://github.com/ZyeAlex)），MIT 许可。

## 许可

MIT
