# Pocketmon Black Shadow Private Refresh Toolkit

本项目是一个**私用画质/素材翻新管线**，只处理你自己合法拥有的本地 APK/ROM/素材文件。它不会搜索、下载、分发或绕过授权获取任何游戏包。

## 快速开始

1. 把你自备的源文件放到 `source/`，或把只读解包结果放到 `extracted/`。
2. 识别源文件类型：

   ```powershell
   python -m asset_pipeline classify source\your-file.apk
   ```

3. 记录 hash 和用途到 `manifest.json`：

   ```powershell
   python -m asset_pipeline manifest add source\your-file.apk --declared-use self-owned-private
   ```

4. 扫描是否有 APK/ROM/拆包产物放在不应提交的位置：

   ```powershell
   python -m asset_pipeline audit .
   ```

5. 优先生成游戏内画质 profile：

   ```powershell
   python -m asset_pipeline graphics-profile --apk-dir .\kdygqhdmypjb --package gba.kdygqhdmy15
   ```

   输出会放到 `artifacts/private/graphics-quality/`，包含推荐的 SharedPreferences XML、ADB 命令说明和画质报告。

6. 对截图或导出的素材做 AI 放大时，把原始导出放在 `assets/raw/`，把输出放在 `assets/upscaled/`。这些目录默认不进版本控制。

## 合规边界

- 不提交、不发布完整 APK/ROM、拆包内容、原素材或 AI 放大后的版权派生素材。
- `manifest.json` 只记录路径、hash、文件大小、识别类型、处理参数和备注，不复制文件内容。
- 若源文件是 GBA ROM，优先用模拟器渲染倍率、滤镜、截图增强或自用重制壳；不要默认尝试把高清素材直接塞回 ROM。

## 常用命令

```powershell
python -m unittest discover -s tests
python -m asset_pipeline classify .\kdygqhdmypjb
python -m asset_pipeline hash .\kdygqhdmypjb.zip
python -m asset_pipeline graphics-profile --apk-dir .\kdygqhdmypjb --package gba.kdygqhdmy15
python -m asset_pipeline audit .
```
