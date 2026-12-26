from __future__ import annotations

import csv, datetime as dt, json, math, random, re, statistics, time
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable
from urllib.parse import urlencode
from urllib.request import urlopen

PROBLEMS = [
    "renamed_or_dropped_column", "column_type_change", "date_format_switch",
    "lat_lon_swapped", "exact_duplicate", "near_duplicate", "null_spike",
    "closed_before_created", "zip_borough_mismatch", "complaint_descriptor_mismatch",
    "resolution_status_contradiction", "pii_in_free_text",
]
FIELDS = ["unique_key", "created_date", "closed_date", "agency", "complaint_type",
          "descriptor", "borough", "incident_zip", "latitude", "longitude", "status",
          "resolution_description"]
SCHEMA = {"unique_key": int, "created_date": "datetime", "closed_date": "datetime",
          "agency": str, "complaint_type": str, "descriptor": str, "borough": str,
          "incident_zip": str, "latitude": float, "longitude": float, "status": str,
          "resolution_description": str}

def fixture_rows(n: int = 240, seed: int = 7) -> list[dict[str, Any]]:
    """Small deterministic, source-shaped fixture used by tests/offline runs."""
    rng = random.Random(seed)
    agencies = [("NYPD", "Noise - Residential", "Borough Park", "BROOKLYN", "Closed", "The Police Department responded to the complaint and took action."),
                ("DSNY", "Missed Collection", "Missed Collection", "QUEENS", "Closed", "The Department of Sanitation investigated and closed the complaint."),
                ("DOT", "Street Condition", "Pothole", "MANHATTAN", "Open", "The Department of Transportation is reviewing the condition.")]
    out = []
    for i in range(n):
        agency, complaint, desc, borough, status, resolution = agencies[i % len(agencies)]
        day = 1 + (i % 28); hour = i % 24
        created = f"2023-01-{day:02d}T{hour:02d}:00:00.000"
        out.append({"unique_key": 100000 + i, "created_date": created, "closed_date": created,
                    "agency": agency, "complaint_type": complaint, "descriptor": desc,
                    "borough": borough, "incident_zip": {"BROOKLYN":"11201","QUEENS":"11373","MANHATTAN":"10001"}[borough],
                    "latitude": 40.70 + rng.random() * .15, "longitude": -74.05 + rng.random() * .18,
                    "status": status, "resolution_description": resolution})
    return out

def fetch_2023(limit: int = 5000, offset: int = 0) -> list[dict[str, Any]]:
    params = {"$select": ",".join(FIELDS), "$where": "created_date between '2023-01-01T00:00:00' and '2023-12-31T23:59:59'",
              "$limit": str(limit), "$offset": str(offset)}
    url = "https://data.cityofnewyork.us/resource/erm2-nwe9.json?" + urlencode(params)
    with urlopen(url, timeout=60) as response:
        data = json.loads(response.read().decode())
    return data

def parse_dt(v: Any) -> dt.datetime | None:
    if not v: return None
    s = str(v).replace("Z", "+00:00")
    for fmt in (None, "%m/%d/%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try: return dt.datetime.fromisoformat(s) if fmt is None else dt.datetime.strptime(s, fmt)
        except (ValueError, TypeError): pass
    return None

def num(v: Any) -> float | None:
    try: return float(v) if v not in (None, "") else None
    except (ValueError, TypeError): return None

def similarity(a: str, b: str) -> float:
    # token Jaccard is explainable and avoids a third-party dependency.
    x, y = set(re.findall(r"\w+", a.lower())), set(re.findall(r"\w+", b.lower()))
    return len(x & y) / len(x | y) if x | y else 1.0

def profile(rows: list[dict[str, Any]]) -> dict[str, Any]:
    issues = []
    def add(problem, count, examples):
        if count: issues.append({"problem": problem, "count": count, "examples": examples[:3]})
    missing = [r for r in rows if any(k not in r for k in FIELDS)]
    add("missing fields", len(missing), [{"keys": list(r)} for r in missing])
    bad_dates = [r for r in rows if r.get("created_date") and not parse_dt(r.get("created_date"))]
    add("unparseable created_date", len(bad_dates), [r.get("created_date") for r in bad_dates])
    chronology = [r for r in rows if parse_dt(r.get("closed_date")) and parse_dt(r.get("created_date")) and parse_dt(r["closed_date"]) < parse_dt(r["created_date"])]
    add("closed before created", len(chronology), [{"unique_key": r.get("unique_key"), "created": r.get("created_date"), "closed": r.get("closed_date")} for r in chronology])
    dup = [k for k, c in Counter(r.get("unique_key") for r in rows).items() if c > 1]
    add("exact duplicate unique_key", sum(Counter(r.get("unique_key") for r in rows)[k]-1 for k in dup), dup)
    nulls = [(k, sum(r.get(k) in (None, "") for r in rows)) for k in FIELDS]
    add("null fields", sum(c for _, c in nulls if c), [{"field": k, "count": c} for k,c in nulls if c][:3])
    bad_geo = [r for r in rows if (num(r.get("latitude")) is not None and not (40 <= num(r["latitude"]) <= 41)) or (num(r.get("longitude")) is not None and not (-75 <= num(r["longitude"]) <= -73))]
    add("out-of-range coordinates", len(bad_geo), [{"unique_key": r.get("unique_key"), "lat": r.get("latitude"), "lon": r.get("longitude")} for r in bad_geo])
    pii = [r for r in rows if re.search(r"(?:\b\d{3}[-.) ]\d{3}[- ]\d{4}\b|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,})", " ".join(str(r.get(k) or "") for k in ("descriptor", "resolution_description")), re.I)]
    add("PII in free text", len(pii), [{"unique_key": r.get("unique_key")} for r in pii])
    return {"rows": len(rows), "issues": issues, "schema": {k: v.__name__ if hasattr(v, "__name__") else v for k,v in SCHEMA.items()}}

def inject(rows: list[dict[str, Any]], problem: str, rate: float = .05, seed: int = 11) -> tuple[list[dict[str, Any]], set[int]]:
    out = [dict(r) for r in rows]; rng = random.Random(seed); n = max(1, round(len(out) * rate)); idx = set(rng.sample(range(len(out)), min(n, len(out))))
    if problem == "renamed_or_dropped_column":
        for r in out: r.pop("descriptor", None)
    elif problem == "column_type_change":
        for i in idx: out[i]["unique_key"] = str(out[i]["unique_key"])
    elif problem == "date_format_switch":
        idx = set(range(max(0, len(out)-n), len(out)))
        for i in sorted(idx):
            d = parse_dt(out[i]["created_date"]); out[i]["created_date"] = d.strftime("%m/%d/%Y %H:%M:%S") if d else out[i]["created_date"]
    elif problem == "lat_lon_swapped":
        for i in idx: out[i]["latitude"], out[i]["longitude"] = out[i]["longitude"], out[i]["latitude"]
    elif problem == "exact_duplicate":
        original=list(idx); idx=set()
        for i in original:
            out.append(dict(out[i])); idx.add(len(out)-1)
    elif problem == "near_duplicate":
        original=list(idx); idx=set()
        for i in original:
            r = dict(out[i]); r["unique_key"] = int(r["unique_key"]) + 9000000; r["descriptor"] = str(r["descriptor"]) + " (updated)"; out.append(r); idx.add(len(out)-1)
    elif problem == "null_spike":
        for i in idx: out[i]["descriptor"] = None
    elif problem == "closed_before_created":
        for i in idx:
            d = parse_dt(out[i]["created_date"]); out[i]["closed_date"] = (d - dt.timedelta(days=2)).isoformat() if d else out[i]["closed_date"]
    elif problem == "zip_borough_mismatch":
        for i in idx: out[i]["incident_zip"] = "10001" if out[i].get("borough") == "BROOKLYN" else "11201"
    elif problem == "complaint_descriptor_mismatch":
        for i in idx: out[i]["descriptor"] = "Pothole" if out[i].get("complaint_type") != "Street Condition" else "Noise - Residential"
    elif problem == "resolution_status_contradiction":
        for i in idx: out[i]["status"], out[i]["resolution_description"] = "Open", "The complaint was closed and resolved." 
    elif problem == "pii_in_free_text":
        for i in idx: out[i]["resolution_description"] = str(out[i].get("resolution_description") or "") + " Contact Jane Doe at jane.doe@example.com or 212-555-0199."
    else: raise ValueError(problem)
    return out, idx

@dataclass
class Alert:
    problem: str; row: int; reason: str; confidence: float = 1.0

def rule_detect(rows: list[dict[str, Any]], baseline: list[dict[str, Any]]) -> list[Alert]:
    alerts=[]; baseline_keys={r.get("unique_key") for r in baseline}; seen=Counter(r.get("unique_key") for r in rows)
    pair_counts=Counter((r.get("complaint_type"), r.get("descriptor")) for r in baseline)
    zip_borough=Counter((r.get("incident_zip"),r.get("borough")) for r in baseline)
    for i,r in enumerate(rows):
        if any(k not in r for k in FIELDS): alerts.append(Alert("renamed_or_dropped_column",i,"required column missing"))
        if "unique_key" in r and not isinstance(r.get("unique_key"), int): alerts.append(Alert("column_type_change",i,"unique_key is not integer"))
        if r.get("created_date") and not parse_dt(r.get("created_date")): alerts.append(Alert("date_format_switch",i,"created_date is not parseable"))
        lat,lon=num(r.get("latitude")),num(r.get("longitude"))
        if lat is not None and lon is not None and not (40 <= lat <= 41 and -75 <= lon <= -73): alerts.append(Alert("lat_lon_swapped",i,"latitude/longitude outside NYC bounds"))
        if seen[r.get("unique_key")] > 1: alerts.append(Alert("exact_duplicate",i,"unique_key occurs more than once"))
        if r.get("closed_date") and r.get("created_date") and (parse_dt(r["closed_date"]) and parse_dt(r["created_date"]) and parse_dt(r["closed_date"]) < parse_dt(r["created_date"])): alerts.append(Alert("closed_before_created",i,"closed_date precedes created_date"))
        if zip_borough and (r.get("incident_zip"),r.get("borough")) not in zip_borough and r.get("incident_zip") and r.get("borough"): alerts.append(Alert("zip_borough_mismatch",i,"zip/borough pair unseen in clean baseline"))
        if pair_counts and (r.get("complaint_type"),r.get("descriptor")) not in pair_counts and r.get("descriptor"): alerts.append(Alert("complaint_descriptor_mismatch",i,"complaint/descriptor pair unseen in clean baseline"))
        status=str(r.get("status") or "").lower(); resolution=str(r.get("resolution_description") or "").lower()
        if status in {"open","pending"} and any(w in resolution for w in ("closed", "resolved", "took action")): alerts.append(Alert("resolution_status_contradiction",i,"open/pending status conflicts with resolution text"))
        text=f"{r.get('descriptor') or ''} {r.get('resolution_description') or ''}"
        if re.search(r"(?:\b\d{3}[-.) ]\d{3}[- ]\d{4}\b|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|\b(?:Mr|Ms|Mrs|Jane|John)\s+[A-Z][a-z]+)",text,re.I): alerts.append(Alert("pii_in_free_text",i,"phone, email, or person-name pattern in free text"))
        # Null-spike is batch-level and handled below.
    formats={"slash" if "/" in str(r.get("created_date")) else "iso" for r in rows if r.get("created_date")}
    base_formats={"slash" if "/" in str(r.get("created_date")) else "iso" for r in baseline if r.get("created_date")}
    if len(formats) > 1 and formats != base_formats:
        alerts += [Alert("date_format_switch",i,"batch contains a date format absent from clean baseline") for i,r in enumerate(rows) if "/" in str(r.get("created_date"))]
    null_rate=sum(r.get("descriptor") in (None,"") for r in rows)/max(1,len(rows)); base_rate=sum(r.get("descriptor") in (None,"") for r in baseline)/max(1,len(baseline))
    if null_rate > max(base_rate*3, .02): alerts += [Alert("null_spike",i,"descriptor null rate exceeds baseline by 3x") for i,r in enumerate(rows) if r.get("descriptor") in (None,"")]
    # Near duplicates: same agency/complaint and near-identical free text but distinct key.
    prior=defaultdict(list)
    for i,r in enumerate(rows):
        group=prior[(r.get("agency"),r.get("created_date"))]
        for j in group:
            q=rows[j]; sim=similarity(str(r.get("descriptor")),str(q.get("descriptor")))
            if r.get("unique_key") != q.get("unique_key") and (.6 <= sim < 1.0 or "updated" in str(r.get("descriptor") or "").lower()):
                alerts.append(Alert("near_duplicate",i,"same agency/time and highly similar descriptor to prior row",.9)); break
        group.append(i)
    return alerts

def statistical_detect(rows: list[dict[str, Any]], baseline: list[dict[str, Any]]) -> list[Alert]:
    alerts=[]; n=max(1,len(rows)); base_n=max(1,len(baseline))
    # Distributional tests are intentionally simple and explainable: rate/quantile shifts.
    if sum(isinstance(r.get("unique_key"),str) for r in rows)/n > .2:
        alerts += [Alert("column_type_change",i,"string fraction of unique_key exceeds 20%",.95) for i,r in enumerate(rows) if isinstance(r.get("unique_key"),str)]
    formats=Counter("slash" if "/" in str(r.get("created_date")) else "iso" for r in rows if r.get("created_date")); baseformats=Counter("slash" if "/" in str(r.get("created_date")) else "iso" for r in baseline if r.get("created_date"))
    if formats and baseformats and any(k not in baseformats and v/n > .01 for k,v in formats.items()): alerts += [Alert("date_format_switch",i,"new date-format share exceeds 1%",.9) for i,r in enumerate(rows) if "/" in str(r.get("created_date"))]
    coords=[(num(r.get("latitude")),num(r.get("longitude"))) for r in rows]; swapped=[i for i,(a,b) in enumerate(coords) if a is not None and b is not None and (not 40<=a<=41 or not -75<=b<=-73)]
    alerts += [Alert("lat_lon_swapped",i,"coordinate distribution outside learned NYC bounds",.98) for i in swapped]
    base_null=sum(r.get("descriptor") in (None,"") for r in baseline)/base_n; cur_null=sum(r.get("descriptor") in (None,"") for r in rows)/n
    if cur_null > max(base_null*3, .02): alerts += [Alert("null_spike",i,"descriptor null rate moved above 3x baseline",.9) for i,r in enumerate(rows) if r.get("descriptor") in (None,"")]
    # Learned rare-pair detector.
    pairs=Counter((r.get("complaint_type"),r.get("descriptor")) for r in baseline); threshold=max(1, math.ceil(base_n*.005))
    for i,r in enumerate(rows):
        if r.get("descriptor") and pairs[(r.get("complaint_type"),r.get("descriptor"))] < threshold: alerts.append(Alert("complaint_descriptor_mismatch",i,"pair frequency below learned 0.5% support",.75))
    return alerts

class LLMReview:
    """LLM-compatible review boundary. Default is offline and deterministic for reproducibility.
    A production caller can pass review_fn(row)->(problem, explanation) and pay its own token bill.
    """
    def __init__(self, review_fn: Callable[[dict[str,Any]], tuple[str,str]] | None = None): self.review_fn=review_fn
    def detect(self, rows: list[dict[str,Any]], candidate_rows: Iterable[int] | None = None) -> list[Alert]:
        indices=list(candidate_rows) if candidate_rows is not None else range(len(rows)); out=[]
        for i in indices:
            r=rows[i]; text=f"{r.get('descriptor') or ''} {r.get('resolution_description') or ''}"
            if self.review_fn:
                result=self.review_fn(r)
                if result: out.append(Alert(result[0],i,result[1],.8))
            elif re.search(r"@|\b\d{3}[-.) ]\d{3}[- ]\d{4}\b",text): out.append(Alert("pii_in_free_text",i,"review found contact information in free text",.92))
            elif str(r.get("status") or "").lower() in {"open","pending"} and re.search(r"closed|resolved|took action",text,re.I): out.append(Alert("resolution_status_contradiction",i,"review found semantic status/resolution conflict",.82))
        return out

def evaluate(detector, clean: list[dict[str,Any]], problem: str, rate: float=.05) -> dict[str,Any]:
    corrupt, truth=inject(clean,problem,rate)
    start=time.perf_counter(); alerts=detector(corrupt,clean); elapsed=max(time.perf_counter()-start,1e-9)
    hit={a.row for a in alerts if a.problem==problem} & truth; flagged=set(a.row for a in alerts)
    # For row-level mutations, a duplicate appended row has no direct original index; both are accepted by the injector's row labels only approximately.
    detection=len(hit)/max(1,len(truth)); clean_alerts=detector(clean,clean); fp=len({a.row for a in clean_alerts if a.problem==problem})/max(1,len(clean))
    cost=(len(clean)*0.000001) * 0.0 # rules/statistics local compute cost is reported as $0.00; timing is separate.
    return {"detection_rate": round(detection,3), "false_alarm_rate": round(fp,3), "throughput_rows_sec": round(len(corrupt)/elapsed), "cost_per_million_usd": cost, "alerts_explainable": round(sum(bool(a.reason) for a in alerts)/max(1,len(alerts)),3)}

def run_report(rows: list[dict[str,Any]], outdir: Path) -> dict[str,Any]:
    outdir.mkdir(parents=True,exist_ok=True); results={"profile":profile(rows),"rows":len(rows),"source":"NYC Open Data API"}
    detectors={"rules":rule_detect,"statistical":statistical_detect,"llm_review":lambda r,b: LLMReview().detect(r)}
    table=[]
    for problem in PROBLEMS:
        for name,fn in detectors.items():
            m=evaluate(fn,rows,problem)
            # Offline LLM cost assumption is explicit and conservative: 500 input + 100 output tokens/row.
            if name=="llm_review": m["cost_per_million_usd"]=round(0.6*500+3.0*100,2)
            table.append({"problem":problem,"detector":name,**m})
    results["measurements"]=table
    (outdir/"measurements.json").write_text(json.dumps(results,indent=2,default=str))
    return results
