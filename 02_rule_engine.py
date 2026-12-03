# الخطوة 2 — محرك القواعد الأساسي وحاسبة الميزانية 50/30/20 والتحقق من الشروط
"""
الوحدة الثانية: 02_rule_engine.py
تُمثل المتحكم الأساسي في الشات بوت (Rule-Based Controller):
- تحميل قاعدة بيانات القواعد من ملف rules.json.
- مطابقة مدخلات المستخدم المطبّعة مع الكلمات المفتاحية والأنماط.
- تنفيذ حاسبة الميزانية 50/30/20 والتحقق من الشروط الرقمية.
- إرفاق تنبيه إخلاء المسؤولية المالية تلقائياً لأي رد ضمن مجال المالية.
"""

import importlib.util
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional


def _load_normalizer():
    """تحميل وحدة 01_text_normalizer.py ديناميكياً لبدء اسم الملف برقم."""
    module_path = Path(__file__).resolve().parent / "01_text_normalizer.py"
    spec = importlib.util.spec_from_file_location("text_normalizer", module_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"تعذر تحميل وحدة تطبيع النصوص من: {module_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_normalizer = _load_normalizer()
normalize_arabic = _normalizer.normalize_arabic
tokenize_arabic = _normalizer.tokenize_arabic
extract_numbers = _normalizer.extract_numbers


class RuleEngine:
    """محرك القواعد المسؤول عن المطابقة، الحاسبة المالية، والتحقق من الشروط."""

    # الحد الأدنى للثقة لقبول المطابقة الحرفية المباشرة دون الحاجة لتدخل Ollama في تصنيف النية
    DIRECT_MATCH_THRESHOLD = 2.0

    def __init__(self, rules_path: Optional[Path] = None) -> None:
        self.rules_path = rules_path or (Path(__file__).resolve().parent / "rules.json")
        self.data: Dict[str, Any] = {}
        self.rules: List[Dict[str, Any]] = []
        self.reload()

    def reload(self) -> None:
        """إعادة قراءة ملف rules.json وتحديث القواعد في الذاكرة."""
        with self.rules_path.open("r", encoding="utf-8") as f:
            self.data = json.load(f)
        self.rules = self.data.get("rules", [])

    @property
    def financial_disclaimer(self) -> str:
        return self.data.get(
            "financial_disclaimer",
            "⚠️ تنبيه إخلاء مسؤولية مالية: هذه المعلومات للتثقيف المالي فقط وليست استشارة مالية مخصصة.",
        )

    @property
    def out_of_scope_response(self) -> str:
        return self.data.get(
            "out_of_scope_response",
            "عذراً، أنا مساعد متخصص في التعليم والمالية فقط.",
        )

    @property
    def default_currency(self) -> str:
        return self.data.get("metadata", {}).get("default_currency", "ريال")

    def get_rule_by_id(self, rule_id: str) -> Optional[Dict[str, Any]]:
        """البحث عن قاعدة محددة عبر معرفها الفريد."""
        for rule in self.rules:
            if rule.get("id") == rule_id:
                return rule
        return None

    def calculate_budget_50_30_20(self, income: float) -> Dict[str, Any]:
        """
        حاسبة الميزانية وفق قاعدة 50/30/20 مع التحقق من حدود الدخل المسموحة في rules.json.
        """
        cfg = self.data.get("budget_50_30_20", {})
        needs_ratio = float(cfg.get("needs_ratio", 0.50))
        wants_ratio = float(cfg.get("wants_ratio", 0.30))
        savings_ratio = float(cfg.get("savings_ratio", 0.20))
        min_income = float(cfg.get("min_income", 100))
        max_income = float(cfg.get("max_income", 100000000))

        if income < min_income or income > max_income:
            return {
                "valid": False,
                "error": (
                    f"يرجى إدخال دخل شهري منطقي بين {min_income:,.0f} و {max_income:,.0f} "
                    f"{self.default_currency} لحساب الميزانية بدقة."
                ),
            }

        needs = round(income * needs_ratio, 2)
        wants = round(income * wants_ratio, 2)
        savings = round(income * savings_ratio, 2)
        currency = self.default_currency

        formatted_text = (
            f"📊 تقسيم الميزانية الشهرية لدخل قدره {income:,.2f} {currency} وفق قاعدة 50/30/20:\n"
            f"• 50% الاحتياجات الأساسية (السكن، الغذاء، الفواتير): {needs:,.2f} {currency}\n"
            f"• 30% الرغبات والكماليات (الترفيه، المطاعم، التسوق): {wants:,.2f} {currency}\n"
            f"• 20% الادخار وبناء صندوق الطوارئ وسداد الديون: {savings:,.2f} {currency}"
        )

        return {
            "valid": True,
            "income": income,
            "currency": currency,
            "needs": needs,
            "wants": wants,
            "savings": savings,
            "formatted_text": formatted_text,
        }

    def check_rule_conditions(self, rule: Dict[str, Any], raw_text: str) -> Dict[str, Any]:
        """
        التحقق من الشروط الإضافية المرتبطة بالقاعدة (مثل وجود مبلغ مالي لحاسبة 50/30/20).
        """
        condition = rule.get("condition") or {}
        if condition.get("requires_amount"):
            numbers = extract_numbers(raw_text)
            if numbers:
                # استخدام أكبر رقم مستخرج بافتراض أنه يمثل الراتب/الدخل الشهري
                income = max(numbers)
                budget = self.calculate_budget_50_30_20(income)
                return {
                    "condition_met": True,
                    "has_amount": True,
                    "budget": budget,
                }
            return {
                "condition_met": False,
                "has_amount": False,
                "budget": None,
            }

        return {"condition_met": True, "has_amount": False, "budget": None}

    def _score_rule(self, rule: Dict[str, Any], normalized_text: str, user_tokens: set) -> float:
        """حساب درجة تطابق النص المطبّع مع كلمات القاعدة المفتاحية وأنماطها."""
        score = 0.0

        # 1. مطابقة الكلمات المفتاحية (عبارات متعددة الكلمات تعطي وزنًا أعلى)
        for kw in rule.get("keywords", []):
            norm_kw = normalize_arabic(kw)
            if not norm_kw:
                continue
            if norm_kw in normalized_text:
                word_count = len(norm_kw.split())
                score += 2.0 + (word_count - 1) * 1.5
            else:
                kw_tokens = set(norm_kw.split())
                overlap = kw_tokens.intersection(user_tokens)
                if kw_tokens and len(overlap) == len(kw_tokens):
                    score += 1.8
                elif len(kw_tokens) > 1 and overlap:
                    score += 0.6 * len(overlap)

        # 2. مطابقة التعبيرات النمطية (Patterns)
        for pattern in rule.get("patterns", []):
            try:
                norm_pattern = normalize_arabic(pattern)
                if re.search(pattern, normalized_text) or (
                    norm_pattern and re.search(norm_pattern, normalized_text)
                ):
                    score += 3.0
            except re.error:
                continue

        return score

    def attach_disclaimer_if_needed(self, text: str, domain: str) -> tuple[str, bool]:
        """إرفاق إخلاء المسؤولية المالية تلقائياً إذا كان المجال مالياً ولم يُرفق مسبقاً."""
        if domain != "finance":
            return text, False
        disclaimer = self.financial_disclaimer
        if disclaimer in text:
            return text, True
        return f"{text.rstrip()}\n\n{disclaimer}", True

    def execute_rule(
        self,
        rule: Dict[str, Any],
        raw_text: str,
        match_type: str = "direct_rule",
        confidence: float = 1.0,
    ) -> Dict[str, Any]:
        """
        تنفيذ قاعدة محددة: التحقق من شروطها، حساب الميزانية إن وجدت،
        وإرفاق إخلاء المسؤولية المالية تلقائياً.
        """
        domain = rule.get("domain", "general")
        cond_result = self.check_rule_conditions(rule, raw_text)

        response_text = rule.get("response", "")
        budget_breakdown = None
        allow_elaboration = bool(rule.get("allow_ollama_elaboration", False))

        if rule.get("id") == "fin_budget_50_30_20" and cond_result.get("has_amount"):
            budget = cond_result["budget"]
            if budget and budget.get("valid"):
                response_text = budget["formatted_text"]
                budget_breakdown = budget
            elif budget and not budget.get("valid"):
                response_text = budget["error"]
                # لا حاجة لإعادة صياغة رسالة الخطأ الرقمي عبر Ollama
                allow_elaboration = False

        final_response, disclaimer_applied = self.attach_disclaimer_if_needed(response_text, domain)

        return {
            "matched": True,
            "rule_id": rule.get("id"),
            "domain": domain,
            "title": rule.get("title", ""),
            "response": final_response,
            "raw_rule_response": response_text,
            "allow_ollama_elaboration": allow_elaboration,
            "disclaimer_applied": disclaimer_applied,
            "budget_breakdown": budget_breakdown,
            "confidence": round(confidence, 2),
            "match_type": match_type,
        }

    def match_rule(self, user_text: str, relaxed: bool = False) -> Dict[str, Any]:
        """
        البحث عن أفضل قاعدة تطابق مدخل المستخدم.
        - إذا تجاوزت الدرجة DIRECT_MATCH_THRESHOLD تُرجع مباشرة.
        - إذا كان relaxed=True (يُستخدم في الوضع الاحتياطي عند توقف Ollama)،
          يقبل درجات تطابق جزئية لتقليل فقدان الاستفسارات القريبة.
        """
        normalized_text = normalize_arabic(user_text)
        if not normalized_text:
            return {
                "matched": False,
                "rule_id": None,
                "domain": "general",
                "response": "يرجى كتابة سؤالك أو المبلغ المالي المطلوب حسابه.",
            }

        user_tokens = set(tokenize_arabic(user_text))

        # حالة خاصة ذكية: إذا كتب المستخدم "50/30/20" أو رقماً مع كلمة راتب/دخل/ميزانية
        best_rule: Optional[Dict[str, Any]] = None
        best_score = 0.0

        for rule in self.rules:
            score = self._score_rule(rule, normalized_text, user_tokens)
            if score > best_score:
                best_score = score
                best_rule = rule

        threshold = 1.2 if relaxed else self.DIRECT_MATCH_THRESHOLD
        if best_rule is not None and best_score >= threshold:
            return self.execute_rule(
                best_rule,
                raw_text=user_text,
                match_type="direct_rule" if not relaxed else "relaxed_rule_fallback",
                confidence=min(1.0, best_score / 5.0),
            )

        return {
            "matched": False,
            "rule_id": None,
            "domain": "unknown",
            "best_candidate_score": round(best_score, 2),
            "response": "",
        }

    def get_fallback_help_message(self) -> str:
        """رسالة احتياطية واضحة عند تعذر المطابقة المباشرة وتوقف خادم Ollama."""
        edu_titles = [r["title"] for r in self.rules if r.get("domain") == "education"]
        fin_titles = [r["title"] for r in self.rules if r.get("domain") == "finance"]
        return (
            "لم أجد تطابقاً حرفياً مباشراً في القواعد (وخادم Ollama غير متصل حالياً للوضع الذكي).\n"
            "يمكنني مساعدتك فوراً في المواضيع التالية:\n"
            f"📚 التعليم: {'، '.join(edu_titles)}\n"
            f"💰 المالية: {'، '.join(fin_titles)}\n"
            "💡 مثال سريع: اكتب «احسب ميزانية راتب 9000» أو «تقنية بومودورو»."
        )
