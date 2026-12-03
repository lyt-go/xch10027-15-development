#!/usr/bin/env python3
"""实验室结果回填验收脚本：覆盖需求描述的完整场景。

场景：A50 已受理（送审快照含 b_52 主样 甲物种=彩虹明樱蛤×6），实验员提交检测文件
把该主样更正为 乙物种=菲律宾蛤仔×6；复份同号计数不改；另一站的 b_52 必须隔离；
同一文件重传不新增档案也不重复累计；复核时核对参与计算的物种、审批资格、同站复份原值。
"""
from __future__ import annotations

import json
import sys
import urllib.parse
import urllib.request

BASE = "http://127.0.0.1:8000"
FAILURES: list[str] = []


def call(method: str, path: str, payload: dict | None = None) -> dict:
    if "?" in path:
        path, query = path.split("?", 1)
        path = path + "?" + urllib.parse.quote(query, safe="=&")
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))


def check(label: str, condition: bool, detail: str = "") -> None:
    mark = "PASS" if condition else "FAIL"
    print(f"[{mark}] {label}" + (f" — {detail}" if detail else ""))
    if not condition:
        FAILURES.append(label)


def find_sample(samples: list[dict], station: str, no: str, part: str) -> dict | None:
    return next((s for s in samples if s["调查站点"] == station
                 and s["样号"] == no and s["份别"] == part), None)


def main() -> int:
    # ── 0. 服务就绪 ─────────────────────────────────────────
    health = call("GET", "/api/health")
    check("服务健康检查", health.get("ok") is True, str(health))

    # ── 1. 初始样本档案：甲物种在主样/复份，另一站 b_52 独立 ──
    samples = call("GET", "/api/benthos-lab/samples")["items"]
    a1_main = find_sample(samples, "黄海监测站A1", "b_52", "主样")
    a1_dup = find_sample(samples, "黄海监测站A1", "b_52", "复份")
    b2_main = find_sample(samples, "东海监测站B2", "b_52", "主样")
    check("A1/b_52/主样 初始为甲物种×6",
          a1_main and a1_main["物种名称"] == "彩虹明樱蛤" and a1_main["个体计数"] == "6")
    check("A1/b_52/复份 初始为甲物种×4",
          a1_dup and a1_dup["物种名称"] == "彩虹明樱蛤" and a1_dup["个体计数"] == "4")
    check("B2/b_52/主样 初始为乙物种×9（另一站）",
          b2_main and b2_main["物种名称"] == "菲律宾蛤仔" and b2_main["个体计数"] == "9")

    # ── 2. A50 已受理，送审快照采用甲物种 6 个 ──────────────
    page = call("GET", "/api/biodiversity_index?size=200")
    a50 = next((r for r in page["items"] if r.get("评估编号") == "A50"), None)
    check("A50 存在且已受理（已评估）", a50 is not None and a50["status"] == "已评估")
    a50_id = a50["id"]

    review = call("GET", f"/api/benthos-lab/assessments/{a50_id}/review")
    snap_b52 = next((p for p in review["参与计算的物种"]
                     if p["样号"] == "b_52" and p["份别"] == "主样"), None)
    check("复核视图：b_52主样送审值为甲物种×6",
          snap_b52 and snap_b52["送审物种"] == "彩虹明樱蛤" and snap_b52["送审计数"] == "6")
    check("回填前审批资格具备", review["审批资格"]["可复核通过"] is True,
          review["审批资格"]["原因"])
    check("回填前结论为可继续核验", review["结论"] == "可继续核验")

    # ── 3. 实验员提交检测文件：主样更正为乙物种×6 ───────────
    csv_content = (
        "调查站点,样号,份别,物种名称,个体计数\n"
        "黄海监测站A1,b_52,主样,菲律宾蛤仔,6\n"
        "东海监测站B2,b_52,复份,菲律宾蛤仔,9\n"   # B2 无此复份 → 未命中隔离
        "黄海监测站A1,b_99,主样,菲律宾蛤仔,2\n"   # 不存在的样号 → 未命中隔离
    )
    result = call("POST", "/api/benthos-lab/backfill",
                  {"文件名称": "b52_correction.csv", "提交人": "周实验", "文件内容": csv_content})
    check("回填受理成功", result.get("ok") is True, result.get("message", ""))
    check("命中1行/变更1行/未命中隔离2行",
          result.get("命中数") == 1 and result.get("变更数") == 1 and result.get("未命中数") == 2,
          json.dumps({k: result.get(k) for k in ("命中数", "变更数", "未命中数")}, ensure_ascii=False))
    check("签发物种回填凭据 RF-0001", result.get("签发凭据") == ["RF-0001"],
          str(result.get("签发凭据")))
    file_code = result.get("文件编号")

    # ── 4. 只写回对上的原样；另一站 b_52 隔离；复份未动 ─────
    samples = call("GET", "/api/benthos-lab/samples")["items"]
    a1_main = find_sample(samples, "黄海监测站A1", "b_52", "主样")
    a1_dup = find_sample(samples, "黄海监测站A1", "b_52", "复份")
    b2_main = find_sample(samples, "东海监测站B2", "b_52", "主样")
    check("A1/b_52/主样 已回填为乙物种×6",
          a1_main["物种名称"] == "菲律宾蛤仔" and a1_main["个体计数"] == "6")
    check("主样来源历史记录乙物种进入的文件",
          any(h["文件编号"] == file_code and h["新物种"] == "菲律宾蛤仔"
              and h["原物种"] == "彩虹明樱蛤" for h in a1_main["来源历史"]))
    check("A1/b_52/复份 计数未改（仍甲物种×4）",
          a1_dup["物种名称"] == "彩虹明樱蛤" and a1_dup["个体计数"] == "4"
          and len(a1_dup["来源历史"]) == 1)
    check("B2/b_52/主样 隔离未受影响（仍乙物种×9，无回填历史）",
          b2_main["物种名称"] == "菲律宾蛤仔" and b2_main["个体计数"] == "9"
          and len(b2_main["来源历史"]) == 1)

    # ── 5. 同一份文件重传：不新增档案、不重复累计 ───────────
    again = call("POST", "/api/benthos-lab/backfill",
                 {"文件名称": "b52_correction.csv", "提交人": "周实验", "文件内容": csv_content})
    files = call("GET", "/api/benthos-lab/files")
    samples = call("GET", "/api/benthos-lab/samples")["items"]
    a1_main = find_sample(samples, "黄海监测站A1", "b_52", "主样")
    creds = call("GET", "/api/benthos-lab/credentials")
    check("重传被识别为重复提交", again.get("重复") is True, again.get("message", ""))
    check("档案仍只有一份", files["total"] == 1, f"total={files['total']}")
    check("计数未重复累计（仍为6）", a1_main["个体计数"] == "6")
    check("来源历史未追加重复记录", len(a1_main["来源历史"]) == 2)
    check("凭据未重复签发", creds["total"] == 1, f"total={creds['total']}")

    # ── 6. 重新打开评估详情：凭据核对 → 需重开；复份仍在评估 ──
    review = call("GET", f"/api/benthos-lab/assessments/{a50_id}/review?凭据编号=RF-0001")
    check("结论为需重开", review["结论"] == "需重开")
    cred = review["凭据核对"][0]
    check("凭据核对结果需重开", cred["核对结果"] == "需重开")
    check("凭据携带送审值甲物种×6与回填值乙物种×6",
          cred["送审物种"] == "彩虹明樱蛤" and cred["送审计数"] == "6"
          and cred["回填物种"] == "菲律宾蛤仔" and cred["回填补数"] == "6")
    check("凭据可复核原始样本（含来源历史）",
          cred["原始样本"] and cred["原始样本"]["物种名称"] == "菲律宾蛤仔")
    snap_b52 = next(p for p in review["参与计算的物种"]
                    if p["样号"] == "b_52" and p["份别"] == "主样")
    check("参与计算的物种：送审甲×6 vs 当前乙×6 不一致",
          snap_b52["送审物种"] == "彩虹明樱蛤" and snap_b52["当前物种"] == "菲律宾蛤仔"
          and snap_b52["是否一致"] is False)
    rep = review["同站复份"][0]
    check("同站复份原值未变、不退出评估",
          rep["送审物种"] == "彩虹明樱蛤" and rep["送审计数"] == "4"
          and rep["当前物种"] == "彩虹明樱蛤" and rep["当前计数"] == "4"
          and "不" in rep["状态"] and "退出" in rep["状态"], rep["状态"])
    check("审批资格不具备（存在未重开的改类）",
          review["审批资格"]["可复核通过"] is False, review["审批资格"]["原因"])

    # ── 7. 推进 A50：复核被拦截 → 重开重送审 → 复核通过 ─────
    blocked = call("POST", f"/api/biodiversity_index/{a50_id}/actions", {"action": "复核通过"})
    check("复核通过被审批资格拦截", blocked.get("ok") is False
          and "审批资格" in blocked.get("message", ""), blocked.get("message", ""))

    reopen = call("POST", f"/api/biodiversity_index/{a50_id}/actions", {"action": "申请重算"})
    check("申请重算成功（需重开）", reopen.get("ok") is True
          and reopen["entry"]["status"] == "需重算")

    resubmit = call("POST", f"/api/biodiversity_index/{a50_id}/actions", {"action": "提交评估"})
    check("重新送审成功", resubmit.get("ok") is True
          and resubmit["entry"]["status"] == "已评估")
    new_snap = resubmit["entry"]["计算快照"]["样本"]
    new_b52 = next(s for s in new_snap if s["样号"] == "b_52" and s["份别"] == "主样")
    check("新快照采用乙物种×6",
          new_b52["物种名称"] == "菲律宾蛤仔" and new_b52["个体计数"] == "6")
    history = resubmit["entry"].get("快照历史", [])
    old_b52 = next((s for s in history[0]["样本"] if s["样号"] == "b_52" and s["份别"] == "主样"),
                   None) if history else None
    check("历史快照仍可查回甲物种×6（当时来源）",
          old_b52 is not None and old_b52["物种名称"] == "彩虹明樱蛤" and old_b52["个体计数"] == "6")

    creds = call("GET", "/api/benthos-lab/credentials", )["items"]
    check("凭据已核验且保留乙物种进入的文件来源",
          creds[0]["status"] == "已核验" and creds[0]["来源文件编号"] == file_code
          and creds[0]["回填物种"] == "菲律宾蛤仔")

    review = call("GET", f"/api/benthos-lab/assessments/{a50_id}/review")
    check("重送审后结论为可继续核验", review["结论"] == "可继续核验")
    check("重送审后审批资格具备", review["审批资格"]["可复核通过"] is True)

    approved = call("POST", f"/api/biodiversity_index/{a50_id}/actions", {"action": "复核通过"})
    check("复核通过成功", approved.get("ok") is True
          and approved["entry"]["status"] == "已复核", approved.get("message", ""))

    # ── 8. 既有模块接口回归 ─────────────────────────────────
    benthos = call("GET", "/api/benthos_survey?size=5")
    check("底栖生物调查列表接口正常", benthos["total"] >= 5)
    overview = call("GET", "/api/overview")
    check("运营概览包含新模块",
          any(m["name"] == "benthos_sample" for m in overview["modules"]))

    print()
    if FAILURES:
        print(f"共 {len(FAILURES)} 项未通过：")
        for item in FAILURES:
            print(" -", item)
        return 1
    print("全部验收项通过。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
