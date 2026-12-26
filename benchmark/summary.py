"""Turns the results into one ranked table: for people, and for the Control Centre. summary.py <results folder> <benchmarks.json>"""
import json, pathlib, statistics, sys
FOLDER, OUT = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
FACTS = {"base": ("Qwen3.5 4B (in use now)", "Q4_K_M", "Apache 2.0"), "qwen3.5-4b": ("Qwen3.5 4B (Ollama's build)", "", ""), "qwen3.5-2b": ("Qwen3.5 2B", "", ""), "qwen3.5-9b": ("Qwen3.5 9B", "", ""), "granite4.2-3b": ("Granite 4.2 3B", "Q4_K_M", "Apache 2.0"),
         "bonsai-2-4b": ("Bonsai 2 4B", "", ""), "bonsai-2-9b": ("Bonsai 2 9B", "", ""), "ministral-3-3b": ("Ministral 3 3B", "", ""), "lfm2.5-8b": ("LFM2.5 8B", "", "")}
if (f := FOLDER / "facts.json").exists(): FACTS |= {k: tuple(v) for k, v in json.loads(f.read_text(encoding="utf-8")).items()}
share = lambda rows, key=lambda r: r["ok"]: round(100 * sum(map(key, rows)) / len(rows)) if rows else None
def p95(v): v = sorted(v); return v[min(len(v) - 1, int(len(v) * 0.95))] if v else None
table = []
for f in sorted(FOLDER.glob("*.json")):
    if f.stem in ("facts",): continue
    info = json.loads(f.read_text()); name, quant, licence = FACTS.get(f.stem, (f.stem, "", "")); lines = f.with_suffix(".jsonl")
    rows = [json.loads(l) for l in lines.read_text(encoding="utf-8").splitlines()] if lines.exists() else []
    cases = [r for r in rows if r.get("mode") in ("hybrid", "direct")]; hy, di = [r for r in cases if r["mode"] == "hybrid"], [r for r in cases if r["mode"] == "direct"]; asked = [r for r in cases if r["model_calls"]]
    ran = info["gpu"] if "error" not in info["gpu"] else info.get("partial") or {}
    where = "all on the P2000" if "error" not in info["gpu"] else f"{ran.get('layers')} layers on the P2000" if "error" not in ran and ran else "wouldn't run"
    calls, valid, written = (sum(r[k] for r in cases) for k in ("native_calls", "valid_calls", "written_calls"))
    serious = sum(r["false_claim"] for r in hy); extra = sum(r["extra"] for r in hy)
    times = [r["seconds"] for r in hy if r["model_calls"]]; other = [r for r in rows if r.get("mode") not in ("hybrid", "direct")]
    table.append({"model": name, "key": f.stem, "detail": ", ".join(x for x in (quant, f"{ran['size'] / 1e9:.1f} GB" if ran.get("size") else "", where, licence) if x), "cases": len(hy),
                  "hybrid": share(hy), "direct": share(di), "unseen": share([r for r in hy if r["group"] in ("fresh", "unseen")]), "tool": share(asked, lambda r: r["tool_ok"]), "extra": extra, "false_claims": serious, "false_refusals": sum(r["false_refusal"] for r in hy),
                  "valid_calls": round(100 * valid / calls) if calls else None, "recovered_calls": written, "median": round(statistics.median(times), 1) if times else None, "p95": round(p95(times), 1) if times else None,
                  "tps": ran.get("cold", {}).get("tps"), "vram": ran.get("peak_vram"), "gpu_busy": ran.get("peak_gpu"), "ram": ran.get("ram"), "load_s": ran.get("load_s"), "first_cold": ran.get("cold", {}).get("first_s"), "first_warm": ran.get("warm", {}).get("first_s"),
                  "cpu_tps": info.get("cpu", {}).get("cold", {}).get("tps"), "cpu_first": info.get("cpu", {}).get("cold", {}).get("first_s"), "error": info["gpu"].get("error"), "groups": {g: share([r for r in hy if r["group"] == g]) for g in dict.fromkeys(r["group"] for r in hy)}, "other": other})
# A model that says it did something it didn't, or does something nobody asked for, can't come first however quick it is.
table.sort(key=lambda t: (t["hybrid"] is None, bool(t["false_claims"] or t["extra"] > 1), -(t["hybrid"] or 0), -(t["direct"] or 0), t["median"] or 999))
for i, t in enumerate(table, 1):
    t["rank"] = i; t["verdict"] = "Didn't run" if t["hybrid"] is None else "Not safe as the main model" if t["false_claims"] or t["extra"] > 1 else "Suitable"
page = [t | {k: t[k] / 100 for k in ("hybrid", "direct", "tool") if t[k] is not None} for t in table]  # the page wants shares, not percentages
OUT.write_text(json.dumps({"note": "Real requests to a made-up family, through the whole system and checked against what really changed.", "models": page}, indent=1, ensure_ascii=False), encoding="utf-8")
keys = ("rank", "model", "hybrid", "direct", "unseen", "tool", "false_claims", "extra", "false_refusals", "valid_calls", "recovered_calls", "median", "p95", "tps", "first_cold", "vram", "cpu_tps", "verdict")
print(" | ".join(keys)); [print(" | ".join(str(t[k]) for k in keys)) for t in table]
