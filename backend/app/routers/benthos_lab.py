"""实验室结果回填接口：检测文件回填、样本/文件/凭据查询、评估复核视图。

注意：本路由必须先于通用资源路由注册，否则 /api/benthos-lab/* 会被
/api/{module}/{entry_id} 动态路径抢先匹配。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services import benthos_lab

router = APIRouter(prefix="/api/benthos-lab", tags=["实验室结果回填"])


class BackfillPayload(BaseModel):
    文件名称: str = ""
    提交人: str = ""
    文件内容: str = Field(default="", description="CSV文本，表头：调查站点,样号,份别,物种名称,个体计数")


@router.post("/backfill")
def submit_backfill(payload: BackfillPayload) -> dict[str, Any]:
    """实验室结果回填：把检测文件中对得上 站+样号+份别 的行写回原样。"""
    return benthos_lab.submit_backfill(payload.文件名称, payload.提交人, payload.文件内容)


@router.get("/files")
def list_backfill_files() -> dict[str, Any]:
    """回填文件档案：每份文件只归档一次，重复提交不会新增。"""
    files = benthos_lab.list_files()
    return {"items": files, "total": len(files)}


@router.get("/samples")
def list_benthos_samples(
    调查站点: str | None = Query(default=None),
    样号: str | None = Query(default=None),
) -> dict[str, Any]:
    """底栖样本档案：当前分类与计数，附完整来源历史。"""
    samples = benthos_lab.list_samples(调查站点, 样号)
    return {"items": samples, "total": len(samples)}


@router.get("/credentials")
def list_credentials(
    评估id: int | None = Query(default=None),
) -> dict[str, Any]:
    """物种回填凭据：回填改动送审中评估的参与样本时签发。"""
    credentials = benthos_lab.list_credentials(评估id)
    return {"items": credentials, "total": len(credentials)}


@router.get("/assessments/{entry_id}/review")
def assessment_review(
    entry_id: int,
    凭据编号: str | None = Query(default=None),
) -> dict[str, Any]:
    """评估复核视图：参与计算的物种、凭据核对、同站复份原值、审批资格。"""
    review = benthos_lab.assessment_review(entry_id, 凭据编号)
    if review is None:
        raise HTTPException(status_code=404, detail=f"评估记录 {entry_id} 不存在或已归档")
    return review
