"""生物多样性评估领域服务：整合浮游生物、底栖生物、沉积物数据计算多样性指数。

送审（提交评估）时对评估区域的底栖样本打计算快照；实验室回填改动送审中评估的
参与样本后会签发物种回填凭据，复核通过前必须满足审批资格（无未重新送审的改类）。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.services import benthos_lab
from app.services.base import BaseModuleService
from app.services.cross_module import CrossModule
from app.store import store


class BiodiversityIndexService(BaseModuleService):
    MODULE = "biodiversity_index"
    ENTITY = "评估记录"
    OPERATION_TERM = "提交评估"
    ACTION_HOLD = None
    LIST_FIELDS = ["评估编号", "评估区域", "Shannon指数", "Simpson指数", "物种丰富度", "均匀度指数", "评估人", "评估日期", "备注说明"]
    REQUIRED_FIELDS = ["评估区域", "Shannon指数", "Simpson指数"]
    STATUS_ORDER = ["待评估", "已评估", "已复核", "需重算"]
    ACTION_RULES = {"提交评估": "已评估", "复核通过": "已复核", "申请重算": "需重算"}
    NEGATIVE_ACTIONS = []

    def run_action(self, entry_id: int, action: str):
        # 送审要打样本快照、复核要核验凭据、联动评价报告，需同事务锁定相关模块。
        with store.edit(self.MODULE, benthos_lab.CREDENTIAL_MODULE,
                        benthos_lab.SAMPLE_MODULE, "assessment_report"):
            return self._run_action(entry_id, action)

    def _create_entry(self, values: dict[str, Any]):
        entry, missing = super()._create_entry(values)
        if entry is not None and not str(entry.get("评估编号") or "").strip():
            entry["评估编号"] = f"A{50 + int(entry['id'])}"
        return entry, missing

    def _run_action(self, entry_id: int, action: str):
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if action == "提交评估" and entry.get("status") not in ("待评估", "需重算"):
            return None, f"当前状态为「{entry.get('status')}」，仅待评估/需重算可提交送审"
        if action == "复核通过":
            eligibility = benthos_lab.approval_eligibility(entry)
            if not eligibility["可复核通过"]:
                return None, f"审批资格不足：{eligibility['原因']}"
        return super()._run_action(entry_id, action)

    def _on_status_change(self, entry_id: int, action: str, target: str) -> None:
        if target == "已评估":
            self._snapshot_on_submit(entry_id)
        if target == "已复核":
            entry = store.find(self.MODULE, entry_id)
            if entry:
                area = entry.get("评估区域", "")
                for r in store.rows("assessment_report"):
                    if r.get("评价海域") == area and r.get("status") in ("编写中",):
                        r["status"] = "已提交"
                        r["pending"] = False

    def _snapshot_on_submit(self, entry_id: int) -> None:
        """送审快照：记录当时参与计算的底栖样本，并把已核验的凭据归档。"""
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return
        previous = entry.get("计算快照")
        if previous:
            entry.setdefault("快照历史", []).append(previous)
        area = entry.get("评估区域", "")
        samples = [
            {"样号": s.get("样号"), "份别": s.get("份别"),
             "物种名称": s.get("物种名称"), "个体计数": str(s.get("个体计数"))}
            for s in store.rows(benthos_lab.SAMPLE_MODULE)
            if s.get("调查站点") == area
        ]
        entry["计算快照"] = {
            "来源时间": datetime.now().isoformat(timespec="seconds"),
            "样本": samples,
        }
        for cred in store.rows(benthos_lab.CREDENTIAL_MODULE):
            if cred.get("评估id") == entry_id and cred.get("status") == "待核验":
                cred["status"] = "已核验"
                cred["pending"] = False

    def list_entries(self, *, filters=None, keyword=None, status=None, page=1, size=20):
        items, total = super().list_entries(filters=filters, keyword=keyword, status=status, page=page, size=size)
        for item in items:
            area = item.get("评估区域", "")
            plankton = [r for r in store.rows("plankton_survey") if area in r.get("调查站点", "")]
            benthos = [r for r in store.rows("benthos_survey") if area in r.get("调查站点", "")]
            sediment = [r for r in store.rows("sediment_analysis") if area in r.get("采样站点", "")]
            assessment = [r for r in store.rows("assessment_report") if area in r.get("评价海域", "")]
            item["_link_plankton"] = len(plankton)
            item["_link_benthos"] = len(benthos)
            item["_link_sediment"] = len(sediment)
            item["_link_assessment"] = len(assessment)
            item["_input_ready"] = len(plankton) > 0 and len(benthos) > 0 and len(sediment) > 0
            pending_credentials = [
                c for c in store.rows(benthos_lab.CREDENTIAL_MODULE)
                if c.get("评估id") == item.get("id") and c.get("status") == "待核验"
            ]
            item["_link_credential"] = len(pending_credentials)
        return items, total

    def cross_module_snapshot(self) -> dict:
        return {
            "regions": [r.get("评估区域") for r in store.rows(self.MODULE)],
            "regions_with_full_data": len([r for r in store.rows(self.MODULE)
                                           if r.get("Shannon指数") and float(str(r.get("Shannon指数", "0") or "0")) > 0]),
        }
