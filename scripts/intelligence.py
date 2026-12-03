"""Read-only event aggregation and public JSON for the radar dashboard.

No LLM and no network calls: scores describe retrieval priority, not truth,
editorial quality or disaster severity. Never marks items as shown.
"""
import os, re, json, html, datetime as dt
from collections import Counter
from difflib import SequenceMatcher
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def clean_text(s):
    return re.sub(r"\s+", " ", s or "").strip()


def canonical_url(url):
    try:
        p = urlsplit(url)
        query = [(k, v) for k, v in parse_qsl(p.query)
                 if not k.lower().startswith("utm_") and k.lower() not in {"spm", "gclid", "fbclid"}]
        return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path.rstrip("/") or "/",
                           urlencode(query), ""))
    except Exception:
        return url


def title_key(title):
    # Google News commonly appends ' - Publisher'; it is not part of a headline.
    s = re.sub(r"\s+[-–—]\s+[^-–—]{1,40}$", "", title or "").lower()
    return re.sub(r"[^\w\u4e00-\u9fff]+", " ", s).strip()


def title_tokens(title):
    s = title_key(title)
    en = set(re.findall(r"[a-z0-9]{3,}", s))
    # Character trigrams allow Chinese matching without a semantic hallucination.
    zh = "".join(re.findall(r"[\u4e00-\u9fff]+", s))
    return en | {zh[i:i+3] for i in range(max(0, len(zh)-2))}


def similarity(a, b):
    ka, kb = title_key(a), title_key(b)
    if not ka or not kb:
        return 0.0
    ta, tb = title_tokens(a), title_tokens(b)
    jaccard = len(ta & tb) / max(1, len(ta | tb))
    return max(SequenceMatcher(None, ka, kb).ratio(), jaccard)


def parse_date(s):
    if not s:
        return None
    try:
        d = dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return d.replace(tzinfo=dt.timezone.utc) if d.tzinfo is None else d.astimezone(dt.timezone.utc)
    except ValueError:
        try:
            import email.utils
            d = email.utils.parsedate_to_datetime(s)
            return d.replace(tzinfo=dt.timezone.utc) if d.tzinfo is None else d.astimezone(dt.timezone.utc)
        except Exception:
            try:
                return dt.datetime.fromisoformat(s[:10]).replace(tzinfo=dt.timezone.utc)
            except (ValueError, TypeError):
                return None


def recency(published, now):
    d = parse_date(published)
    if not d:
        return 0.5, None
    days = max(0.0, (now-d).total_seconds()/86400)
    # A source timestamp, not an assertion of first publication.
    return round(1/(1+days/3), 3), round(days, 1)


SECTION_TAGS = [
    ("华南三省", {"south_china", "gd", "gx", "hi"}),
    ("科研", {"journal", "institution"}),
    ("产业界", {"industry_satellite"}),
    ("政府部门", {"gov"}),
    ("公司", {"industry_agri_company"}),
]


def section_for(tags):
    return next((name for name, keys in SECTION_TAGS if keys & set(tags)), "其他")


def score_breakdown(row, selected=False):
    base = float(row["base_weight"] or 3)
    score = float(row["score"] or base)
    effective = score/base if base else 1.0
    freshness, age = recency(row["published"], dt.datetime.now(dt.timezone.utc))
    return {
        "source_weight": round(min(10, base)/10, 3),
        "preference_and_age": round(effective, 3),
        "freshness": freshness,
        "published_age_days": age,
        "formula": "来源基础权重×反馈及新闻时效衰减，另展示发布时间新鲜度；不代表内容真实性或灾害等级",
    }


def item_payload(row):
    tags = json.loads(row["source_tags"] or "[]")
    return {
        "id": row["id"], "title": clean_text(row["title"]), "url": row["url"],
        "canonical_url": canonical_url(row["url"]), "source": row["source_name"],
        "section": section_for(tags), "tags": tags, "published": row["published"],
        "summary": clean_text(row["summary"]), "base_weight": row["base_weight"],
        "score": row["score"], "selected": bool(row["shown"] == 1),
        "explanation": score_breakdown(row, row["shown"] == 1),
    }


def cluster_items(items):
    """Conservative deterministic merging; auditable reason on every joined item."""
    events = []
    for item in sorted(items, key=lambda x: (parse_date(x["published"]) or dt.datetime.min.replace(tzinfo=dt.timezone.utc)), reverse=True):
        key = item["canonical_url"]
        match, method, sim = None, None, 0.0
        for e in events:
            if e["_urls"].get(key):
                match, method, sim = e, "canonical_url", 1.0
                break
        if match is None:
            best = (0, None)
            # Compare against recent headlines only. Older clusters cannot
            # form a new same-day event, and this avoids O(history²) scans.
            current_day = (parse_date(item["published"]) or dt.datetime.min.replace(tzinfo=dt.timezone.utc)).date()
            for e in events:
                primary_item = e["items"][0]
                primary_day = (parse_date(primary_item["published"]) or dt.datetime.min.replace(tzinfo=dt.timezone.utc)).date()
                if abs((primary_day-current_day).days) > 2:
                    continue
                primary = primary_item["title"]
                s = similarity(primary, item["title"])
                if s > best[0]:
                    best = (s, e)
            # Conservative on purpose: summaries are not used to invent links between reports.
            if best[0] >= 0.88:
                match, method, sim = best[1], "title_similarity", round(best[0], 3)
        if match:
            match["items"].append(item)
            match["_urls"][key] = True
            match["merge_log"].append({"item_id": item["id"], "reason": method, "similarity": sim})
        else:
            events.append({"items": [item], "_urls": {key: True}, "merge_log": []})
    return events


def public_event(event, index):
    items = sorted(event["items"], key=lambda x: (x["score"] or 0, x["published"] or ""), reverse=True)
    sources = list(dict.fromkeys(x["source"] for x in items))
    newest = max((x["published"] or "" for x in items), default="")
    heat = round(min(1.0, (len(sources)-1)/3), 3) if len(sources) > 1 else 0
    primary = items[0].copy()
    primary["id"] = f"event-{index:04d}"
    primary.update({
        "sources": sources, "source_count": len(sources), "report_count": len(items),
        "selected": any(x["selected"] for x in items), "selected_report_count": sum(x["selected"] for x in items),
        "latest": newest, "heat": heat, "related": [{k: x[k] for k in ("id", "title", "url", "source", "published", "selected", "summary")} for x in items],
        "merge_log": event["merge_log"],
        "heat_explanation": f"按{len(sources)}个配置内来源聚合；仅表示来源覆盖，不是独立事实核验或灾害严重度。",
    })
    return primary


def export_payload(conn=None, days=7, max_items=600, now=None):
    """Read-only bounded recent feed plus 30-day selected archive."""
    now = now or dt.datetime.now(dt.timezone.utc)
    # Bounded candidates; monthly selected archive is intentionally smaller.
    lower = (now-dt.timedelta(days=30)).isoformat()
    upper = (now+dt.timedelta(days=1)).isoformat()
    candidate_rows = conn.execute("""SELECT id,title,url,source_name,source_tags,published,
        summary,base_weight,score,shown FROM items
        WHERE published>=? AND published<=? AND shown=0
        ORDER BY id DESC LIMIT 2000""", (lower,upper)).fetchall()
    selected_rows = conn.execute("""SELECT id,title,url,source_name,source_tags,published,
        summary,base_weight,score,shown FROM items WHERE shown=1
        ORDER BY id DESC LIMIT 1000""").fetchall()
    candidate_dates = [parse_date(r["published"]) for r in candidate_rows if parse_date(r["published"])]
    reference = now
    if candidate_dates and max(candidate_dates) < now-dt.timedelta(days=days):
        reference = max(candidate_dates)
    stale = reference < now-dt.timedelta(days=days)
    cutoff = reference-dt.timedelta(days=days)
    selected_cutoff = reference-dt.timedelta(days=30)
    recent = []
    for row in candidate_rows:
        d=parse_date(row["published"])
        if d and cutoff<=d<=reference+dt.timedelta(days=1):
            recent.append(item_payload(row))
    selected=[]
    for row in selected_rows:
        d=parse_date(row["published"])
        # Source's future issue date is kept as metadata: journals may be online-first.
        if d and selected_cutoff<=d:
            selected.append(item_payload(row))
    undated=conn.execute("SELECT count(*) FROM items WHERE published IS NULL OR published='' LIMIT 1000").fetchone()[0]
    candidate_truncated=len(recent)>max_items
    recent=recent[:max_items]
    pool={x["id"]:x for x in selected+recent}
    candidate_events = [public_event(e,i+1) for i,e in enumerate(cluster_items(recent))]
    events = [public_event(e,i+1) for i,e in enumerate(cluster_items(list(pool.values())))]
    selected_count_total = sum(1 for e in events if e["selected"])
    hot = sorted([e for e in candidate_events if e["source_count"]>=2],
                 key=lambda e:(e["source_count"],e["latest"]),reverse=True)
    src_count=Counter(x["source"] for x in recent)
    selected_count=Counter(x["source"] for x in selected if x["selected"])
    error_row=conn.execute("SELECT v FROM meta WHERE k='last_run_errors'").fetchone()
    run_row=conn.execute("SELECT v FROM meta WHERE k='last_run_at'").fetchone()
    partial_row=conn.execute("SELECT v FROM meta WHERE k='last_run_partials'").fetchone()
    try: errors=json.loads(error_row["v"]) if error_row else []
    except json.JSONDecodeError: errors=[]
    try: partial_records=json.loads(partial_row["v"]) if partial_row else []
    except json.JSONDecodeError: partial_records=[]
    errors_by_source={e.get("source"):e.get("error") for e in errors if isinstance(e,dict)}
    partial_sources={p.get("source") for p in partial_records if isinstance(p,dict)}
    with open(os.path.join(BASE,"config","sources.json"),encoding="utf-8") as f: config=json.load(f)
    sources=[]
    for source in config:
        if not source.get("enabled",True): continue
        name=source["name"]
        error=errors_by_source.get(name)
        status="stale" if stale else "error" if error else "degraded" if name in partial_sources else "unknown" if not run_row else "ok"
        detail=next((p for p in partial_records if isinstance(p,dict) and p.get("source")==name),None)
        sources.append({"name":name,"window_items":src_count[name],"selected_items":selected_count[name],
            "latest_error":error,"partial_errors":detail.get("partial_errors",[]) if detail else [],
            "status":status,"base_weight":source.get("base_weight",3)})
    return {
      "schema_version":1,"generated_at":now.isoformat(),
      "window":{"days":days,"start":cutoff.isoformat(),"end":reference.isoformat(),
        "stale_archive":stale,"candidate_truncated":candidate_truncated,
        "selected_days":30,"undated_excluded":undated,
        "basis":"候选池按源 published 时间取近7日（旧库显示最近采集期）；精选另按同时间取近30日。无日期不冒充最新。"},
      "metrics":{"reports":len(recent),"events":len(events),"selected":selected_count_total,
        "multi_source_events":len(hot),"latest_collection_status":run_row["v"] if run_row else None},
      "candidate_metrics":{"reports":len(recent),"events":len(candidate_events),"sources":len(src_count)},
      "sources":sorted(sources,key=lambda s:s["window_items"],reverse=True),
      "hot_events":hot[:20],"events":events,
      "note":"多来源是规则聚合结果，不是独立事实核验；评分是筛选排序，不是灾害预警。",
    }

def export_to_docs():
    import db
    db.init_schema()
    conn = db.get_conn()
    try:
        payload = export_payload(conn)
    finally:
        conn.close()
    target = os.path.join(BASE, "docs", "data", "latest.json")
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2, allow_nan=False)
    events_with_log = sum(1 for e in payload["events"] if e["merge_log"])
    log = {"generated_at": payload["generated_at"], "strategy": "canonical_url_or_title_similarity_v1",
           "merge_strategy_note": "Conservative lexical clustering only; does not claim semantic equivalence.",
           "events": [{"event_id": e["id"], "title": e["title"], "merges": e["merge_log"]}
                      for e in payload["events"] if e["merge_log"]]}
    with open(os.path.join(BASE, "docs", "data", "merge-log.json"), "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False, indent=2)
    print(f"✓ docs/data/latest.json ({payload['metrics']['reports']} reports → {payload['metrics']['events']} events)")
    print(f"✓ docs/data/merge-log.json ({events_with_log} events with audit entries)")


if __name__ == "__main__":
    export_to_docs()
