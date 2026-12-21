#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
将既有站点导出的两份全量 JSON 快照无损迁移至标准 data/*.json：
- research-radar-full-export-2026-12-15.json -> data/hinf_data.json
- zhiwei-paper-radar-export-2026-12-15.json  -> data/zhiwei_data.json & data/zhiwei_diary.json
同时确保输出结构与 scripts/update_radars.py 及前端 index.html fetch 的 Schema 100% 一致。
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

from update_radars import (
    DATA_DIR,
    HINF_PATH,
    MANDATORY_ANCHOR_DOIS,
    ROOT_DIR,
    ZHIWEI_DIARY_PATH,
    ZHIWEI_JOURNALS,
    ZHIWEI_PATH,
    default_hinf_payload,
    default_zhiwei_diary_payload,
    default_zhiwei_payload,
    init_empty_data_files,
)

JOURNAL_BY_ID = {j["id"]: j for j in ZHIWEI_JOURNALS}
RELEVANCE_TO_TAG = {
    "direct": "直接相关",
    "bridge": "方法借鉴",
    "inspiration": "交叉启发",
    "candidate": "候选匹配",
    "none": "前沿速览",
}


def iso_to_bjt_label(iso_str: str) -> str:
    if not iso_str:
        return dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).strftime("%Y-%m-%d %H:%M BJT")
    try:
        parsed = dt.datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        bjt = parsed.astimezone(dt.timezone(dt.timedelta(hours=8)))
        return bjt.strftime("%Y-%m-%d %H:%M BJT")
    except Exception:
        return iso_str


def normalize_authors(raw_authors: Any) -> list[str]:
    if isinstance(raw_authors, list):
        return [str(a).strip() for a in raw_authors if str(a).strip()]
    if isinstance(raw_authors, str) and raw_authors.strip():
        return [a.strip() for a in raw_authors.split(",") if a.strip()]
    return []


def normalize_priority(p: str) -> str:
    low = (p or "").strip().lower()
    if low == "high":
        return "高"
    if low == "medium":
        return "中"
    return (p or "P2 重点关注").strip()


def migrate_hinf(export_path: Path) -> None:
    raw = json.loads(export_path.read_text(encoding="utf-8"))
    cloud = raw.get("cloud", {})
    out = default_hinf_payload()
    out["schemaVersion"] = cloud.get("schemaVersion", 2)
    out["checkedThrough"] = iso_to_bjt_label(cloud.get("checkedThrough", ""))

    if isinstance(cloud.get("topics"), list) and cloud["topics"]:
        out["topics"] = [
            {
                "id": t["id"],
                "name": t["name"],
                "keywords": t.get("keywords", []),
                "excludes": t.get("excludes", []),
            }
            for t in cloud["topics"]
            if t.get("id")
        ]

    def convert_paper(p: dict[str, Any], bucket: str) -> dict[str, Any]:
        doi = str(p.get("doi") or "").strip().lower()
        return {
            "id": str(p.get("id") or (f"doi:{doi}" if doi else "")).strip(),
            "topicId": str(p.get("topicId") or "hinf").strip(),
            "title": str(p.get("title") or "").strip(),
            "authors": normalize_authors(p.get("authors")),
            "date": str(p.get("date") or "").strip(),
            "source": str(p.get("source") or "arXiv").strip(),
            "url": str(p.get("url") or (f"https://doi.org/{doi}" if doi else "#")).strip(),
            "doi": doi,
            "summaryZh": str(p.get("summaryZh") or "").strip(),
            "abstractEn": str(p.get("abstractEn") or "").strip(),
            "category": str(p.get("category") or "").strip(),
            "field": str(p.get("field") or "").strip(),
            "methods": [str(m).strip() for m in (p.get("methods") or []) if str(m).strip()],
            "contributions": [str(c).strip() for c in (p.get("contributions") or [])[:3] if str(c).strip()],
            "keywords": [str(k).strip() for k in (p.get("keywords") or []) if str(k).strip()],
            "priority": normalize_priority(str(p.get("priority") or "")),
            "priorityReason": str(p.get("priorityReason") or "").strip(),
            "evidence": str(p.get("evidence") or "摘要").strip(),
            "evidenceNote": str(p.get("evidenceNote") or "").strip(),
            "bucket": bucket,
        }

    daily_papers = (cloud.get("dailyDigest") or {}).get("papers") or []
    archive_papers = (cloud.get("historyArchive") or {}).get("papers") or []

    out["recentPapers"] = [convert_paper(p, "recent") for p in daily_papers]
    out["archivePapers"] = [convert_paper(p, "archive") for p in archive_papers]

    HINF_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"[H∞ 迁移完成] recentPapers={len(out['recentPapers'])} 篇, "
        f"archivePapers={len(out['archivePapers'])} 篇, checkedThrough={out['checkedThrough']}"
    )


def extract_stats_from_diary_entry(entry: dict[str, Any], runs_by_id: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """结合 editor.runs 精确明细与日记文本，提取四栏同步/新增/完成解读/待解读指标卡。"""
    if entry.get("kind") != "daily":
        return []

    changes_text = " ".join(entry.get("changes") or [])
    next_text = " ".join(entry.get("nextSteps") or [])

    channels = ["综合前沿", "IEEE TAC", "Automatica", "Scientific Reports"]
    synced_map = {c: 0 for c in channels}
    new_map = {c: 0 for c in channels}
    verified_map = {c: 0 for c in channels}
    pending_map = {c: 0 for c in channels}

    run_uuid = str(entry.get("id") or "").replace("daily-", "")
    run_obj = runs_by_id.get(run_uuid)
    if run_obj and isinstance(run_obj.get("details"), list):
        for d in run_obj["details"]:
            jname = d.get("journal", "")
            if "Automatic Control" in jname or jname == "IEEE TAC":
                ch = "IEEE TAC"
            elif "Automatica" in jname:
                ch = "Automatica"
            elif "Scientific Reports" in jname:
                ch = "Scientific Reports"
            else:
                ch = "综合前沿"
            synced_map[ch] += int(d.get("accepted", d.get("received", 0)) or 0)
            new_map[ch] += int(d.get("newCount", 0) or 0)
    else:
        for ch in channels:
            m_sync = re.search(rf"{re.escape(ch)}同步\s*([\d,]+)\s*条[、，,]\s*(?:新增|增)\s*([\d,]+)", changes_text)
            if m_sync:
                synced_map[ch] = int(m_sync.group(1).replace(",", ""))
                new_map[ch] = int(m_sync.group(2).replace(",", ""))

    for ch in channels:
        m_ver = re.search(rf"{re.escape(ch)}\s*([\d,]+)\s*篇", changes_text)
        if m_ver:
            verified_map[ch] = int(m_ver.group(1).replace(",", ""))
        m_pend = re.search(rf"{re.escape(ch)}(?:仍有|有|另有)?\s*([\d,]+)\s*(?:条|篇)(?:历史记录)?(?:缺少解读|未解读|研究条目待解读|待解读)", next_text)
        if m_pend:
            pending_map[ch] = int(m_pend.group(1).replace(",", ""))

    if not any(synced_map.values()) and not any(verified_map.values()) and not any(pending_map.values()):
        return []

    return [
        {
            "channel": ch,
            "count": synced_map[ch],
            "newCount": new_map[ch],
            "verifiedCount": verified_map[ch],
            "pendingCount": pending_map[ch],
            "note": "默认折叠方向补充栏" if ch == "Scientific Reports" else "",
        }
        for ch in channels
    ]


def migrate_zhiwei(export_path: Path) -> None:
    raw = json.loads(export_path.read_text(encoding="utf-8"))
    zw_out = default_zhiwei_payload()
    diary_out = default_zhiwei_diary_payload()

    checked_through = iso_to_bjt_label(raw.get("exportedAt", ""))
    zw_out["checkedThrough"] = checked_through
    diary_out["updatedAt"] = checked_through

    if isinstance((raw.get("diary") or {}).get("document"), dict):
        orig_doc = raw["diary"]["document"]
        diary_out["document"] = {
            "name": "知微网站日记.docx",
            "path": "./data/知微网站日记.docx",
            "libraryFileId": orig_doc.get("libraryFileId", ""),
        }

    editor = raw.get("editor") or {}
    papers = editor.get("papers") or []
    runs = editor.get("runs") or []
    runs_by_id = {str(r.get("id")): r for r in runs if r.get("id")}

    digests: list[dict[str, Any]] = []
    pending: list[dict[str, Any]] = []

    for p in papers:
        doi = str(p.get("id") or p.get("doi") or "").strip().lower()
        if not doi:
            continue
        jid = str(p.get("journalId") or "").strip().lower()
        j_meta = JOURNAL_BY_ID.get(jid, {"name": p.get("journal") or jid, "track": "general"})
        journal_name = j_meta["name"]
        track = j_meta["track"]
        authors = normalize_authors(p.get("authors"))

        is_curated = bool(p.get("curated") or p.get("summary") or p.get("titleZh"))
        if is_curated:
            rel_code = str(p.get("relevance") or "none").strip()
            rel_tag = RELEVANCE_TO_TAG.get(rel_code, "前沿速览")
            has_ctrl = any(p.get(k) for k in ("contribution", "assumptions", "guarantee", "validation", "readingHint"))
            control_tech = (
                {
                    "contribution": str(p.get("contribution") or "").strip(),
                    "assumptions": str(p.get("assumptions") or "").strip(),
                    "guarantee": str(p.get("guarantee") or "").strip(),
                    "verification": str(p.get("validation") or "").strip(),
                    "readingTip": str(p.get("readingHint") or "").strip(),
                }
                if has_ctrl
                else None
            )

            digests.append({
                "doi": doi,
                "journalId": jid,
                "journal": journal_name,
                "track": track,
                "titleZh": str(p.get("titleZh") or p.get("title") or "").strip(),
                "title": str(p.get("title") or "").strip(),
                "authors": authors,
                "date": str(p.get("date") or "").strip(),
                "datePrecision": str(p.get("datePrecision") or "day").strip(),
                "mergeNote": "",
                "url": str(p.get("url") or f"https://doi.org/{doi}").strip(),
                "sources": p.get("sources") if isinstance(p.get("sources"), list) else [f"https://doi.org/{doi}"],
                "abstract": str(p.get("abstract") or "").strip(),
                "relationTag": rel_tag,
                "relevance": rel_code,
                "relationRationale": str(p.get("matchReason") or "").strip(),
                "tags": [str(t).strip() for t in (p.get("tags") or []) if str(t).strip()],
                "summary": str(p.get("summary") or "").strip(),
                "problem": "",
                "method": "",
                "finding": "",
                "prospect": str(p.get("application") or "").strip(),
                "evidenceLimit": str(p.get("limitation") or "").strip(),
                "evidenceSource": str(p.get("basis") or "基于期刊公开摘要").strip(),
                "controlTech": control_tech,
                "isAnchor": doi in MANDATORY_ANCHOR_DOIS,
                "curated": True,
            })
        else:
            pending.append({
                "doi": doi,
                "journalId": jid,
                "journal": journal_name,
                "track": track,
                "title": str(p.get("title") or "").strip(),
                "authors": authors,
                "date": str(p.get("date") or "").strip(),
                "url": str(p.get("url") or f"https://doi.org/{doi}").strip(),
                "abstract": str(p.get("abstract") or "").strip(),
                "sources": p.get("sources") if isinstance(p.get("sources"), list) else [f"https://doi.org/{doi}"],
                "fetchedAt": str(p.get("fetchedAt") or "").strip(),
            })

    digests.sort(key=lambda x: x.get("date", ""), reverse=True)
    pending.sort(key=lambda x: x.get("date", ""), reverse=True)
    zw_out["digests"] = digests
    zw_out["pendingPapers"] = pending

    # 迁移 24 条运行日记至 data/zhiwei_diary.json
    raw_entries = (raw.get("diary") or {}).get("entries") or []
    migrated_entries: list[dict[str, Any]] = []
    for e in raw_entries:
        eid = str(e.get("id") or "").strip()
        run_uuid = eid.replace("daily-", "")
        run_obj = runs_by_id.get(run_uuid)
        ts = iso_to_bjt_label(run_obj["finished_at"]) if (run_obj and run_obj.get("finished_at")) else str(e.get("date") or "")

        migrated_entries.append({
            "id": eid,
            "date": str(e.get("date") or "").strip(),
            "timestamp": ts,
            "kind": str(e.get("kind") or "daily").strip(),
            "title": str(e.get("title") or "综合与控制论文更新").strip(),
            "status": str(e.get("status") or "verified").strip(),
            "highlightNotice": "",
            "changes": [str(x).strip() for x in (e.get("changes") or []) if str(x).strip()],
            "verification": [str(x).strip() for x in (e.get("verification") or []) if str(x).strip()],
            "nextSteps": [str(x).strip() for x in (e.get("nextSteps") or []) if str(x).strip()],
            "stats": extract_stats_from_diary_entry(e, runs_by_id),
        })

    diary_out["entries"] = migrated_entries

    ZHIWEI_PATH.write_text(json.dumps(zw_out, ensure_ascii=False, indent=2), encoding="utf-8")
    ZHIWEI_DIARY_PATH.write_text(json.dumps(diary_out, ensure_ascii=False, indent=2), encoding="utf-8")
    anchors_found = sum(1 for d in digests if d["isAnchor"])
    print(
        f"[知微迁移完成] digests={len(digests)} 篇 (含锚点 {anchors_found}/4 篇), "
        f"pendingPapers={len(pending)} 条, diary={len(migrated_entries)} 条"
    )


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    # 1. 首先初始化全部空的默认 data/*.json 文件（包括空的 radar_user_state.json）
    init_empty_data_files(overwrite=True)

    # 2. 将两份历史抓取导出 JSON 迁移写入 data/hinf_data.json, data/zhiwei_data.json, data/zhiwei_diary.json
    hinf_export = ROOT_DIR / "research-radar-full-export-2026-12-15.json"
    zhiwei_export = ROOT_DIR / "zhiwei-paper-radar-export-2026-12-15.json"

    if hinf_export.exists():
        migrate_hinf(hinf_export)
    else:
        print(f"[提示] 未找到 {hinf_export.name}，保持默认空 hinf_data.json")

    if zhiwei_export.exists():
        migrate_zhiwei(zhiwei_export)
    else:
        print(f"[提示] 未找到 {zhiwei_export.name}，保持默认空 zhiwei_data.json 与 zhiwei_diary.json")


if __name__ == "__main__":
    main()
