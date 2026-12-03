<!-- الخطوة 0 — الدليل الشامل للمشروع ومعماريته وطريقة التشغيل والرفع على GitHub -->

# 🤖 مساعد التعليم والمالية الذكي (Rule-Guided Arabic Chatbot + Ollama)

شات بوت عربي متكامل بواجهة **RTL** مخصص حصرياً لمجالي **التعليم (Education)** و**المالية (Finance)**، يعتمد على **نظام القواعد الصريحة (`rules.json`)** كمتحكم أساسي بالنظام، مدعوماً بنموذج لغوي محلي عبر **Ollama** بحجم لا يقل عن **2B parameters** (مثل `qwen2.5:3b` أو `gemma2:2b`)، مع **وضع احتياطي تلقائي (Pure Rule-Based Fallback)** يضمن استمرار العمل دون أي تعطل إذا كان خادم Ollama متوقفاً.

---

## 🏗️ معمارية النظام (Rule-Guided Architecture)

```mermaid
flowchart TD
    U["رسالة المستخدم (عربي RTL)"] --> N["01_text_normalizer.py<br/>تطبيع النص والأرقام العربية"]
    N --> R["02_rule_engine.py<br/>محرك القواعد + حاسبة 50/30/20"]
    R -->|"تطابق مباشر / حاسبة رقمية"| D{"هل يسمح بالشرح<br/>و Ollama متصل؟"}
    D -->|"لا (أو حاسبة 50/30/20)"| OUT1["رد Rule-Based مباشر<br/>+ إخلاء مسؤولية مالية تلقائي"]
    D -->|"نعم و Ollama متصل"| O2["03_ollama_connector.py (المرحلة ب)<br/>شرح مقيد بالقواعد"]
    O2 --> OUT2["رد Ollama-Guided<br/>+ إخلاء مسؤولية مالية تلقائي"]

    R -->|"صياغة غير حرفية"| O1{"هل Ollama متصل؟"}
    O1 -->|"نعم: المرحلة (أ) Intent Matching"| C{"تصنيف النية"}
    C -->|"rule_id صالح"| R2["تنفيذ القاعدة + صياغة Ollama"]
    C -->|"OUT_OF_SCOPE"| OUT3["رفض مهذب خارج التعليم والمالية"]
    O1 -->|"لا (توقف Ollama)"| FB["الوضع الاحتياطي التلقائي<br/>Pure Rule-Based Fallback"]
```

### دور القواعد ودور Ollama:
1. **المتحكم الأساسي (Primary Controller):** ملف `rules.json` وحاسبة الميزانية **50/30/20** في `02_rule_engine.py` هما المرجع الحاسم للنظام.
2. **دور Ollama (نموذج `>= 2B parameters`) في مرحلتين منضبطتين:**
   - **أ) مطابقة النية الذكية (Intent Matching):** عند كتابة جملة بصياغة حرة غير حرفية، يختار Ollama أقرب `rule_id` من `rules.json` أو يُرجع `OUT_OF_SCOPE` إذا كان السؤال خارج التعليم والمالية.
   - **ب) الشرح التعليمي/المالي المقيد بالقواعد:** يصيغ Ollama الرد بوضوح وبأسلوب منظم ضمن مجال القاعدة فقط، مع إرفاق تنبيه **إخلاء المسؤولية المالية** برمجياً وتلقائياً لأي رد مالي.
3. **الوضع الاحتياطي التلقائي (Pure Rule-Based Fallback):** في حال توقف Ollama أو عدم وجود النموذج، يعمل الشات بوت بالوضع الاحتياطي فوراً دون أي خطأ.

---

## 📁 هيكلية الملفات المرقمة

| الملف / المجلد | الخطوة | الوصف |
|---|---|---|
| `README.md` | التوثيق | دليل المشروع الشامل، المعمارية، خطوات التشغيل والرفع على GitHub. |
| `requirements.txt` | التبعيات | المكتبات المطلوبة (`fastapi`, `uvicorn`, `requests`, `pydantic`). |
| `rules.json` | قاعدة البيانات | قواعد التعليم والمالية، إعدادات حاسبة 50/30/20، ونص إخلاء المسؤولية المالية. |
| `01_text_normalizer.py` | الخطوة 1 | تطبيع النصوص العربية (إزالة التشكيل والتطويل، توحيد `أ إ آ -> ا` و `ى -> ي` و `ة -> ه` وتحويل الأرقام العربية). |
| `02_rule_engine.py` | الخطوة 2 | محرك القواعد الأساسي، حاسبة الميزانية 50/30/20، التحقق من الشروط، وإرفاق إخلاء المسؤولية المالية. |
| `03_ollama_connector.py` | الخطوة 3 | موصل Ollama المحلي (`>= 2B`) لمرحلتي تصنيف النية والشرح المقيد بالقواعد مع Fallback تلقائي. |
| `04_app_server.py` | الخطوة 4 | خادم FastAPI يربط المحرك وOllama بالواجهة ويوفر نقاط `/api/chat` و `/api/budget` و `/api/rules` لتعديل القواعد مباشرة. |
| `static/index.html` | الخطوة 5 | واجهة ويب عربية احترافية (RTL) تعرض المحادثة، مصدر كل رد (`Rule-Based` / `Ollama-Guided` / `Fallback`)، ردود سريعة، ومحرر JSON مباشر. |
| `.gitignore` | Git | تجاهل `venv` و `__pycache__` والملفات المؤقتة. |

---

## ⚙️ متطلبات التشغيل وتثبيت نموذج Ollama (`>= 2B`)

### 1. تثبيت Ollama وتحميل نموذج بحجم `>= 2B parameters`
قم بتحميل Ollama من الموقع الرسمي [ollama.com](https://ollama.com)، ثم نفّذ أحد الأوامر التالية في الطرفية (Terminal / PowerShell):

```bash
# الخيار الموصى به (نموذج Qwen 2.5 بحجم 3B - ممتاز للغة العربية)
ollama pull qwen2.5:3b

# أو خيار بديل (نموذج Gemma 2 بحجم 2B)
ollama pull gemma2:2b
```

تأكد أن خادم Ollama يعمل:
```bash
ollama serve
```
> ملاحظة: يستخدم النظام افتراضياً `qwen2.5:3b` على `http://localhost:11434`. يمكنك تغييره عبر متغيرات البيئة `OLLAMA_MODEL` و `OLLAMA_BASE_URL` (مثلاً `$env:OLLAMA_MODEL="gemma2:2b"` في PowerShell).

---

## 🚀 خطوات تثبيت المكتبات وتشغيل المشروع

```powershell
# 1. إنشاء بيئة افتراضية وتفعيلها (Windows PowerShell)
python -m venv venv
.\venv\Scripts\Activate.ps1

# 2. تثبيت المكتبات المطلوبة
pip install -r requirements.txt

# 3. تشغيل خادم FastAPI
python 04_app_server.py
```

بعد التشغيل، افتح المتصفح على الرابط:
- الواجهة العربية (RTL): `http://127.0.0.1:8000`
- توثيق API التفاعلي (Swagger): `http://127.0.0.1:8000/docs`

---

## 🐙 خطوات رفع المشروع على GitHub

```bash
# 1. تهيئة مستودع Git محلياً
git init

# 2. إضافة جميع الملفات (سيتم تجاهل venv و __pycache__ تلقائياً عبر .gitignore)
git add .

# 3. إنشاء أول Commit
git commit -m "Initial commit: Arabic Education & Finance Rule-Guided Chatbot with Ollama"

# 4. ربط المستودع بحسابك على GitHub (استبدل الرابط برابط مستودعك)
git branch -M main
git remote add origin https://github.com/USERNAME/arabic-edu-finance-chatbot.git

# 5. رفع المشروع
git push -u origin main
```
