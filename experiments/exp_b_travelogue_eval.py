"""成员 B 个人报告专属实验：小红书武汉游记地点抽取 Precision / Recall / F1 评测模板."""

import sys
from pathlib import Path
from typing import List, Set

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.agent_service.travelogue_extractor import extract_alias_candidates_fallback  # noqa: E402


def calc_prf(predicted: Set[str], gold: Set[str]) -> dict:
    tp = len(predicted & gold)
    precision = tp / len(predicted) if predicted else 0.0
    recall = tp / len(gold) if gold else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return {"precision": round(precision, 3), "recall": round(recall, 3), "f1": round(f1, 3)}


if __name__ == "__main__":
    sample_notes: List[dict] = [
        {
            "text": "周末两天武汉特种兵！早起去粮道街吃赵师傅，上午爬黄鹤楼，下午冲省博，晚上逛江汉路和汉口江滩。",
            "gold": {"天天红油赵师傅热干面（粮道街店）", "黄鹤楼公园", "湖北省博物馆", "江汉路步行街", "汉口江滩公园"},
        },
        {
            "text": "春季必逛武大樱花和东湖磨山樱花园，顺便打卡黎黄陂路和古德寺拍照！",
            "gold": {"武汉大学（樱花大道）", "东湖磨山樱花园", "黎黄陂路历史风貌街", "古德寺"},
        },
    ]
    for idx, item in enumerate(sample_notes, start=1):
        preds = set(extract_alias_candidates_fallback(item["text"]))
        print(f"样本 {idx}: 预测={len(preds)} 个, 指标={calc_prf(preds, item['gold'])}")
