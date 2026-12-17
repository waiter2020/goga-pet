---
name: gogapet-skin
description: 为 Windows 版阿缘桌宠（GogaPet）制作或替换写实角色和服装。适用于 440 像素透明 WebP、GS01 深度、六组动作、全屏视线与握鼠、修复键盘闪烁和下班卡顿、预览验收及打包私人安装版。不适用于 ChatGPT 内置宠物。
---

# 阿缘桌宠角色与皮肤

在阿缘桌宠仓库根目录工作。先读实际运行时和目标皮肤的 meta.json。区分改衣服、重做动作和更换人物，避免动到用户已经认可的部分。原始参考、模型、生成中间件和含私人形象的资源放在用户本机的美术目录，构建只收最终文件。

## 选择起点

- **同一人物换衣**。保留已认可的脸、手、透明轮廓、深度和动作。读 [换装与打包](references/wardrobe.md)，先用单套深色衣服检查边缘，再批量生成。新图案或新衣领需要重定标，沿用主题名不代表版型相同。
- **新人物、动作或方向问题**。读 [动作与角色](references/motion.md)。先确定一个人物的正面待机和趴睡锚点，完成单套后再扩展衣柜。旧人物的关键点、眼皮和服装坐标只能作为量尺。
- **验收成品**。先做静态审计，再经过 Qt 实际加载与换装。1.8 的 blossom-v6 规格可以直接运行本技能的只读脚本。不同版本先对照时间轴，避免把正常的新版本判成损坏。

```powershell
$skill = Join-Path $HOME '.codex\skills\gogapet-skin'
$py = (Resolve-Path '.\.venv\Scripts\python.exe').Path
$art = Join-Path $env:LOCALAPPDATA 'GogaPet-Art\winter-20261217'
$base = Join-Path $art 'motion-v6\blossom'
$series = Join-Path $art 'wardrobe-v1\skins'
& $py -B "$skill\scripts\audit_skin.py" $base
& $py -B "$skill\scripts\audit_skin.py" $series --master $base --allow-collar-repair
```

上面是已验证项目的路径例子，按实际美术目录替换。需要 Python 3.10+、NumPy、支持动画 WebP 的 Pillow。严格模式省略 `--allow-collar-repair`。与母版比对时还会检查白天的正脸取样和夜间沿嘴部移动的取样框。衣领修补模式限于夜间片中指定范围内、符合颜色特征和邻域条件的内部透明小孔，不检查所有衣服像素的分区。脚本会检查有皮肤文件的子目录，整套缺失由打包清单和七套切换测试检查。

## 交付前

1. 比较原版与新版的同速播放，检查手腕与键帽、眼睑、发际线、披肩、袖口和前后遮挡。分别在深浅背景和实际桌宠尺寸检查。静态拼图只能辅助定位。
2. 检查切换后仍是当前人物，睡着和醒来都无闪回。用临时设置和模拟输入测试，保留正在运行的用户实例、设置和待办。
3. 交付用户所需的技能、皮肤或安装包。说明动作的真实采样率和录屏帧率、造型取舍、未验证项。测试副本与真实安装分开表述。
