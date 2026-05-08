# 艾玛桌宠

这是一个 Windows 原生桌宠。当前版本使用 Python + pywin32 + Pillow，不再依赖 Electron。

## 运行

```powershell
python desktop_pet.py
```

## 功能

- 使用 `assets/aima_background_removed.png` 作为透明桌宠形象。
- 只有图片非透明区域会接收鼠标，透明区域不会挡住浏览器点击。
- 左键按住可拖拽，拖到屏幕边缘时会自动限制在工作区内。
- 右键桌宠可打开菜单：随机走动、特殊事件、立即触发特殊事件、窗口置顶、隐藏、退出。
- 托盘图标支持显示、隐藏、退出。
- 特殊事件会控制浏览器窗口：跳上边框、边框走动、推窗口、拉窗口、轻晃窗口、探头。

## 打包

```powershell
pyinstaller --noconsole --onefile --icon assets/aima-icon.ico desktop_pet.py
```

## 依赖

```powershell
pip install -r requirements.txt
```

目标平台是 Windows。
