# MeinMSC

基于浏览器的古典音乐可视化与发现平台。搜索、播放、可视化 MIDI 文件，支持实时钢琴瀑布流、键盘动画、乐谱显示、AI 智能推荐和交互式作曲家世界地图。

![License](https://img.shields.io/badge/license-MIT-blue?style=flat-square)
![Python](https://img.shields.io/badge/python-3.11+-blue?style=flat-square)
![Vue](https://img.shields.io/badge/vue-3-green?style=flat-square)

## 功能

**播放与可视化**
- 实时钢琴瀑布流，不同音轨不同颜色，带粒子特效
- 动态键盘，音符实时高亮
- 多色波形显示
- 乐谱视图（与播放同步）
- AI 生成封面画作（油画、水彩、赛博朋克等多种风格）
- 高品质模式 — 服务端 SoundFont 渲染，音质媲美录音室

**搜索与发现**
- 智能搜索：FTS5 全文检索 + LLM 意图提取（支持任意语言）
- 问答模式 — 描述心情，获取 AI 个性化推荐
- 相似推荐 — 基于 768 维音频特征向量的余弦相似度搜索
- 音乐地图 — 450+ 位作曲家按出生地标注，支持时间轴动画

**曲库管理**
- 按作曲家、时代、乐器、合集浏览
- 播放列表、收藏夹、播放历史
- 上传自己的 MIDI 文件
- 从本地目录批量导入

## 快速开始

### 环境要求

- [Python 3.11+](https://www.python.org/)
- [uv](https://docs.astral.sh/uv/)（Python 包管理器）
- [Node.js 18+](https://nodejs.org/)
- [FluidSynth](https://www.fluidsynth.org/)（可选 — 高品质模式需要）

### 安装

```bash
# 克隆
git clone https://github.com/stars1210JasonHe/meinmsc.git
cd meinmsc

# 安装 Python 依赖
uv sync

# 安装前端依赖
cd frontend && npm install && cd ..

# 配置
cp .env.example .env
# 编辑 .env 填入你的 API 密钥（全部可选）

# 初始化数据库
uv run python scripts/init_db.py

# 下载示例 MIDI 文件（约 30 首公版古典名曲）
uv run python scripts/download_demo_midi.py

# 构建前端
cd frontend && npm run build && cd ..

# 启动
uv run uvicorn api.main:app --host 0.0.0.0 --port 8000
```

打开 http://localhost:8000

### 上传自己的 MIDI

点击顶栏的 **Upload** 按钮，或将 `.mid` 文件放入 `data/output_midi/` 后运行：

```bash
uv run python scripts/import_library.py data/output_midi/
```

## API 密钥（全部可选）

MeinMSC 无需任何 API 密钥即可使用 — 搜索、播放、可视化均可正常运行。API 密钥用于解锁额外功能：

| 密钥 | 功能 | 获取地址 |
|------|------|----------|
| `OPENAI_API_KEY` | 问答模式（AI 推荐）、背景信息 | [platform.openai.com](https://platform.openai.com/api-keys) |
| `GOOGLE_API_KEY` | AI 封面画作生成 | [aistudio.google.com](https://aistudio.google.com/apikey) |
| `GOOGLE_MAPS_API_KEY` | 音乐地图探索 | [console.cloud.google.com](https://console.cloud.google.com/apis/credentials) |

## 高品质模式配置

高品质模式通过 FluidSynth 和 SoundFont 渲染 MIDI，获得专业级音质。

1. 安装 FluidSynth：
   - **Windows：** 从 [github.com/FluidSynth/fluidsynth/releases](https://github.com/FluidSynth/fluidsynth/releases) 下载，将 `bin/` 添加到 PATH
   - **macOS：** `brew install fluidsynth`
   - **Linux：** `sudo apt install fluidsynth`

2. 下载 SoundFont（`.sf2` 文件）放入 `soundfonts/default.sf2`：
   - [FluidR3_GM](https://github.com/urish/cinto/blob/master/FluidR3_GM.sf2)（约 140MB，推荐）
   - [MuseScore_General](https://ftp.osuosl.org/pub/musescore/soundfont/MuseScore_General/MuseScore_General.sf2)（约 200MB，音质更好）

## 技术栈

- **后端：** Python, FastAPI, SQLite, FTS5
- **前端：** Vue 3, Vite, Pinia
- **音频：** Tone.js（浏览器端）, FluidSynth（高品质模式）
- **AI：** OpenAI GPT-4.1（推荐）, Google Gemini（封面画作）
- **特征向量：** CLaMP3 768 维 MIDI 音频嵌入
- **地图：** Google Maps JavaScript API

## 项目结构

```
meinmsc/
├── api/                    # FastAPI 后端
│   ├── routes/             # API 接口
│   ├── services/           # 业务逻辑
│   └── workers/            # 后台任务
├── frontend/               # Vue 3 前端
│   └── src/
│       ├── components/     # Vue 组件
│       ├── lib/            # Canvas 渲染器（瀑布流、键盘、波形）
│       └── stores/         # Pinia 状态管理
├── scripts/                # 工具脚本
├── data/                   # 数据库 + MIDI 文件
└── soundfonts/             # SoundFont 音色库
```

## 许可证

MIT — 见 [LICENSE](LICENSE)

## 作者

**贺冶秋** — 独立开发者

- GitHub: [stars1210JasonHe](https://github.com/stars1210JasonHe)
- 邮箱: heyeqiu1210@gmail.com
- LinkedIn: [yeqiu-he](https://www.linkedin.com/in/yeqiu-he-8b8171246/)
