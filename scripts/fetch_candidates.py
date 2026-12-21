#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
双雷达候选新论文增量拉取器（供 Antigravity 定时自动化 Agent 调用）
- 从 arXiv 与 Crossref 拉取最近重叠窗口内的候选论文
- 自动与 data/hinf_data.json 及 data/zhiwei_data.json 去重
- 输出待 Agent 进一步使用 search_web 补查摘要、核验并撰写中文解读的候选清单 JSON
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime as dt
import json
from pathlib import Path
from typing import Any

from update_radars import (
    DATA_DIR,
    MANDATORY_ANCHOR_DOIS,
    ZHIWEI_JOURNALS,
    bjt_now,
    fetch_arxiv_candidates,
    fetch_crossref_journal_candidates,
    fetch_crossref_topic_candidates,
    is_valid_aeroelastic_flutter,
    load_or_init_hinf,
    load_or_init_zhiwei,
    normalize_title,
)

CANDIDATES_OUT_PATH = DATA_DIR / "latest_candidates_staging.json"


def collect_candidates(days_hinf: int = 5, days_zhiwei: int = 7) -> dict[str, Any]:
    now = bjt_now()
    since_hinf = (now.date() - dt.timedelta(days=days_hinf)).isoformat()
    since_zw = (now.date() - dt.timedelta(days=days_zhiwei)).isoformat()

    # 1. H∞ 研究雷达去重与候选收集
    hinf_data = load_or_init_hinf()
    hinf_existing = hinf_data.get("recentPapers", []) + hinf_data.get("archivePapers", [])
    known_hinf_ids = {p.get("id") for p in hinf_existing if p.get("id")}
    known_hinf_dois = {(p.get("doi") or "").lower() for p in hinf_existing if p.get("doi")}
    known_hinf_titles = {normalize_title(p.get("title", "")) for p in hinf_existing if p.get("title")}

    hinf_candidates: list[dict[str, Any]] = []
    topics = hinf_data.get("topics", [])
    topic_results: dict[str, list[dict[str, Any]]] = {}

    def _fetch_topic(t_obj: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
        kws = t_obj.get("keywords") or [t_obj["name"]]
        return t_obj["id"], fetch_arxiv_candidates(kws, max_results=6) + fetch_crossref_topic_candidates(kws, since_hinf, rows=5)

    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = [pool.submit(_fetch_topic, t) for t in topics]
        for fut in as_completed(futs):
            tid, res = fut.result()
            topic_results[tid] = res

    for topic in topics:
        tid = topic["id"]
        excludes = topic.get("excludes") or []
        for c in topic_results.get(tid, []):
            cid = c["id"]
            cdoi = (c.get("doi") or "").lower()
            ntitle = normalize_title(c.get("title", ""))
            if cid in known_hinf_ids or (cdoi and cdoi in known_hinf_dois) or (ntitle and ntitle in known_hinf_titles):
                continue
            if tid == "flutter" and not is_valid_aeroelastic_flutter(c["title"], c.get("rawAbstract", ""), excludes):
                continue
            if excludes and any(ex.lower() in f"{c['title']} {c.get('rawAbstract', '')}".lower() for ex in excludes):
                continue
            hinf_candidates.append({"topicId": tid, "topicName": topic["name"], **c})
            known_hinf_ids.add(cid)
            if cdoi:
                known_hinf_dois.add(cdoi)
            known_hinf_titles.add(ntitle)

    # 2. 知微顶刊雷达去重与候选收集（并发加速）
    zw_data = load_or_init_zhiwei()
    digests_by_doi = {(p.get("doi") or "").lower(): p for p in zw_data.get("digests", []) if p.get("doi")}
    pending_by_doi = {(p.get("doi") or "").lower(): p for p in zw_data.get("pendingPapers", []) if p.get("doi")}
    dismissed_by_doi = {k.strip().lower() for k in (zw_data.get("dismissedDois") or {}).keys() if k}

    zw_new_candidates: list[dict[str, Any]] = []
    zw_channel_synced = {"综合前沿": 0, "IEEE TAC": 0, "Automatica": 0, "Scientific Reports": 0}
    journal_results: dict[str, list[dict[str, Any]]] = {}

    with ThreadPoolExecutor(max_workers=6) as pool:
        jfuts = {pool.submit(fetch_crossref_journal_candidates, j_cfg, since_zw): j_cfg["id"] for j_cfg in ZHIWEI_JOURNALS}
        for fut in as_completed(jfuts):
            journal_results[jfuts[fut]] = fut.result()

    for j_cfg in ZHIWEI_JOURNALS:
        ch = (
            "IEEE TAC" if j_cfg["id"] == "tac"
            else "Automatica" if j_cfg["id"] == "automatica"
            else "Scientific Reports" if j_cfg["id"] == "srep"
            else "综合前沿"
        )
        items = journal_results.get(j_cfg["id"], [])
        zw_channel_synced[ch] += len(items)
        for item in items:
            doi = item["doi"]
            if doi in digests_by_doi or doi in dismissed_by_doi or doi in MANDATORY_ANCHOR_DOIS:
                continue
            zw_new_candidates.append({
                **item,
                "isBrandNewDoi": doi not in pending_by_doi,
                "needsWebSearchForAbstract": not bool(item.get("abstract")),
            })

    # 同时附带最多 5 篇待补证的核心控制期刊 (TAC / Automatica) 历史积压候选供 Agent 用 search_web 优先补齐
    control_backlog = [
        p for p in zw_data.get("pendingPapers", [])
        if p.get("journalId") in ("tac", "automatica")
    ][:5]

    summary = {
        "fetchedAt": now.strftime("%Y-%m-%d %H:%M:%S BJT"),
        "hinfCandidateCount": len(hinf_candidates),
        "zhiweiCandidateCount": len(zw_new_candidates),
        "zhiweiChannelSynced": zw_channel_synced,
        "controlBacklogSampleCount": len(control_backlog),
        "hinfCandidates": hinf_candidates,
        "zhiweiCandidates": zw_new_candidates,
        "controlBacklogToSearch": control_backlog,
    }
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CANDIDATES_OUT_PATH.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"[候选拉取完成] H∞ 新候选: {len(hinf_candidates)} 篇 | "
        f"知微新候选: {len(zw_new_candidates)} 篇 | "
        f"控制核心待补证样本: {len(control_backlog)} 篇 -> {CANDIDATES_OUT_PATH}"
    )
    return summary


if __name__ == "__main__":
    collect_candidates()
