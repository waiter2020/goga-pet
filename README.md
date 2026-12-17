# <img src="docs/ayuan.png" width="40" height="40" alt="" /> 阿缘桌宠

阿缘住在你的 [Windows](#windows) 或 [Mac](#macos) 桌面上。你敲键盘，它跟着打字。你晃鼠标，它也伸手挪鼠标。按下回车，它就拍桌庆祝。到了下班时间，它还会换上睡衣。

完全本地运行、免费开源。**不联网，也不记录或上传你输入的任何内容**——只感知按键按下与鼠标移动状态来驱动动画。

<p align="center">
  <img src="assets/skins/piggy/typing.webp" alt="粉色小猪装预览" width="180" />
  <img src="assets/skins/bear/typing.webp" alt="小熊家居服预览" width="180" />
  <img src="assets/skins/christmas/typing.webp" alt="圣诞红绒连帽预览" width="180" />
  <img src="assets/skins/christmas_sweater/typing.webp" alt="圣诞毛衣装预览" width="150" />
  <img src="assets/skins/suit/typing.webp" alt="精英小西装预览" width="130" />
  <img src="assets/skins/goga_king/typing.webp" alt="咕嘎大王T恤预览" width="130" />
</p>

想先试试？下载源码后，用浏览器打开 `docs/index.html`，就能体验打字、移动鼠标、回车拍桌和换装效果。

---

## 安装与使用

### macOS

需要 macOS 15 或更高版本。

登录 GitHub，进入 [Build macOS DMG](https://github.com/waiter2020/goga-pet/actions/workflows/macos.yml)，选择目标分支上成功的构建。在运行摘要底部的 **Artifacts** 中下载 `AyuanPet-macOS-universal2`。同一份安装包支持 Apple 芯片和 Intel 处理器。

1. 解压下载的 ZIP，里面有磁盘映像和 SHA-256 校验文件。打开 `.dmg`，把「阿缘桌宠.app」拖入「应用程序」，再从「应用程序」启动。
2. 目前采用本地临时签名（ad hoc），未经 Apple 公证。若 macOS 提示无法验证开发者，请先确认下载来源和校验值。仅在确认可信后，按 [Apple 的说明](https://support.apple.com/zh-cn/102445) 在「系统设置 → 隐私与安全性」中选择「仍要打开」。
3. 鼠标跟随无需授权。需要打字和回车动画时，右键桌宠，选择「启用打字跟随…」，在「系统设置 → 隐私与安全性 → [输入监视](https://support.apple.com/zh-cn/guide/mac-help/mchl4cedafb6/mac)」中允许阿缘桌宠。若系统提示，请退出并重新打开应用。

Mac 版将配置、待办和导入的皮肤保存在 `~/Library/Application Support/AyuanPet`。可在访达按 `⇧⌘G` 输入路径查看。

#### 在 Mac 上导入私人皮肤

GitHub 构建包含六套公版皮肤。已有 Windows 七套私人皮肤的用户，可在生成过私人版的 Windows 电脑上，从仓库根目录运行以下命令。

```powershell
python -m scripts.export_mac_skins
```

将 `dist-private/阿缘桌宠-七套皮肤.ayuan` 直接传到自己的 Mac。右键桌宠，选择「切换皮肤 → 导入私人皮肤包…」，选中该文件即可。**无需解压。包内含私人角色，请勿上传到 GitHub 或附在问题反馈中。**

#### 在 Mac 上自行打包

准备好 Xcode 命令行工具和与目标芯片匹配的 Python 3.12，在包含 `packaging/build_mac.sh` 的源码目录执行以下命令。

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt 'pyinstaller>=6.16,<7'
bash packaging/build_mac.sh
```

本地默认构建当前架构。GitHub 使用 Intel Mac 和 Python 3.12 universal2 执行 `bash packaging/build_mac.sh --universal2`，在临时环境中合并双架构依赖，逐个检查应用内的原生二进制文件，并在 Intel 上执行启动和渲染自检。

### Windows

#### 方式一：使用 Windows 成品包（Windows 10 / 11，64 位）

请在 [Releases](https://github.com/waiter2020/goga-pet/releases) 查看已发布的成品包。两个版本都包含 Python 运行时、PyQt6、numpy、Pillow 和 Visual C++ 运行库。若发布页还没有下列文件，可按方式二从源码运行。

- **标准安装包** `AyuanPet-Windows-Setup.exe` 支持「仅为我安装」（无需管理员权限）或「为所有用户安装」，可选创建桌面快捷方式与开机自启。
- **绿色免安装版** `AyuanPet-Windows-Portable.zip` 需要先完整解压，再双击文件夹内的 `阿缘桌宠.exe`。配置默认保存在同目录的 `config/` 文件夹中。

GitHub 的 `Code → Download ZIP` 提供源码，需要自行安装 Python 和依赖。

#### 方式二：从源码运行（Python 3.10+ 64 位，Windows）

> 需要 **64 位** Python。PyQt6 / numpy 没有 32 位 wheel，32 位解释器装不上，这是最常见的「缺少环境」原因。

**一键脚本（推荐）**：在项目目录右键「使用 PowerShell 运行」，或执行：

```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1
```

脚本会依次完成：挑选 Python（优先 3.12/3.13）→ 创建 `.venv` 虚拟环境 → 安装依赖（失败自动换清华镜像重试）→ 运行环境自检。无需管理员权限，也不会污染系统 Python。

**手动安装**：

```powershell
git clone https://github.com/waiter2020/goga-pet.git
cd goga-pet
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py --check   # 环境自检，缺什么会直接告诉你
.\.venv\Scripts\python.exe main.py
```

不想显示控制台黑框，可以双击 `launch_videopet.vbs`（它会优先使用 `.venv` 里的 `pythonw.exe`）。

**只缺依赖、程序起不来？** 先跑自检，它会逐项列出 Python 版本、PyQt6、numpy、Pillow、Qt 平台插件、素材目录、配置写入权限等状态，并给出可执行的修复建议：

```powershell
python main.py --check      # 或 python main.py --doctor
```

#### 方式三：自行打包

```powershell
python -m pip install -r requirements-dev.txt
powershell -ExecutionPolicy Bypass -File packaging/build.ps1
```

打包脚本会自检 PyInstaller 与依赖是否齐全，并在打包完成后用 `--check` / `--selftest` 对产物做冒烟测试，缺资源会直接失败而不是发布一个跑不起来的包。

---

## 和它相处

桌宠默认置顶（可在菜单中关闭），图标位于 Windows 系统托盘或 Mac 菜单栏。**按住桌宠身体**可拖到屏幕任意位置，**右键桌宠**打开设置菜单。

- **陪你打字和用鼠标**：
  - 敲击任意字符键，桌宠会无缝切换到打字状态并弹出彩色小键帽气泡（支持 `Ctrl+` / `Alt+` / `⇧` 组合键显示，气泡可在菜单中开关）。
  - 移动或点击鼠标时，桌宠会切换为滑动鼠标动作；打字优先级严格高于鼠标，不会互相打架。
  - 按下 **Enter 回车键**，触发高优先级的「拍桌」动作，状态机按轮廓帧自然衔接，不瞬移、无鬼影。
- **六套皮肤随时切换**：
  - 内置 **粉色小猪装 (`piggy`)**、**小熊家居服 (`bear`)**、**圣诞红绒连帽 (`christmas`)**、**圣诞毛衣装 (`christmas_sweater`)**、**精英小西装 (`suit`)** 与 **咕嘎大王T恤 (`goga_king`)** 六套高精度抠图透明 WebP 动画皮肤，右键「👕 切换皮肤」即时生效。
- **单击桌宠 → 上下班计时卡片**：
  - 支持 **上班计时**（记录今日已专注时长，可暂停/继续/重置）与 **下班倒计时**（点击时间胶囊自定义下班时间，如 `18:00`），点击左上角太阳/月亮图标一键切换模式。
  - 下班倒计时归零时自动播放 **下班庆祝视频**，随后切换为可爱的 **下班摸鱼睡觉态**（带浮动 `Zzz` 动效），也可随时在右键菜单手动开关。
- **双击桌宠 → 今日待办清单**：
  - 奶油风悬浮待办卡片，支持回车添加任务、勾选完成进度条、双击条目原地编辑、悬停删除，数据自动持久化到本地 `config/todos.json`。
- **自由缩放与置顶**：
  - 右键菜单内置滑块，支持 `140 px ~ 520 px` 实时无级缩放，并支持一键重置到右下角。

---

## Windows 本地打包构建

项目已内置一键打包脚本与 Inno Setup 安装程序配置，Windows 下本地打包只需：

```powershell
python -m pip install -r requirements-dev.txt
powershell -ExecutionPolicy Bypass -File packaging/build.ps1
```

> `requirements.txt` 只装**运行**所需依赖（PyQt6 / numpy / Pillow）；`requirements-dev.txt` 在此基础上追加 PyInstaller 与 opencv（后者只用于 `scripts/` 里重新生成动画素材，运行与打包都不需要它）。

打包完成后会在 `dist/` 下生成：
- `dist/阿缘桌宠/阿缘桌宠.exe`（独立运行目录）
- `dist/AyuanPet-Windows-Portable.zip`（绿色免安装压缩包）

如果本机安装了 [Inno Setup 6](https://jrsoftware.org/isinfo.php)，可继续生成安装程序 `dist/AyuanPet-Windows-Setup.exe`。版本号应与 `main.py` 中的 `APP_VERSION` 一致。

```powershell
iscc /DMyAppVersion=1.9.1 packaging/installer.iss
```

---

## Windows 私人皮肤与本地打包

仓库提供六套公版皮肤。[皮肤制作技能](skills/gogapet-skin/SKILL.md) 记录了写实角色的制作、动作调校和验收流程。私人版的参考照片、角色素材和生成模型保存在本机，仓库和自动发布的成品均不包含这些文件。

准备好花展冬装和六套换装素材后，按[换装与打包](skills/gogapet-skin/references/wardrobe.md)设置路径。构建需要 MSVC x64 编译工具和 Inno Setup 6。

~~~powershell
.\packaging\build.ps1 -Python $py -PrivateSkinDir $base -WardrobeDir $series -IsccPath $iscc
.\tests\check_private_installer.ps1 -RequireWardrobe -IsccPath $iscc
~~~

安装包输出到 `dist-private\阿缘桌宠-安装包.exe`。检查脚本使用临时目录和独立安装标识。覆盖升级时先退出旧版，再选择与原来相同的安装范围和目录，以保留设置和待办。

## 自动化部署说明（参考 KeyCat 发布流程）

本仓库的打包发布和展示页部署使用以下 GitHub Actions 工作流。

1. **Windows 自动打包发布（`.github/workflows/release.yml`）**：
   - 推送任意 `v*` 标签（例如 `git tag v1.9.1 && git push origin v1.9.1`）或在 Actions 页面手动触发。
   - 自动在 `windows-latest` 上执行 PyInstaller 打包、压缩绿色版 `.zip`、用 Inno Setup 生成 `AyuanPet-Windows-Setup.exe`，并自动创建对应版本的 **GitHub Release** 附上两个下载产物。
2. **GitHub Pages 下载展示页（`.github/workflows/pages.yml`）**：
   - 将 `docs/`、`assets/` 或 Pages 工作流的变更推送到 `main` 分支时，自动部署 `docs/` 目录到 GitHub Pages。
   - 在仓库 **Settings → Pages → Build and deployment → Source** 中选择 **GitHub Actions** 即可启用。
3. **[Build macOS DMG](.github/workflows/macos.yml)** 在推送到 `main` 或 `codex/ayuan-desktop-pet` 时构建两种架构的磁盘映像，产物保存在对应的 GitHub Actions 运行记录中。工作流进入默认分支后，有写权限的用户也可[手动运行](https://docs.github.com/zh/actions/managing-workflow-runs/manually-running-a-workflow)。

---

## 项目结构

```text
goga-pet/
├── main.py                     # 程序入口：环境预检 → 单实例互斥锁 → 启动窗口
├── setup.ps1                   # 一键安装：挑 Python、建 .venv、装依赖、跑自检
├── launch_videopet.vbs         # Windows 无黑框启动脚本（优先用 .venv）
├── requirements.txt            # 运行依赖（PyQt6 / numpy / Pillow）
├── requirements-dev.txt        # 开发依赖（+ PyInstaller / opencv）
├── src/
│   ├── env_check.py            # 环境自检：依赖、Qt 插件、资源、配置写入权限
│   ├── mac_input.py            # macOS 鼠标位置和获准后的按键状态
│   ├── video_pet.py            # 桌宠主窗口、有限状态机(FSM)、全局输入轮询与托盘菜单
│   ├── work_timer.py           # 奶油风上下班计时 / 下班倒计时悬浮卡片
│   └── todo_dialog.py          # 奶油风今日待办悬浮清单
├── tests/
│   └── check_blend.py          # 纯 numpy 的帧混合校验（替代原 opencv 实现）
├── assets/
│   ├── app_icon.ico            # 应用与托盘图标
│   ├── offwork.webp            # 下班庆祝动画
│   ├── offwork_sleep.webp      # 下班睡觉静态图
│   └── skins/
│       ├── piggy/              # 粉色小猪装 (idle/typing/mouse/slam/poster + meta.json)
│       └── bear/               # 小熊家居服 (idle/typing/mouse/slam/poster + meta.json)
├── scripts/                    # 视频抠图、透明 WebP 动画生成及私人皮肤导出
├── packaging/
│   ├── build_mac.sh            # 构建 Mac 应用和 DMG
│   ├── build.ps1               # PyInstaller 打包 + 产物冒烟测试 + 压缩脚本
│   └── installer.iss           # Inno Setup Windows 安装包脚本
├── docs/                       # GitHub Pages 静态交互式下载展示页
└── .github/workflows/
    ├── macos.yml               # 构建两种 Mac 芯片的 DMG
    ├── release.yml             # Tag 触发：打包 + 安装包 + 发布 Release
    ├── ci.yml                  # 每个 PR：多版本源码自检 + 打包冒烟测试
    └── pages.yml               # 自动部署 GitHub Pages
```

---

## 常见问题

**部署/运行时提示缺少环境（`ModuleNotFoundError: No module named 'PyQt6'`、`numpy` 等）？**  
先确认依赖装进了**你实际使用的那个解释器**，而不是别的 Python：

```powershell
python -m pip install -r requirements.txt   # 注意是 python -m pip，不是裸 pip
python main.py --check                      # 逐项自检
```

用 `setup.ps1` 或 `.venv` 时，命令要换成 `.\.venv\Scripts\python.exe -m pip ...` / `.\.venv\Scripts\python.exe main.py --check`。`--check` 会把缺失的包、Qt 平台插件、素材目录、配置写入权限一次列清并给出修复命令。

**`Could not find a version that satisfies the requirement PyQt6`？**  
两种原因：① 装的是 **32 位** Python（PyQt6 / numpy 没有 32 位 wheel）；② Python 版本不在 wheel 支持范围内。装 64 位的 **Python 3.12** 最稳，然后 `setup.ps1 -Recreate` 重建虚拟环境。

**`qt.qpa.plugin: Could not find the Qt platform plugin "windows"`？**  
打包产物缺 `platforms/qwindows.dll`，或系统设置了 `QT_QPA_PLATFORM`/`QT_PLUGIN_PATH` 指向别处。先清掉这两个环境变量再运行；使用成品包时，在程序目录运行 `.\阿缘桌宠.exe --check`，在数据目录查看 `env-check.txt`。

**双击后没反应/闪退？**  
程序会把未捕获异常写到 `logs/goga-crash.log`（默认在程序目录，程序目录不可写时保存在 `%LOCALAPPDATA%\GogaPet\logs\`）。从源码运行时可用 `python main.py` 查看输出。使用成品包时，在程序目录运行 `.\阿缘桌宠.exe --selftest`，在数据目录查看 `self-test.txt`。

**装到 `Program Files` 后设置不保存？**  
程序目录不可写时会自动把 `settings.json` / `todos.json` 回退到 `%LOCALAPPDATA%\GogaPet\config\`，`--check` 里会显示实际使用的数据目录。安装包默认「仅为我安装」，装到 `%LOCALAPPDATA%\Programs`，一般没有这个问题。

**运行安装包时提示 Windows 已保护你的电脑（SmartScreen）？**  
个人开源项目未购买商业代码签名证书，首次运行可能被 SmartScreen 拦截。点击「更多信息 → 仍要运行」即可；若不放心，可以直接审阅源码并按上方步骤从源码运行或自行打包。

**玩某些游戏时桌宠对按键没反应？**  
部分游戏以管理员身份运行，Windows UIPI 机制会隔离普通权限进程对高权限窗口的全局按键检测。以管理员身份运行 `阿缘桌宠.exe` 即可恢复响应；独占全屏游戏会覆盖置顶窗口，建议将游戏设为「无边框窗口」模式。

**它会记录我打的字或者联网上传数据吗？**  
不会。桌宠在本地根据按键和鼠标状态切换动画、绘制瞬时键帽气泡。Windows 使用 `GetAsyncKeyState` 和 `GetCursorPos`，Mac 通过 Qt 获取指针位置，经授权后通过 Core Graphics 查询按键状态。桌宠不会保存或上传这些输入记录。

---

## 致谢与开源许可

- 阿缘桌宠基于 [zhx-ic 的咕咕嘎嘎视频桌宠（GogaPet）](https://github.com/zhx-ic/goga-pet) 开发，感谢原作者和贡献者。
- 桌面交互灵感与发布/展示方式参考了优秀的桌面宠物项目 [ElloboDK/KeyCat](https://github.com/ElloboDK/KeyCat)。
- 本项目代码采用 [MIT License](LICENSE) 开源，欢迎 Star、Issue 与 PR！
