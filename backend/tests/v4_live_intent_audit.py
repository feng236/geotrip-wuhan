"""Audit raw intent replies without rule merging, model retries, or default-filled fields."""
import asyncio
from collections import Counter
import json
import sys
from pathlib import Path

from v4_user_cases import cases
from v4_diverse_intent_cases import diverse_cases
from v4_fresh_intent_cases import fresh_cases
from app.agent_service.intent_service import normalize_model_intent, parse_intent, TravelIntent
from app.agent_service.llm_client import LlmClient
from openai import AsyncOpenAI


def edge_cases():
    scenarios = [
        ("早饭别管，我们自己解决，{place}上午去。", {"breakfast_self_service": True}),
        ("{place}排进去，第一顿饭吃午餐就行。", {"needs_breakfast": False}),
        ("{place}附近住宿先别管，不用找酒店。", {"needs_hotel": False}),
        ("{place}一定要去，交通怎么方便怎么来，预算还没定。", {"budget_provided": False}),
        ("我们两个人去{place}，先不定预算，不是人均两千。", {"people": 2, "budget_provided": False}),
        ("去{place}玩两天，不坐地铁，全程打车。", {"days": 2, "transport_mode": "driving"}),
    ]
    for idx, (template, expected) in enumerate(scenarios):
        for place_idx, place in enumerate(("黄鹤楼", "武汉大学", "江汉路", "东湖听涛景区", "古德寺")):
            yield {"id": f"EDGE-{idx + 1}-{place_idx + 1}", "input": template.format(place=place),
                   "expected": expected}


class Captured(BaseException):
    pass


class Capture:
    def is_configured(self):
        return True

    async def complete_json(self, system_prompt, user_prompt, *, validator, schema):
        self.system_prompt = system_prompt
        self.schema = schema
        raise Captured


async def main():
    rows = list(edge_cases()) if "--edge" in sys.argv else [row for row in cases() if row["group"] == "intent"]
    if "--diverse" in sys.argv:
        rows = list(diverse_cases())
        assert len(rows) == len({row["input"] for row in rows}) == 1000
    if "--fresh" in sys.argv:
        rows = list(fresh_cases())
        assert len(rows) == len({row["input"] for row in rows}) == 500
    if "--prompt" in sys.argv:
        prompt_path = Path(sys.argv[sys.argv.index("--prompt") + 1])
    capture = Capture()
    try:
        await parse_intent(rows[0]["input"], capture)
    except Captured:
        pass
    if "--prompt" in sys.argv:
        from app.agent_service.intent_service import china_today
        capture.system_prompt = prompt_path.read_text(encoding="utf-8").replace(
            "{today}", china_today().isoformat())
    if "--holdout" in sys.argv:
        rows = [row for row in rows if row["split"] == "holdout"]
    if "--mismatches-from" in sys.argv:
        source = Path(sys.argv[sys.argv.index("--mismatches-from") + 1])
        baseline = {item["id"]: item for item in
                    (json.loads(line) for line in source.read_text(encoding="utf-8").splitlines())}
        rows = [row for row in rows if baseline.get(row["id"], {}).get("status") == "semantic_mismatch"]
        print(f"selected {len(rows)} prior semantic mismatches", flush=True)
    cfg = LlmClient()
    if not cfg.is_configured():
        raise SystemExit("LLM_NOT_CONFIGURED")
    destination = Path(sys.argv[1])
    resume = "--resume" in sys.argv and destination.exists()
    recorded = [json.loads(line) for line in destination.read_text(encoding="utf-8").splitlines()] if resume else []
    done = {item["id"] for item in recorded if item.get("http_status") not in {402, 429}}
    rows = [row for row in rows if row["id"] not in done]
    large_batch = "--diverse" in sys.argv or "--fresh" in sys.argv
    semaphore = asyncio.Semaphore(6 if large_batch else 8)
    endpoint, options = cfg.structured_request(capture.schema if "--strict" in sys.argv else None)
    if "--strict" in sys.argv and "tools" not in options:
        raise SystemExit("Strict output is not configured for this endpoint")
    async with AsyncOpenAI(api_key=cfg.api_key, base_url=endpoint,
                           timeout=cfg.timeout, max_retries=0) as client:
        async def check(row):
            result = {k: row[k] for k in ("id", "input", "expected")}
            result.update({k: row[k] for k in ("groups", "split") if k in row})
            async with semaphore:
                try:
                    reply = await client.chat.completions.create(
                        model=cfg.model, temperature=0.2, **options,
                        messages=[{"role": "system", "content": capture.system_prompt},
                                  {"role": "user", "content": row["input"]}])
                except Exception as exc:
                    result.update(status="request_failed", error=type(exc).__name__,
                                  http_status=getattr(exc, "status_code", None))
                else:
                    try:
                        raw = cfg.response_content(reply, options)
                        result["raw"] = raw
                        data = json.loads(raw or "")
                        if not isinstance(data, dict) or not data:
                            raise ValueError("empty or not an object")
                        if "--strict" in sys.argv:
                            data = normalize_model_intent(data)
                        TravelIntent.model_validate(data)
                    except (ValueError, IndexError, AttributeError) as exc:
                        result.update(status="invalid_output", error=type(exc).__name__)
                    else:
                        if "return_location_name" in data:
                            data["destination_name"] = data["return_location_name"]
                        differences = {key: {"present": key in data, "actual": data.get(key)}
                                       for key, value in row["expected"].items()
                                       if data.get(key, False if key == "budget_provided" else None) != value}
                        result.update(status="semantic_mismatch" if differences else "passed",
                                      differences=differences)
                return result

        latest = {item["id"]: item for item in recorded}
        pause = 5
        with destination.open("a" if resume else "w", encoding="utf-8") as report:
            while rows:
                batch, rows = rows[:24], rows[24:]
                results = await asyncio.gather(*(check(row) for row in batch))
                limited = {item["id"] for item in results if item.get("http_status") == 429}
                for result in results:
                    latest[result["id"]] = result
                    report.write(json.dumps(result, ensure_ascii=False) + "\n")
                report.flush()
                if any(item.get("http_status") == 402 for item in results):
                    raise SystemExit("Provider returned HTTP 402; restore API availability and resume.")
                if limited and large_batch:
                    rows = [row for row in batch if row["id"] in limited] + rows
                    print(f"rate limit on {len(limited)}/{len(batch)}; pausing {pause}s", flush=True)
                    await asyncio.sleep(pause)
                    pause = min(pause * 2, 60)
                else:
                    pause = 5
                if len(rows) % 96 < 24:
                    print(f"remaining {len(rows)}", flush=True)
        counts = Counter(item["status"] for item in latest.values())
        print(dict(counts), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
