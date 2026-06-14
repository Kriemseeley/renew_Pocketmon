# 私用画质翻新工作流

## 1. 源文件识别

先用 `python -m asset_pipeline classify <path>` 判断输入属于哪类：

- `android_apk`：压缩格式 APK，可能包含安卓资源或模拟器壳。
- `unpacked_apk`：已解包 APK 目录。
- `gba_rom` / `gameboy_rom`：掌机 ROM 文件。
- `zip_archive` / `unknown_file`：需要人工确认的普通归档或文件。

如果识别结果显示 `emulator_shell_candidate: true`，说明它可能是“安卓模拟器壳 + 内置 ROM/数据容器”。这时默认只做私用识别和外部画质增强，不做绕过或重新分发。

## 2. Manifest 记录

每个自备源文件都用 manifest 记录 hash：

```powershell
python -m asset_pipeline manifest add source\your-file.apk --declared-use self-owned-private
```

记录内容包括相对路径、SHA-256、大小、识别类型和处理参数占位，不包含源文件内容。

## 3. 无侵入增强优先

优先级：

1. 生成游戏内画质 profile：

   ```powershell
   python -m asset_pipeline graphics-profile --apk-dir .\kdygqhdmypjb --package gba.kdygqhdmy15
   ```

2. 在应用的视频设置里优先开启 OpenGL、Linear filtering，并把 Max frame skips 设为 0。
3. 如果你自己安装兼容 shader pack，再从应用内选择 GLSL shader；没有 shader pack 时保留 `shader=none`。
4. 模拟器整数倍率、截图采样、外部 AI 放大作为第二层增强。
5. 截图或导出素材进入 `assets/raw/`，用 Upscayl/chaiNNer/Real-ESRGAN 放大到 `assets/upscaled/`。
6. 只有 APK 明确使用普通图片资源，且仅自用测试时，才考虑资源替换。

当前 APK 暴露的视频偏好键包括 `enableGl`、`linearFiltering`、`maxFrameSkips`、`shader`、`screenSize`、`stretchToFit`。`screenSize` 和 `stretchToFit` 的安全枚举值尚未解码，因此默认不自动改。

## 4. 回归检查

固定至少六张对比截图：

- 标题画面
- 主地图
- 战斗画面
- 菜单
- 背包
- 精灵状态页

自测启动、存档/读档、战斗、地图切换、菜单操作、音频播放和不同分辨率缩放。
