# 嵌套展开对抗台（cc-nestpack-lab）

系统与存储 · 嵌套容器展开对抗。主链是包册、外层嗅探、嵌套展开、深度闸、内层核验、展开对抗报告、封存放行。

## 登录

- 地址：http://127.0.0.1:15500/login
- 值班写口：admin / 123456
- 只读观察：observer / 123456

## 页面

包册登记 → 外层嗅探 → 嵌套展开 → 深度闸 → 内层对象核验 → 展开对抗报告 → 封存放行

右侧苔绿抽屉切换七个页面，不是左侧轨，也不是底栏。

## 试档

`backend/fixtures` 里有正常包、嵌套过深、内层伪装、外层未闭、循环嵌套。容器标记是 `NEST1`。

## 本地

```powershell
cd backend
$env:PYTHONPATH = (Get-Location).Path
$env:NESTPACK_DATA = "$pwd\..\data"
python -m pytest ..\tests -q
```

## 容器

```powershell
docker compose up -d --build
```

端口 15500。技术栈是 Sanic，多 HTML 真翻页，SQLite。
