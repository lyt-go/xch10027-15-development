# 海洋环境监测数据分析系统

海洋学家、监测工程师和数据分析师共同管理海洋监测站点，记录水质与生物多样性数据，分析生态环境变化趋势后按监测周期编制评估报告。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/routers/benthos_lab.py  实验室结果回填/样本档案/凭据/评估复核接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/benthos_lab.py  回填、凭据签发与评估复核领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── scripts/verify_benthos_lab.py  实验室回填验收脚本（需后端已启动）
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 站点登记 | `station_register` | 监测站点 | 站点编号、站点名称、所属海域 |
| 水质监测 | `water_quality` | 水质数据 | 监测站点、水温读数、盐度读数 |
| 浮游生物调查 | `plankton_survey` | 浮游生物记录 | 调查站点、网具型号、采样深度 |
| 底栖生物调查 | `benthos_survey` | 底栖生物记录 | 调查站点、底质类型、采样工具 |
| 沉积物分析 | `sediment_analysis` | 沉积物样品 | 采样站点、采样深度、粒度组成 |
| 营养盐监测 | `nutrient_monitor` | 营养盐数据 | 监测站点、硝酸盐浓度、磷酸盐浓度 |
| 赤潮预警 | `red_tide_alert` | 赤潮记录 | 发生海域、优势藻种、藻密度 |
| 海气观测 | `meteorological_obs` | 气象数据 | 观测站点、风速读数、风向数据 |
| 海流测量 | `current_measure` | 海流数据 | 测量站点、流速数据、流向数据 |
| 生物多样性评估 | `biodiversity_index` | 评估记录 | 评估区域、Shannon指数、Simpson指数 |
| 污染源排查 | `pollution_source` | 排查记录 | 排查区域、污染类型、疑似来源 |
| 栖息地制图 | `habitat_map` | 栖息地图层 | 图层名称、覆盖海域、底质类型 |
| 设备部署 | `equipment_deploy` | 设备记录 | 设备编号、设备类型、部署站点 |
| 数据校准 | `data_calibration` | 校准记录 | 仪器编号、校准项目、标准值 |
| 调查航次 | `research_voyage` | 航次档案 | 航次编号、调查海域、起止日期 |
| 模型模拟 | `model_simulation` | 模拟记录 | 模拟主题、模型类型、输入参数 |
| 评价报告 | `assessment_report` | 报告档案 | 报告标题、监测周期、评价海域 |
| 协作单位 | `cooperation_unit` | 协作档案 | 单位名称、协作内容、协作周期 |

## 实验室结果回填与物种回填凭据

底栖生物调查支持逐条登记；在此之上新增「实验室结果回填」入口（底栖生物调查页面板），
实验员提交底栖检测文件（CSV：`调查站点,样号,份别,物种名称,个体计数`）后：

- **对号写回**：只有 调查站点+样号+份别（主样/复份）对得上的行才写回那份原样；
  另一个站的同号样本（如东海监测站B2的 b_52）天然隔离，未命中的行只登记不写回、不新建。
- **文件去重**：同一份文件按内容指纹归档一次；重复提交不再新增底栖档案，也不再累计同一份计数。
- **来源历史**：每次真实改类都在样本上追加来源历史（哪份文件、何时、由什么改成什么）。
- **物种回填凭据**：回填改动送审中（已评估）评估的参与样本时自动签发凭据，
  评估人员从生物多样性评估页打开评估详情，按凭据复核原始样本，结论为「可继续核验」或「需重开」；
  同站复份不因主样改类而退出评估。
- **审批资格**：存在未重新送审的回填改类时，「复核通过」被拦截；
  申请重算→重新提交评估（重打计算快照，历史快照保留当时来源）后凭据转为已核验，方可复核通过。

接口（先于通用资源路由注册）：

| 接口 | 说明 |
| --- | --- |
| `POST /api/benthos-lab/backfill` | 提交检测文件回填（文件名称/提交人/文件内容） |
| `GET /api/benthos-lab/files` | 回填文件档案 |
| `GET /api/benthos-lab/samples` | 底栖样本档案（含来源历史） |
| `GET /api/benthos-lab/credentials` | 物种回填凭据 |
| `GET /api/benthos-lab/assessments/{id}/review?凭据编号=` | 评估复核视图：参与计算的物种、凭据核对、同站复份原值、审批资格 |

示例数据：评估 `A50`（已受理，送审快照含 b_52 主样 甲物种=彩虹明樱蛤×6）；
回填 `黄海监测站A1,b_52,主样,菲律宾蛤仔,6`（乙物种）即可走通「改类→凭据→需重开→重送审→复核通过」全流程。
验收：`python3 scripts/verify_benthos_lab.py`（先启动后端）。

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
