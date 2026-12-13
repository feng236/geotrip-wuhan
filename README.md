# 智迹·武汉（GeoTrip-Wuhan）

基于 FastAPI + PostgreSQL/PostGIS + Vue 3 + 高德 LBS + 大模型的武汉旅游行程规划系统。

## 快速启动

### 1. 环境配置
复制 `.env.example` 为 `.env`，填入数据库连接、高德 Key 与大模型 API Key。

### 2. 初始化数据库（PostgreSQL 16 + PostGIS 3.4）
依次执行 `db/01_init_schema.sql`、`db/02_seed_wuhan_zones.sql`，再导入景点数据与底图：
```powershell
python db/03_seed_wuhan_pois.py
python db/export_vector_map.py
```

### 3. 启动后端（端口 8000）
```powershell
cd backend
pip install -r requirements.txt
cd ..
uvicorn app.main:app --app-dir backend --reload --port 8000
```

### 4. 启动前端
```powershell
cd frontend
npm install
npm run dev
```

### 5. 运行测试
```powershell
cd frontend && npm test
```
