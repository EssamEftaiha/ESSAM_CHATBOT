# الخطوة 3 — الاتصال بخادم Ollama المحلي (نموذج >= 2B parameters) لتصنيف النية ضمن القواعد وصياغة الرد مع Fallback تلقائي
"""
الوحدة الثالثة: 03_ollama_connector.py
تتولى الاتصال بخادم Ollama المحلي عبر REST API باستخدام نموذج لغوي بحجم لا يقل عن
2B parameters (مثل qwen2.5:3b أو gemma2:2b) في مرحلتين منضبطتين:
  1) مطابقة النية الذكية (Intent Matching): تحديد أقرب قاعدة في rules.json أو إرجاع OUT_OF_SCOPE.
  2) الشرح التعليمي/المالي المقيد بالقواعد: صياغة شرح واضح مع الحفاظ على الحقائق وإرفاق إخلاء المسؤولية المالية.
مع ضمان التحول التلقائي للوضع الاحتياطي (Pure Rule-Based Fallback) إذا كان Ollama متوقفاً.
"""

import json
import os
import re
from typing import Any, Dict, List, Optional

import requests


# النماذج الموصى بها (>= 2B parameters)
RECOMMENDED_MODELS_2B_PLUS = (
    "qwen2.5:3b",
    "gemma2:2b",
    "llama3.2:3b",
    "phi3:mini",
    "qwen2.5:7b",
)


class OllamaConnector:
    """موصل Ollama المحلي مع ضبط صارم بالقواعد وآلية Fallback تلقائية."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout: Optional[int] = None,
    ) -> None:
        self.base_url = (base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")).rstrip("/")
        self.model = model or os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
        self.timeout = int(timeout or os.getenv("OLLAMA_TIMEOUT", "25"))

    def check_health(self) -> Dict[str, Any]:
        """التحقق من جاهزية خادم Ollama والنماذج المثبتة محلياً."""
        try:
            resp = requests.get(f"{self.base_url}/api/tags", timeout=2.5)
            resp.raise_for_status()
            payload = resp.json()
            models = [m.get("name", "") for m in payload.get("models", []) if m.get("name")]
            active_model = self._select_available_model(models)
            model_ready = active_model is not None
            return {
                "online": True,
                "configured_model": self.model,
                "active_model": active_model or self.model,
                "model_ready": model_ready,
                "available_models": models,
                "mode": "Ollama-Guided" if model_ready else "Rule-Based Fallback (Model Missing)",
            }
        except Exception as exc:
            return {
                "online": False,
                "configured_model": self.model,
                "active_model": None,
                "model_ready": False,
                "available_models": [],
                "mode": "Pure Rule-Based Fallback",
                "error": str(exc),
            }

    def _select_available_model(self, available_models: List[str]) -> Optional[str]:
        """اختيار النموذج المُعدّ أو أقرب نموذج متاح (>= 2B) إذا وُجد."""
        if not available_models:
            return None
        if self.model in available_models:
            return self.model
        # مطابقة بالبادئة مثل qwen2.5:3b-instruct أو gemma2:2b-instruct
        model_prefix = self.model.split(":")[0]
        for name in available_models:
            if name.startswith(model_prefix):
                return name
        for recommended in RECOMMENDED_MODELS_2B_PLUS:
            rec_prefix = recommended.split(":")[0]
            for name in available_models:
                if name == recommended or name.startswith(rec_prefix):
                    return name
        return available_models[0]

    def _chat_completion(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        model_name: Optional[str] = None,
    ) -> Optional[str]:
        """استدعاء نقطة النهاية /api/chat في Ollama وإرجاع النص أو None عند أي فشل."""
        target_model = model_name or self.model
        payload = {
            "model": target_model,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": 450,
            },
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            resp = requests.post(
                f"{self.base_url}/api/chat",
                json=payload,
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            content = data.get("message", {}).get("content", "").strip()
            return content or None
        except Exception:
            return None

    def classify_intent(
        self,
        user_text: str,
        rules: List[Dict[str, Any]],
        active_model: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        المرحلة (أ) — مطابقة النية الذكية عبر Ollama:
        تحديد المعرّف الدقيق لأقرب قاعدة في rules.json أو إرجاع OUT_OF_SCOPE.
        """
        valid_ids = {r["id"] for r in rules if "id" in r}
        rules_catalog = "\n".join(
            f"- {r['id']} | المجال: {r.get('domain')} | العنوان: {r.get('title')} | أمثلة كلمات: {', '.join(r.get('keywords', [])[:4])}"
            for r in rules
        )

        system_prompt = (
            "أنت مصنّف نيات صارم لنظام قواعد يعمل حصرياً في مجالي التعليم (education) والمالية (finance).\n"
            "مهمتك فقط اختيار معرف القاعدة (rule_id) الأقرب لرسالة المستخدم من القائمة التالية، "
            "أو إرجاع OUT_OF_SCOPE إذا كان السؤال خارج التعليم والمالية تماماً (مثل الطقس، الرياضة، الطبخ، البرمجة العامة، السياسة، إلخ).\n"
            "أجب بصيغة JSON فقط بهذا الشكل الدقيق دون أي نص إضافي:\n"
            '{"rule_id": "<VALID_RULE_ID_OR_OUT_OF_SCOPE>"}'
        )

        user_prompt = (
            f"قائمة القواعد المتاحة:\n{rules_catalog}\n\n"
            f"رسالة المستخدم: {user_text}"
        )

        raw_reply = self._chat_completion(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=0.0,
            model_name=active_model,
        )
        if not raw_reply:
            return {"status": "fallback", "rule_id": None}

        # محاولة استخراج JSON أو معرف القاعدة بدقة
        selected_id: Optional[str] = None
        json_match = re.search(r"\{.*?\}", raw_reply, flags=re.DOTALL)
        if json_match:
            try:
                parsed = json.loads(json_match.group(0))
                candidate = str(parsed.get("rule_id", "")).strip()
                if candidate in valid_ids or candidate == "OUT_OF_SCOPE":
                    selected_id = candidate
            except json.JSONDecodeError:
                selected_id = None

        if selected_id is None:
            if "OUT_OF_SCOPE" in raw_reply.upper():
                selected_id = "OUT_OF_SCOPE"
            else:
                for rid in valid_ids:
                    if rid in raw_reply:
                        selected_id = rid
                        break

        if selected_id is None:
            return {"status": "fallback", "rule_id": None}

        return {"status": "ok", "rule_id": selected_id}

    def formulate_response(
        self,
        user_text: str,
        rule_result: Dict[str, Any],
        rule_engine: Any,
        active_model: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        المرحلة (ب) — الشرح التعليمي/المالي المقيد بالقواعد:
        يصيغ Ollama الرد باللغة العربية بأسلوب واضح ومنظم اعتماداً على القاعدة فقط،
        مع الحفاظ الحرفي على أرقام حاسبة 50/30/20 وإرفاق إخلاء المسؤولية المالية تلقائياً.
        """
        domain = rule_result.get("domain", "general")
        domain_ar = "التعليم" if domain == "education" else "المالية"
        base_rule_text = rule_result.get("raw_rule_response", rule_result.get("response", ""))

        budget = rule_result.get("budget_breakdown")
        budget_instruction = ""
        if budget and budget.get("valid"):
            budget_instruction = (
                "\nتنبيه مهم: التزم بالأرقام المحسوبة التالية حرفياً دون تغيير أو إعادة حساب:\n"
                f"{budget['formatted_text']}\n"
                "أضف تحتها نصيحة مالية تعليمية موجزة في سطرين فقط."
            )

        system_prompt = (
            f"أنت مساعد عربي متخصص حصرياً في مجال {domain_ar} وتعمل وفق نظام قواعد صارم.\n"
            "قواعد الصياغة الإلزامية:\n"
            "1. التزم تماماً بموضوع القاعدة المرجعية ولا تخرج عن مجال التعليم أو المالية.\n"
            "2. اجعل الإجابة واضحة، منظمة بنقاط مختصرة، وباللغة العربية الفصحى السلسة.\n"
            "3. لا تقدم وعوداً استثمارية مضمونة أو نصائح مالية شخصية ملزمة.\n"
            "4. لا تذكر أي معلومات من خارج القاعدة إذا كانت تخالفها."
        )

        user_prompt = (
            f"سؤال المستخدم: {user_text}\n"
            f"عنوان القاعدة المعتمدة: {rule_result.get('title', '')}\n"
            f"نص القاعدة المرجعي:\n{base_rule_text}\n"
            f"{budget_instruction}\n\n"
            "قدّم الإجابة النهائية للمستخدم مباشرة:"
        )

        generated = self._chat_completion(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=0.3,
            model_name=active_model,
        )

        if not generated:
            return {
                "success": False,
                "response": rule_result["response"],
                "disclaimer_applied": rule_result.get("disclaimer_applied", False),
            }

        final_text, disclaimer_applied = rule_engine.attach_disclaimer_if_needed(generated, domain)
        return {
            "success": True,
            "response": final_text,
            "disclaimer_applied": disclaimer_applied,
        }

    def process_message(self, user_text: str, rule_engine: Any) -> Dict[str, Any]:
        """
        نقطة التنسيق الرئيسية بين محرك القواعد وOllama:
        1. يفحص محرك القواعد النص أولاً (المتحكم الأساسي).
        2. إذا تطابقت قاعدة حرفياً/شرطياً:
           - إن كانت تسمح بالصياغة عبر Ollama وكان الخادم متاحاً -> يصوغها Ollama (Ollama-Guided).
           - إن لم تسمح (مثل الترحيب) -> ترجع كـ Rule-Based مباشرة.
           - إن كان Ollama متوقفاً -> ترجع كـ Rule-Based (Fallback).
        3. إذا لم تتطابق قاعدة حرفياً:
           - يستعين بـ Ollama لتصنيف النية (Stage 1) إلى قاعدة صالحة أو OUT_OF_SCOPE.
           - إذا كان Ollama متوقفاً -> يعمل الوضع الاحتياطي (Pure Rule-Based Fallback).
        """
        direct = rule_engine.match_rule(user_text, relaxed=False)
        health = self.check_health()
        ollama_available = health["online"] and health["model_ready"]
        active_model = health.get("active_model")

        # الحالة 1: تطابق مباشر من محرك القواعد
        if direct.get("matched"):
            # عند تنفيذ حاسبة 50/30/20 برقم صريح، نُرجع النتيجة الحتمية فوراً كمصدر Rule-Based
            is_direct_budget_calc = bool(direct.get("budget_breakdown"))
            if direct.get("allow_ollama_elaboration") and not is_direct_budget_calc and ollama_available:
                formulated = self.formulate_response(
                    user_text=user_text,
                    rule_result=direct,
                    rule_engine=rule_engine,
                    active_model=active_model,
                )
                if formulated["success"]:
                    return {
                        "reply": formulated["response"],
                        "source": "Ollama-Guided",
                        "domain": direct["domain"],
                        "rule_id": direct["rule_id"],
                        "rule_title": direct["title"],
                        "disclaimer_applied": formulated["disclaimer_applied"],
                        "budget_breakdown": direct.get("budget_breakdown"),
                        "ollama_online": True,
                        "model_used": active_model,
                    }

            source_label = "Rule-Based"
            if direct.get("allow_ollama_elaboration") and not is_direct_budget_calc and not ollama_available:
                source_label = "Rule-Based (Fallback)"

            return {
                "reply": direct["response"],
                "source": source_label,
                "domain": direct["domain"],
                "rule_id": direct["rule_id"],
                "rule_title": direct["title"],
                "disclaimer_applied": direct.get("disclaimer_applied", False),
                "budget_breakdown": direct.get("budget_breakdown"),
                "ollama_online": ollama_available,
                "model_used": None,
            }

        # الحالة 2: صياغة غير حرفية — نستخدم Ollama المرحلة (أ) لتصنيف النية ضمن القواعد
        if ollama_available:
            intent = self.classify_intent(user_text, rule_engine.rules, active_model=active_model)
            if intent["status"] == "ok":
                rule_id = intent["rule_id"]
                if rule_id == "OUT_OF_SCOPE":
                    return {
                        "reply": rule_engine.out_of_scope_response,
                        "source": "Ollama-Guided",
                        "domain": "out_of_scope",
                        "rule_id": "OUT_OF_SCOPE",
                        "rule_title": "خارج النطاق المسموح",
                        "disclaimer_applied": False,
                        "budget_breakdown": None,
                        "ollama_online": True,
                        "model_used": active_model,
                    }

                matched_rule = rule_engine.get_rule_by_id(rule_id)
                if matched_rule is not None:
                    executed = rule_engine.execute_rule(
                        matched_rule,
                        raw_text=user_text,
                        match_type="ollama_intent_match",
                        confidence=0.85,
                    )
                    if executed.get("allow_ollama_elaboration"):
                        formulated = self.formulate_response(
                            user_text=user_text,
                            rule_result=executed,
                            rule_engine=rule_engine,
                            active_model=active_model,
                        )
                        if formulated["success"]:
                            return {
                                "reply": formulated["response"],
                                "source": "Ollama-Guided",
                                "domain": executed["domain"],
                                "rule_id": executed["rule_id"],
                                "rule_title": executed["title"],
                                "disclaimer_applied": formulated["disclaimer_applied"],
                                "budget_breakdown": executed.get("budget_breakdown"),
                                "ollama_online": True,
                                "model_used": active_model,
                            }

                    return {
                        "reply": executed["response"],
                        "source": "Ollama-Guided",
                        "domain": executed["domain"],
                        "rule_id": executed["rule_id"],
                        "rule_title": executed["title"],
                        "disclaimer_applied": executed.get("disclaimer_applied", False),
                        "budget_breakdown": executed.get("budget_breakdown"),
                        "ollama_online": True,
                        "model_used": active_model,
                    }

        # الحالة 3: الوضع الاحتياطي (Pure Rule-Based Fallback) عند توقف Ollama أو تعذر التصنيف
        relaxed = rule_engine.match_rule(user_text, relaxed=True)
        if relaxed.get("matched"):
            return {
                "reply": relaxed["response"],
                "source": "Rule-Based (Fallback)",
                "domain": relaxed["domain"],
                "rule_id": relaxed["rule_id"],
                "rule_title": relaxed["title"],
                "disclaimer_applied": relaxed.get("disclaimer_applied", False),
                "budget_breakdown": relaxed.get("budget_breakdown"),
                "ollama_online": ollama_available,
                "model_used": None,
            }

        return {
            "reply": rule_engine.get_fallback_help_message(),
            "source": "Rule-Based (Fallback)",
            "domain": "general",
            "rule_id": "fallback_help",
            "rule_title": "الوضع الاحتياطي للقواعد",
            "disclaimer_applied": False,
            "budget_breakdown": None,
            "ollama_online": ollama_available,
            "model_used": None,
        }
