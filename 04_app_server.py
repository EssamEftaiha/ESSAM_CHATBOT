# الخطوة 4 — خادم FastAPI الذي يربط محرك القواعد وOllama بواجهة الويب ويوفر API لتعديل rules.json
"""
الوحدة الرابعة: 04_app_server.py
خادم الويب المبني باستخدام FastAPI:
- يربط 02_rule_engine.py و 03_ollama_connector.py مع واجهة المستخدم العربية (static/index.html).
- يوفر نقاط نهاية للمحادثة (/api/chat)، وحاسبة الميزانية (/api/budget)، وفحص الحالة (/api/health).
- يوفر API آمن لقراءة وتعديل وحفظ ملف القواعد (/api/rules) مع إعادة تحميل فورية.
"""

import importlib.util
import json
from pathlib import Path
from typing import Any, Dict

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field


BASE_DIR = Path(__file__).resolve().parent
RULES_FILE = BASE_DIR / "rules.json"
STATIC_DIR = BASE_DIR / "static"


def _load_module(alias: str, filename: str):
    """تحميل الوحدات المرقمة (02 و 03) ديناميكياً لبدء أسمائها بأرقام."""
    module_path = BASE_DIR / filename
    spec = importlib.util.spec_from_file_location(alias, module_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"تعذر تحميل الوحدة: {module_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_rule_engine_mod = _load_module("rule_engine_mod", "02_rule_engine.py")
_ollama_mod = _load_module("ollama_connector_mod", "03_ollama_connector.py")

RuleEngine = _rule_engine_mod.RuleEngine
OllamaConnector = _ollama_mod.OllamaConnector

# تهيئة محرك القواعد وموصل Ollama
rule_engine = RuleEngine(rules_path=RULES_FILE)
ollama_connector = OllamaConnector()

app = FastAPI(
    title="شات بوت التعليم والمالية (Rule-Guided + Ollama)",
    description="نظام محادثة عربي RTL يعتمد على القواعد الصريحة مدعوماً بنموذج Ollama محلي (>= 2B).",
    version="1.0.0",
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# -------------------- نماذج التحقق من البيانات (Pydantic Schemas) --------------------

class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000, description="رسالة المستخدم باللغة العربية")


class BudgetRequest(BaseModel):
    income: float = Field(..., gt=0, description="الدخل الشهري لحساب قاعدة 50/30/20")


class RulesUpdateRequest(BaseModel):
    rules_data: Dict[str, Any] = Field(..., description="محتوى ملف rules.json الكامل")


# -------------------- نقاط نهاية واجهة الويب والـ API --------------------

@app.get("/", include_in_schema=False)
def serve_frontend():
    """تقديم صفحة الويب العربية الرئيسية (RTL)."""
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="ملف الواجهة static/index.html غير موجود.")
    return FileResponse(index_path)


@app.get("/api/health")
def health_check() -> Dict[str, Any]:
    """فحص حالة الخادم وعدد القواعد وحالة اتصال Ollama المحلي."""
    ollama_status = ollama_connector.check_health()
    return {
        "status": "ok",
        "rules_count": len(rule_engine.rules),
        "supported_domains": rule_engine.data.get("metadata", {}).get("supported_domains", ["education", "finance"]),
        "ollama": ollama_status,
    }


@app.post("/api/chat")
def chat_endpoint(payload: ChatRequest) -> Dict[str, Any]:
    """معالجة رسالة المستخدم عبر محرك القواعد أولاً ثم Ollama عند الحاجة مع Fallback تلقائي."""
    text = payload.message.strip()
    if not text:
        raise HTTPException(status_code=400, detail="الرسالة لا يمكن أن تكون فارغة.")
    return ollama_connector.process_message(text, rule_engine)


@app.post("/api/budget")
def budget_endpoint(payload: BudgetRequest) -> Dict[str, Any]:
    """نقطة نهاية مباشرة لحاسبة الميزانية 50/30/20 (Rule-Based)."""
    budget = rule_engine.calculate_budget_50_30_20(payload.income)
    if not budget.get("valid"):
        raise HTTPException(status_code=400, detail=budget.get("error", "قيمة الدخل غير صالحة."))

    final_reply, disclaimer_applied = rule_engine.attach_disclaimer_if_needed(
        budget["formatted_text"], "finance"
    )
    return {
        "reply": final_reply,
        "source": "Rule-Based",
        "domain": "finance",
        "rule_id": "fin_budget_50_30_20",
        "rule_title": "حاسبة الميزانية بقاعدة 50/30/20",
        "disclaimer_applied": disclaimer_applied,
        "budget_breakdown": budget,
    }


@app.get("/api/rules")
def get_rules() -> Dict[str, Any]:
    """إرجاع محتوى ملف rules.json الحالي لعرضه أو تحريره في الواجهة."""
    try:
        with RULES_FILE.open("r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"تعذر قراءة rules.json: {exc}")


@app.put("/api/rules")
def update_rules(payload: RulesUpdateRequest) -> Dict[str, Any]:
    """التحقق من صحة قواعد JSON وحفظها في rules.json ثم إعادة تحميل المحرك فوراً."""
    data = payload.rules_data
    if not isinstance(data.get("rules"), list) or len(data["rules"]) == 0:
        raise HTTPException(status_code=400, detail="يجب أن يحتوي JSON على مصفوفة 'rules' غير فارغة.")

    if not data.get("financial_disclaimer"):
        raise HTTPException(status_code=400, detail="يجب وجود الحقل 'financial_disclaimer' لضمان إخلاء المسؤولية المالية.")

    allowed_domains = {"education", "finance", "general"}
    seen_ids = set()
    for idx, rule in enumerate(data["rules"]):
        if not isinstance(rule, dict):
            raise HTTPException(status_code=400, detail=f"القاعدة رقم {idx + 1} يجب أن تكون كائن JSON.")
        rid = str(rule.get("id", "")).strip()
        domain = str(rule.get("domain", "")).strip()
        if not rid or rid in seen_ids:
            raise HTTPException(status_code=400, detail=f"معرّف القاعدة 'id' مفقود أو مكرر عند العنصر {idx + 1}.")
        if domain not in allowed_domains:
            raise HTTPException(
                status_code=400,
                detail=f"المجال '{domain}' غير مدعوم في القاعدة '{rid}'. المسموح: education, finance, general.",
            )
        if not str(rule.get("response", "")).strip():
            raise HTTPException(status_code=400, detail=f"نص الرد 'response' مطلوب في القاعدة '{rid}'.")
        seen_ids.add(rid)

    try:
        with RULES_FILE.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        rule_engine.reload()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"فشل حفظ rules.json: {exc}")

    return {
        "status": "updated",
        "rules_count": len(rule_engine.rules),
        "message": "تم حفظ القواعد وإعادة تحميل محرك القواعد بنجاح.",
    }


@app.post("/api/rules/reload")
def reload_rules() -> Dict[str, Any]:
    """إعادة تحميل ملف rules.json من القرص دون إعادة تشغيل الخادم."""
    rule_engine.reload()
    return {"status": "reloaded", "rules_count": len(rule_engine.rules)}


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
