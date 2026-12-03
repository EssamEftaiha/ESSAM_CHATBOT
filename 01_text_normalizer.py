# الخطوة 1 — تطبيع النصوص العربية (إزالة التشكيل، توحيد الألف والياء والتاء المربوطة، وتحويل الأرقام العربية)
"""
الوحدة الأولى: 01_text_normalizer.py
تقوم بتنظيف وتوحيد النصوص العربية المدخلة من المستخدم ومن قاعدة القواعد
لضمان دقة مطابقة الكلمات المفتاحية والأنماط بغض النظر عن التشكيل أو اختلاف رسم الحروف.
"""

import re
from typing import List

# خريطة تحويل الأرقام العربية والهندية والفارسية إلى أرقام إنجليزية قياسية
_DIGIT_TRANSLATION_TABLE = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹",
    "01234567890123456789",
)

# تعبير نمطي لإزالة التشكيل العربي (الفتحة، الضمة، الكسرة، التنوين، الشدة، السكون، الألف الخنجرية) والتطويل
_DIACRITICS_AND_TATWEEL_RE = re.compile(r"[\u064B-\u065F\u0670\u0640]")

# تعبير نمطي لإزالة علامات الترقيم مع الإبقاء على الحروف العربية والإنجليزية والأرقام والشرطة المائلة (لـ 50/30/20) والنقطة العشرية
_PUNCTUATION_RE = re.compile(r"[^\w\s/\.]", flags=re.UNICODE)

# تعبير نمطي لاكتشاف صيغة النسبة 50/30/20 حتى لا يتم التقاط أرقامها كمبالغ مالية
_BUDGET_RATIO_RE = re.compile(r"\b50\s*/\s*30\s*/\s*20\b")


def normalize_digits(text: str) -> str:
    """تحويل الأرقام العربية/الهندية (٠-٩) إلى أرقام لاتينية (0-9)."""
    if not text:
        return ""
    return text.translate(_DIGIT_TRANSLATION_TABLE)


def remove_diacritics(text: str) -> str:
    """إزالة التشكيل وحرف التطويل (ـ) من النص العربي."""
    if not text:
        return ""
    return _DIACRITICS_AND_TATWEEL_RE.sub("", text)


def normalize_arabic(text: str) -> str:
    """
    تطبيع النص العربي بالكامل وفق الخطوات التالية:
    1. تحويل الأرقام العربية إلى قياسية وتوحيد حالة الأحرف الإنجليزية.
    2. إزالة التشكيل والتطويل.
    3. توحيد أشكال الألف (أ، إ، آ، ٱ -> ا).
    4. توحيد الياء والألف المقصورة (ى -> ي) والهمزة على ياء (ئ -> ي).
    5. توحيد التاء المربوطة والهاء (ة -> ه).
    6. تنظيف علامات الترقيم والمسافات الزائدة.
    """
    if not text:
        return ""

    cleaned = normalize_digits(text).strip().lower()
    cleaned = remove_diacritics(cleaned)

    # توحيد الحروف العربية المتشابهة رسمياً
    replacements = {
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ٱ": "ا",
        "ى": "ي",
        "ئ": "ي",
        "ؤ": "و",
        "ة": "ه",
    }
    for src, target in replacements.items():
        cleaned = cleaned.replace(src, target)

    # إزالة علامات الترقيم غير الدلالية وتوحيد المسافات
    cleaned = _PUNCTUATION_RE.sub(" ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def tokenize_arabic(text: str) -> List[str]:
    """تقسيم النص المطبّع إلى قائمة كلمات مستقلة."""
    normalized = normalize_arabic(text)
    if not normalized:
        return []
    return normalized.split()


def extract_numbers(text: str) -> List[float]:
    """
    استخراج الأرقام المالية من النص بعد:
    - تحويل الأرقام العربية (مثل ٥٠٠٠ -> 5000).
    - استبعاد أرقام قاعدة 50/30/20 حتى لا تُحسب كراتب.
    - إزالة فواصل الآلاف (مثل 10,000 -> 10000).
    """
    if not text:
        return []

    converted = normalize_digits(text)
    # تجاهل النسبة المذكورة صراحة 50/30/20 قبل البحث عن مبلغ الدخل
    without_ratio = _BUDGET_RATIO_RE.sub(" ", converted)
    # إزالة فواصل الآلاف بين الأرقام
    without_commas = re.sub(r"(?<=\d),(?=\d)", "", without_ratio)

    matches = re.findall(r"\b\d+(?:\.\d+)?\b", without_commas)
    numbers: List[float] = []
    for item in matches:
        try:
            numbers.append(float(item))
        except ValueError:
            continue
    return numbers
