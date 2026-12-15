from __future__ import annotations

import re
from typing import Any, Dict, List, Set, Tuple

from db import SCHEMA_CATALOG


def _format_table_ddl(entry: Dict[str, Any]) -> str:
    cols = []
    for col_name, col_type, col_desc in entry["columns"]:
        cols.append(f"  {col_name} {col_type} -- {col_desc}")
    fk_note = f"\n-- 外键关系: {', '.join(entry['foreign_keys'])}" if entry["foreign_keys"] else ""
    return (
        f"-- [{entry['domain']}] {entry['description']}\n"
        f"CREATE TABLE {entry['table']} (\n"
        + ",\n".join(cols)
        + f"\n);{fk_note}"
    )


def _estimate_tokens(text: str) -> int:
    # Rough token estimate: ~1.5 chars per token for mixed Chinese/SQL
    return max(1, int(len(text) / 2.2))


def retrieve_relevant_schema(query: str, top_k: int = 4) -> Dict[str, Any]:
    """
    Dynamic Schema Retriever & Pruner:
    Scores 15 tables by keyword/domain/column overlap, keeps Top-K,
    and expands 1-hop foreign key neighbors if score is close.
    """
    q_lower = query.lower()
    # Extract English tokens + Chinese 2-char bigrams for robust matching without external jieba
    en_tokens = set(re.findall(r"[a-z0-9_]+", q_lower))
    zh_chars = re.findall(r"[\u4e00-\u9fff]+", q_lower)
    zh_grams: Set[str] = set()
    for seg in zh_chars:
        for i in range(len(seg)):
            zh_grams.add(seg[i : i + 2])
            if i + 3 <= len(seg):
                zh_grams.add(seg[i : i + 3])

    scored: List[Tuple[float, Dict[str, Any], List[str]]] = []

    for entry in SCHEMA_CATALOG:
        score = 0.0
        reasons: List[str] = []

        tname = entry["table"].lower()
        if tname in q_lower:
            score += 6.0
            reasons.append(f"表名匹配:{tname}")

        # Keyword hits
        kw_hits = []
        for kw in entry["keywords"]:
            kw_l = kw.lower()
            if kw_l in q_lower:
                score += 3.5 if len(kw_l) >= 2 else 1.5
                kw_hits.append(kw)
            elif any(g in kw_l for g in zh_grams if len(g) >= 2):
                score += 1.2
                kw_hits.append(kw)
        if kw_hits:
            reasons.append("关键词:" + ",".join(dict.fromkeys(kw_hits))[:28])

        # Column name / description hits
        col_hits = []
        for cname, _, cdesc in entry["columns"]:
            if cname.lower() in en_tokens:
                score += 2.5
                col_hits.append(cname)
            elif any(g in cdesc.lower() for g in zh_grams if len(g) >= 2):
                score += 0.8
                col_hits.append(cname)
        if col_hits:
            reasons.append("字段:" + ",".join(dict.fromkeys(col_hits))[:24])

        # Slight prior for core `orders` table when query mentions sales/trend/region/channel
        if entry["table"] == "orders" and any(w in q_lower for w in ["销售", "趋势", "月", "大区", "渠道", "营收", "gmv", "占比"]):
            score += 2.0

        scored.append((score, entry, reasons))

    scored.sort(key=lambda x: x[0], reverse=True)

    selected_entries: List[Dict[str, Any]] = []
    selected_names: Set[str] = set()
    selected_meta: List[Dict[str, Any]] = []

    for sc, entry, reasons in scored[:top_k]:
        if sc <= 0 and len(selected_entries) >= 2:
            continue
        selected_entries.append(entry)
        selected_names.add(entry["table"])
        selected_meta.append(
            {
                "table": entry["table"],
                "domain": entry["domain"],
                "score": round(sc, 2),
                "reasons": reasons or ["默认核心关联表"],
            }
        )

    # Fallback: if query was too vague, guarantee orders + categories + products
    if not selected_entries:
        for t in ("orders", "categories", "products"):
            entry = next(e for e in SCHEMA_CATALOG if e["table"] == t)
            selected_entries.append(entry)
            selected_names.add(t)
            selected_meta.append({"table": t, "domain": entry["domain"], "score": 1.0, "reasons": ["兜底核心表"]})

    # 1-hop FK bridge expansion (e.g., order_items -> orders / products)
    # Only add at most 1 bridge table if referenced directly by selected tables
    catalog_by_name = {e["table"]: e for e in SCHEMA_CATALOG}
    for entry in list(selected_entries):
        if len(selected_entries) >= top_k + 1:
            break
        for fk in entry["foreign_keys"]:
            target = fk.split("->")[-1].strip().split(".")[0]
            if target in catalog_by_name and target not in selected_names:
                target_entry = catalog_by_name[target]
                selected_entries.append(target_entry)
                selected_names.add(target)
                selected_meta.append(
                    {
                        "table": target,
                        "domain": target_entry["domain"],
                        "score": 1.5,
                        "reasons": [f"外键关联:{entry['table']}"],
                    }
                )
                break

    full_ddl = "\n\n".join(_format_table_ddl(e) for e in SCHEMA_CATALOG)
    pruned_ddl = "\n\n".join(_format_table_ddl(e) for e in selected_entries)

    full_tokens = _estimate_tokens(full_ddl)
    pruned_tokens = _estimate_tokens(pruned_ddl)
    saved_pct = round((1 - pruned_tokens / max(1, full_tokens)) * 100, 1)

    return {
        "total_tables": len(SCHEMA_CATALOG),
        "selected_count": len(selected_entries),
        "selected_tables": selected_meta,
        "pruned_tables": [e["table"] for e in SCHEMA_CATALOG if e["table"] not in selected_names],
        "ddl_context": pruned_ddl,
        "token_stats": {
            "full_tokens_est": full_tokens,
            "pruned_tokens_est": pruned_tokens,
            "saved_percent": saved_pct,
        },
    }
