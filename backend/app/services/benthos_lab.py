"""实验室结果回填领域服务：底栖检测文件回填分类、样本档案、物种回填凭据与评估复核。

业务规则：
- 回填文件按 调查站点+样号+份别 定位唯一原样，只对得上的行写回那份原样；
  另一个站的同号样本（如东海监测站B2的b_52）天然隔离，未命中的行只登记不写回。
- 同一份文件按内容指纹去重：重复提交不再新增底栖档案，也不再累计同一份计数。
- 每次真实改类都在样本上追加来源历史，并对送审中（已评估）且快照含该样本的评估
  签发/更新物种回填凭据，供评估人员从生物多样性评估复核原始样本。
"""
from __future__ import annotations

import csv
import hashlib
import io
from datetime import datetime
from typing import Any

from app.store import store

SAMPLE_MODULE = "benthos_sample"
FILE_MODULE = "lab_backfill_file"
CREDENTIAL_MODULE = "species_backfill_credential"
ASSESSMENT_MODULE = "biodiversity_index"

CSV_HEADER = ["调查站点", "样号", "份别", "物种名称", "个体计数"]
# 送审中状态：该状态下的评估快照若被回填改动，需要凭据核对。
REVIEWING_STATUS = "已评估"


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _next_code(rows: list[dict], field: str, prefix: str) -> str:
    numbers = []
    for row in rows:
        code = str(row.get(field, ""))
        if code.startswith(prefix):
            try:
                numbers.append(int(code[len(prefix):]))
            except ValueError:
                continue
    return f"{prefix}{(max(numbers, default=0) + 1):04d}"


def _normalize_content(content: str) -> str:
    """统一换行、去掉空白行和单元格首尾空格，让同一份文件重传得到同一指纹。"""
    lines = []
    for raw in content.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        cells = [cell.strip() for cell in raw.split(",")]
        if any(cells):
            lines.append(",".join(cells))
    return "\n".join(lines)


def _fingerprint(content: str) -> str:
    return hashlib.sha256(_normalize_content(content).encode("utf-8")).hexdigest()


def _parse_rows(content: str) -> tuple[list[dict[str, str]], list[str]]:
    """解析CSV内容，返回 (数据行, 错误列表)。表头必须是规定的五列。"""
    errors: list[str] = []
    reader = csv.reader(io.StringIO(_normalize_content(content)))
    rows = [[cell.strip() for cell in line] for line in reader if any(cell.strip() for cell in line)]
    if not rows:
        return [], ["文件内容为空"]
    if rows[0] != CSV_HEADER:
        return [], [f"表头应为：{','.join(CSV_HEADER)}"]
    data: list[dict[str, str]] = []
    for index, cells in enumerate(rows[1:], start=2):
        if len(cells) != len(CSV_HEADER):
            errors.append(f"第{index}行列数不符（应为{len(CSV_HEADER)}列），已跳过")
            continue
        row = dict(zip(CSV_HEADER, cells))
        if row["份别"] not in ("主样", "复份"):
            errors.append(f"第{index}行份别「{row['份别']}」应为 主样/复份，已跳过")
            continue
        if not row["调查站点"] or not row["样号"] or not row["物种名称"]:
            errors.append(f"第{index}行调查站点/样号/物种名称不能为空，已跳过")
            continue
        row["行号"] = str(index)
        data.append(row)
    return data, errors


def _find_sample(station: str, sample_no: str, part: str) -> dict | None:
    for sample in store.rows(SAMPLE_MODULE):
        if (sample.get("调查站点") == station and sample.get("样号") == sample_no
                and sample.get("份别") == part):
            return sample
    return None


def _snapshot_samples(entry: dict) -> list[dict]:
    snapshot = entry.get("计算快照") or {}
    return list(snapshot.get("样本") or [])


def _issue_credentials(sample: dict, old: dict[str, str], new: dict[str, str],
                       file_code: str, issued_at: str) -> list[str]:
    """样本被回填改类后，给送审中且快照包含该样本的评估签发/更新凭据。"""
    issued: list[str] = []
    credentials = store.rows(CREDENTIAL_MODULE)
    for assessment in store.rows(ASSESSMENT_MODULE):
        if assessment.get("status") != REVIEWING_STATUS:
            continue
        hit = next(
            (s for s in _snapshot_samples(assessment)
             if s.get("样号") == sample.get("样号") and s.get("份别") == sample.get("份别")),
            None,
        )
        if hit is None:
            continue
        if (hit.get("物种名称"), str(hit.get("个体计数"))) == (new["物种名称"], str(new["个体计数"])):
            continue  # 快照与回填结果一致，不算改动评估依据
        existing = next(
            (c for c in credentials
             if c.get("评估id") == assessment.get("id")
             and c.get("样号") == sample.get("样号")
             and c.get("份别") == sample.get("份别")
             and c.get("status") == "待核验"),
            None,
        )
        if existing is not None:
            existing.update({
                "回填物种": new["物种名称"], "回填补数": str(new["个体计数"]),
                "来源文件编号": file_code, "签发时间": issued_at,
            })
            issued.append(existing["凭据编号"])
            continue
        code = _next_code(credentials, "凭据编号", "RF-")
        credentials.append({
            "id": max((int(c.get("id", 0)) for c in credentials), default=0) + 1,
            "status": "待核验", "pending": True, "abnormal": False,
            "凭据编号": code,
            "评估id": assessment.get("id"),
            "评估编号": assessment.get("评估编号", ""),
            "调查站点": sample.get("调查站点"),
            "样号": sample.get("样号"), "份别": sample.get("份别"),
            "送审物种": hit.get("物种名称"), "送审计数": str(hit.get("个体计数")),
            "回填物种": new["物种名称"], "回填补数": str(new["个体计数"]),
            "原物种": old["物种名称"], "原计数": str(old["个体计数"]),
            "来源文件编号": file_code, "签发时间": issued_at,
        })
        issued.append(code)
    return issued


def submit_backfill(file_name: str, submitter: str, content: str) -> dict[str, Any]:
    """实验室结果回填入口：解析检测文件，只对得上的行写回原样，重复文件直接忽略。"""
    if not str(file_name or "").strip():
        return {"ok": False, "message": "缺少文件名称"}
    if not str(submitter or "").strip():
        return {"ok": False, "message": "缺少提交人"}
    if not str(content or "").strip():
        return {"ok": False, "message": "文件内容为空"}

    fingerprint = _fingerprint(content)
    with store.edit(SAMPLE_MODULE, FILE_MODULE, CREDENTIAL_MODULE, ASSESSMENT_MODULE):
        files = store.rows(FILE_MODULE)
        duplicated = next((f for f in files if f.get("文件指纹") == fingerprint), None)
        if duplicated is not None:
            return {
                "ok": True, "重复": True,
                "message": f"同一份回填文件已按 {duplicated['文件编号']} 归档，本次重复提交未新增底栖档案，也未重复累计计数",
                "文件编号": duplicated["文件编号"],
            }

        data_rows, errors = _parse_rows(content)
        if not data_rows and errors:
            return {"ok": False, "message": "；".join(errors)}

        submitted_at = _now()
        file_code = _next_code(files, "文件编号", "LAB-")
        details: list[dict[str, str]] = []
        changed_samples: list[dict[str, str]] = []
        credential_codes: list[str] = []
        hit_count = change_count = 0

        for row in data_rows:
            sample = _find_sample(row["调查站点"], row["样号"], row["份别"])
            if sample is None:
                details.append({
                    "行号": row["行号"], "调查站点": row["调查站点"], "样号": row["样号"],
                    "份别": row["份别"], "物种名称": row["物种名称"], "个体计数": row["个体计数"],
                    "结果": "未命中隔离",
                    "说明": "站+样号+份别未对上任何原样，按规则不写回、不新建",
                })
                continue
            hit_count += 1
            old = {"物种名称": sample.get("物种名称", ""), "个体计数": str(sample.get("个体计数", ""))}
            new = {"物种名称": row["物种名称"], "个体计数": row["个体计数"]}
            if old["物种名称"] == new["物种名称"] and old["个体计数"] == new["个体计数"]:
                details.append({**{k: row[k] for k in ("行号", "调查站点", "样号", "份别", "物种名称", "个体计数")},
                                "结果": "命中无变化", "说明": "与原样当前分类一致，未改动"})
                continue
            change_count += 1
            sample["物种名称"] = new["物种名称"]
            sample["个体计数"] = new["个体计数"]
            sample.setdefault("来源历史", []).append({
                "时间": submitted_at, "文件编号": file_code,
                "原物种": old["物种名称"], "原计数": old["个体计数"],
                "新物种": new["物种名称"], "新计数": new["个体计数"],
                "说明": "实验室检测文件回填改类",
            })
            sample["status"] = "已回填"
            issued = _issue_credentials(sample, old, new, file_code, submitted_at)
            credential_codes.extend(issued)
            changed_samples.append({
                "调查站点": row["调查站点"], "样号": row["样号"], "份别": row["份别"],
                "原物种": old["物种名称"], "原计数": old["个体计数"],
                "新物种": new["物种名称"], "新计数": new["个体计数"],
            })
            details.append({**{k: row[k] for k in ("行号", "调查站点", "样号", "份别", "物种名称", "个体计数")},
                            "结果": "已回填",
                            "说明": f"{old['物种名称']}×{old['个体计数']} → {new['物种名称']}×{new['个体计数']}"})

        files.append({
            "id": max((int(f.get("id", 0)) for f in files), default=0) + 1,
            "status": "已回填", "pending": False, "abnormal": False,
            "文件编号": file_code, "文件名称": file_name.strip(), "文件指纹": fingerprint,
            "提交人": submitter.strip(), "提交时间": submitted_at,
            "总行数": len(data_rows), "命中数": hit_count, "变更数": change_count,
            "未命中数": len(data_rows) - hit_count,
            "签发凭据": credential_codes, "解析提示": errors, "明细": details,
        })
        return {
            "ok": True, "重复": False,
            "message": (f"回填完成：命中{hit_count}行、变更{change_count}行、"
                        f"未命中隔离{len(data_rows) - hit_count}行"
                        + (f"，签发凭据{'、'.join(credential_codes)}" if credential_codes else "")),
            "文件编号": file_code, "命中数": hit_count, "变更数": change_count,
            "未命中数": len(data_rows) - hit_count, "签发凭据": credential_codes,
            "变更样本": changed_samples, "解析提示": errors, "明细": details,
        }


def list_files() -> list[dict]:
    return store.rows(FILE_MODULE)


def list_samples(station: str | None = None, sample_no: str | None = None) -> list[dict]:
    rows = store.rows(SAMPLE_MODULE)
    if station:
        rows = [r for r in rows if station in str(r.get("调查站点", ""))]
    if sample_no:
        rows = [r for r in rows if sample_no.casefold() in str(r.get("样号", "")).casefold()]
    return rows


def list_credentials(assessment_id: int | None = None) -> list[dict]:
    rows = store.rows(CREDENTIAL_MODULE)
    if assessment_id is not None:
        rows = [r for r in rows if r.get("评估id") == assessment_id]
    return rows


def _credential_verdict(credential: dict) -> str:
    """凭据核对：样本当前值与送审值一致则可继续核验，否则需重开。"""
    sample = _find_sample(credential.get("调查站点", ""), credential.get("样号", ""),
                          credential.get("份别", ""))
    if sample is None:
        return "需重开"
    current = (sample.get("物种名称", ""), str(sample.get("个体计数", "")))
    submitted = (credential.get("送审物种", ""), str(credential.get("送审计数", "")))
    return "可继续核验" if current == submitted else "需重开"


def approval_eligibility(entry: dict) -> dict[str, Any]:
    """审批资格：仅已受理（已评估）可复核通过，且不能有尚未重新送审的回填改类。"""
    if entry.get("status") != REVIEWING_STATUS:
        return {"可复核通过": False,
                "原因": f"当前状态为「{entry.get('status')}」，仅已受理（已评估）的评估具备审批资格"}
    blocking = [
        c for c in list_credentials(entry.get("id"))
        if c.get("status") == "待核验" and _credential_verdict(c) == "需重开"
    ]
    if blocking:
        samples = "、".join(f"{c['样号']}（{c['份别']}）" for c in blocking)
        return {"可复核通过": False,
                "原因": f"样本{samples}已经实验室回填改类且未重新送审，需申请重开",
                "待核验凭据": [c["凭据编号"] for c in blocking]}
    return {"可复核通过": True, "原因": "参与计算的样本与送审快照一致，具备审批资格"}


def assessment_review(entry_id: int, credential_code: str | None = None) -> dict[str, Any] | None:
    """评估复核视图：参与计算的物种、凭据核对、同站复份原值与审批资格。"""
    entry = store.find(ASSESSMENT_MODULE, entry_id)
    if entry is None:
        return None
    station = entry.get("评估区域", "")
    snapshot_rows = _snapshot_samples(entry)

    participating: list[dict[str, Any]] = []
    replicate_rows: list[dict[str, Any]] = []
    for snap in snapshot_rows:
        sample = _find_sample(station, snap.get("样号", ""), snap.get("份别", ""))
        current_species = sample.get("物种名称") if sample else "已缺失"
        current_count = str(sample.get("个体计数")) if sample else "—"
        consistent = (current_species == snap.get("物种名称")
                      and current_count == str(snap.get("个体计数")))
        participating.append({
            "样号": snap.get("样号"), "份别": snap.get("份别"),
            "送审物种": snap.get("物种名称"), "送审计数": str(snap.get("个体计数")),
            "当前物种": current_species, "当前计数": current_count,
            "是否一致": consistent,
        })
        if snap.get("份别") == "复份":
            replicate_rows.append({
                "样号": snap.get("样号"), "份别": "复份",
                "送审物种": snap.get("物种名称"), "送审计数": str(snap.get("个体计数")),
                "当前物种": current_species, "当前计数": current_count,
                "状态": ("复份原值未变，不因主样改类而退出评估" if consistent
                         else "复份值亦有变动，请核对"),
            })

    credentials = list_credentials(entry_id)
    if credential_code:
        credentials = [c for c in credentials if c.get("凭据编号") == credential_code]
    credential_checks: list[dict[str, Any]] = []
    for cred in credentials:
        sample = _find_sample(cred.get("调查站点", ""), cred.get("样号", ""), cred.get("份别", ""))
        credential_checks.append({
            **{k: cred.get(k) for k in ("凭据编号", "评估编号", "调查站点", "样号", "份别",
                                        "送审物种", "送审计数", "回填物种", "回填补数",
                                        "来源文件编号", "签发时间", "status")},
            "核对结果": _credential_verdict(cred),
            "原始样本": sample,
        })

    eligibility = approval_eligibility(entry)
    need_reopen = any(c["核对结果"] == "需重开" and c["status"] == "待核验"
                      for c in credential_checks)
    return {
        "评估": {k: entry.get(k) for k in
                 ("id", "评估编号", "评估区域", "评估人", "评估日期", "status", "备注说明")},
        "快照来源时间": (entry.get("计算快照") or {}).get("来源时间", ""),
        "快照历史": entry.get("快照历史", []),
        "参与计算的物种": participating,
        "同站复份": replicate_rows,
        "凭据核对": credential_checks,
        "审批资格": eligibility,
        "结论": "需重开" if need_reopen else "可继续核验",
    }
