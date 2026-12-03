"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import benthos_lab, resource, analysis, stats

# benthos_lab 的固定前缀 /api/benthos-lab 必须先于 resource 的 /api/{module} 注册。
ROUTERS = [benthos_lab, resource, analysis, stats]