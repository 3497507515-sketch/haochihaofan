# 好好吃饭——一个懂你的家庭食谱

面向中国家庭的菜谱网站：家里有什么食材，就能搜出能做的菜；家人可以点菜、投票，掌勺的人照着排期做；每道菜还能估算成本、看营养，帮一家人把饭吃明白。

**在线体验**：https://haochi-haofan-dj8fkuyb56h.qoder.zone/

**使用教程**：[docs/使用教程.md](docs/使用教程.md)（写给家人的图文版：注册、搜菜、点菜、健康计划）

## 界面一览

| 按食材搜菜（能做 / 差一点就能做） | 食材与厨具（忌口与厨具过滤） |
|---|---|
| ![搜菜](docs/images/search.png) | ![食材与厨具](docs/images/pantry.png) |

| 家庭点菜与投票 | 饮食记录与营养进度 |
|---|---|
| ![家庭点菜](docs/images/family.png) | ![饮食记录](docs/images/food-log.png) |

![AI 推荐](docs/images/ai-recommend.png)

*AI 推荐：按目标、剩余热量和口味挑菜*

## 功能

- **按食材搜菜**：输入手边食材，分两档返回——「能做」（主料齐全）和「差一点就能做」（只缺 1–2 样辅料，并标出缺什么）；忌口食材直接过滤，口味、难度、用时可叠加筛选。
- **1023 道菜谱**：373 道图文菜谱（食材用量、步骤齐全）+ 650 道视频菜谱（带视频链接），覆盖家常中餐与西餐。
- **家庭点菜**：家人加入同一个家庭后可以发「我想吃」、投票，创建者（掌勺的人）定截止时间并排期到具体日期，采购清单自动合并。
- **健康计划**：按身高、体重、目标（减脂/增肌/维持）算每日热量与三大营养素，生成 7 天 21 餐计划并推荐菜品。
- **菜价与成本**：手工基准价表 + 每日自动更新的全国蔬菜/肉蛋均价，估算每道菜的食材成本，看涨跌。
- **账号体系**：自选用户名密码注册（无需手机号），可选填备用邮箱。

## 技术栈

- 后端：Python + FastAPI，数据库 SQLite
- 前端：Vue 3 + Vite
- 部署：后端跑在云服务器（uvicorn + nginx 反向代理），前端静态托管；菜价由定时任务每天自动更新

## 目录结构

```
haochihaofan/
├── backend/
│   ├── app/
│   │   ├── main.py               # API 入口
│   │   ├── search.py             # 食材搜菜（能做/差一点）
│   │   ├── family_features.py    # 家庭、点菜、投票、排期
│   │   ├── health.py             # 健康档案、热量与餐单计划
│   │   ├── pricing.py            # 菜价与成本估算
│   │   ├── auth.py               # 注册登录与令牌
│   │   └── db.py                 # 数据库结构
│   ├── requirements.txt
│   └── test_*.py                 # 接口测试脚本
├── frontend/
│   └── src/
│       ├── components/           # 搜菜、菜谱详情、家庭、健康等页面
│       └── localEngine.js        # 前端本地搜菜引擎（离线兜底）
├── scripts/
│   ├── parse_recipes.py          # 菜谱数据解析
│   ├── import_cook.py            # 视频菜谱导入
│   ├── backfill_nutrition.py     # 营养数据回填
│   └── update_prices.py          # 菜价每日自动更新
└── data/
    ├── recipes.json              # 1023 道菜谱数据
    ├── prices.json               # 食材价格表
    └── pick_tips.json            # 挑菜小贴士
```

## 本地启动

### 后端

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

首次启动会自动建库（SQLite，生成在 `data/` 下）。

### 前端

```bash
cd frontend
npm install
npm run dev
```

前端默认连本地后端接口；部署时通过构建变量 `VITE_API_BASE` 指定接口地址。

## 数据来源

- 图文菜谱来源于开源项目 [HowToCook](https://github.com/Anduin2017/HowToCook)，解析整理后存于 `data/recipes.json`。
- 视频菜谱整理自公开视频菜谱合集，条目内保留原视频链接。
- 菜价均价来自公开的全国农产品价格公报，每日自动抓取更新。

## 说明

本仓库不包含运行数据库（账号与家庭数据），克隆后首次启动会自动建空库，菜谱数据随仓库提供。
