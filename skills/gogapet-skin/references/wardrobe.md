# 同一角色换装与私人打包

## 生成服装

1. 保留一个通过动作验收的母版。本项目的 `motion-v6/blossom` 为花展冬装 1.8，`wardrobe-v1/cloth` 只放服装素材及工作流，`wardrobe-v1/skins` 只放已完成的六个替换目录。Node 从美术目录解析 sharp。输出会覆盖同名文件，先在空目录试做或保留一份可回退的存档。
2. 有合适的正面服装图则复用。需要新布料时，项目的 `scripts/wardrobe_cloth.mjs` 可调用本机 127.0.0.1:8188 的 ComfyUI。先核对服务、队列和模型。命令如 `node scripts/wardrobe_cloth.mjs "$art\wardrobe-v1\cloth" suit`。它只生成一件衣服，使用本地 Z-Image Turbo、qwen_3_4b 和 ae，不需要人物图。未传 ID 会生成六件。默认种子固定。需要不同图案时修改设计或设置 CLOTH_SEED，单独生成西装也会覆盖原来两份 suit 文件。脚本会保存提示和工作流，每五秒轮询，等待超过十分钟时先查原任务，避免重复排队。
3. 检查图案方向和中文，按实际图像在 `scripts/wardrobe_rig.mjs` 校正中心、宽度、肩线、领口、前襟和袖口。坐标以缩至 416 × 416 的衣料图为准。新图片需重新量。角色几何沿用 440 × 440 的动作，逐帧拟合衣服正面和褶皱，护住眼嘴、头发、手、键帽和鼠标。衣领依赖颈点，交叉双臂要遮住胸前图案，衣服不能覆盖快速收拳的手指。前景轮廓限制使这版采用后垂兜帽及长袖内搭。需要新头饰或不同轮廓时另做相应遮挡和深度。
4. 在仓库执行 `node scripts/bake_wardrobe.mjs "$art" suit` 试做一套，省略 suit 批量制作。已有整套时可临时设置 GOGAPET_REBAKE_CLIP 只重建一段，完成后清除这个环境变量。改睡姿要同步 offwork 和 offwork_sleep。检查暗色衣服的抠像小孔。脚本只为夜间衣领内部指定区域修复透明度。母版与六套全程共用深度和时间轴。
5. 运行 SKILL.md 的审计。严格核对七个 ID。花展冬装是 blossom，其余为 piggy、bear、christmas、christmas_sweater、suit、goga_king。保留原有 ID 可沿用用户选择，其余六个 meta.json 指定 portrait_rig 为 blossom-v6。单套仅有 meta.json、surface.bin，以及 poster、idle、typing、mouse、slam、offwork、offwork_sleep 七个 WebP。

## 只重做一套

例如用户批准了新版西装参考图，只要调整这套贴合度。将当前 suit 目录和参考图备份至 skins 之外。更改西装 UV 后，沿用 SKILL.md 变量复测。

```powershell
$env:GOGAPET_REBAKE_CLIP = $null
node scripts/bake_wardrobe.mjs "$art" suit
if ($LASTEXITCODE -ne 0) { throw '西装生成失败' }
& $py -B "$skill\scripts\audit_skin.py" "$series\suit" --master $base --allow-collar-repair
```

## 验收与打包

在 PowerShell 中沿用 SKILL.md 变量，并设置本次进程的路径。GOGAPET_BASE_SKIN 指向 1.3 档案，有该档案才能做早期动作比对。

```powershell
$env:GOGAPET_PRIVATE_SKIN = $base
$env:GOGAPET_WARDROBE_DIR = $series
$env:GOGAPET_BASE_SKIN = Join-Path $art 'blossom'
$env:QT_QPA_PLATFORM = 'offscreen'
& $py -B -m unittest tests.test_blossom_runtime tests.test_transitions tests.test_gaze tests.test_wardrobe_runtime tests.check_blossom
& $py -B -m tests.check_blend
& $py -B -m tests.preview_wardrobe "$art\wardrobe-v1\preview"
```

预览需要 PATH 中的 ffmpeg 和 _build-private/GogaSurface.dll。可预先从仓库调用 .\packaging\build_surface.ps1 编译本机渲染器。检查九方向、连续打字和回车、快速抬手、趴睡交界与醒来张嘴。录屏用 Qt 真实绘制，时钟和输入由程序模拟。为恢复旧输出，构建前先归档 dist-private 的交付文件。

```powershell
.\packaging\build.ps1 -Python $py -PrivateSkinDir $base -WardrobeDir $series -IsccPath $iscc
.\tests\check_private_installer.ps1 -IsccPath $iscc -RequireWardrobe
```

$iscc 指本机 Inno Setup 的 ISCC.exe。单套旧式包省略 -WardrobeDir，公版不传这两个私人目录。完整衣柜版应包含七套各九文件、渲染器及依赖，排除旧版共享的两段夜间视频。打包完成对照文件哈希、版本与默认皮肤。阿缘桌宠 1.9.1 的私人安装包是 dist-private\阿缘桌宠-安装包.exe。检查脚本默认用独立 AppId 在临时目录测试安装、覆盖和卸载，快捷方式规则只做静态检查。指定 -PortableOnly 时仅验证便携副本。不要把覆盖安装当成普通构建的一部分。
