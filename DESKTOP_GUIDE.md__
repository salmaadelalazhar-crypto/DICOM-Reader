# إنشاء برنامج ويندوز / Build the Windows program

## بالعربية

1. فك ضغط حزمة المصدر، وارفع **محتويات مجلد dicom-reader** إلى جذر مستودع GitHub، بما فيها المجلد المخفي `.github`.
2. افتح **Actions → Build Windows desktop EXE → Run workflow** (فعّل Actions أولاً إن طُلب).
3. بعد النجاح نزّل **DICOMReader-Windows-x64** من **Artifacts**.
4. فك ضغط الحزمة كاملة وشغّل `DICOMReader.exe`. احتفظ بالمجلد `_internal` بجواره.

**المتطلبات:** ويندوز 10/11 ‏64-bit فقط. لا يلزم Python ولا متصفح ولا WebView2. الواجهة نافذة أصلية مبنية بـ **PySide6 (Qt)**، وتعتمد معالجة الصور على `pydicom` و`numpy` و`pandas` دون الحاجة إلى Gemini أو PyTorch أو MONAI.

**اللغة:** تُختار من لغة عرض ويندوز: العربية ← عربي، وأي لغة أخرى ← إنجليزي.

**مفاتيح API والإعدادات:** لا يتطلب التطبيق مفتاح API لـ Gemini ولا يحتوي على شاشة إعداد مفتاح أو متغير `GEMINI_API_KEY`.

**الإنترنت والخصوصية:** قراءة ملفات DICOM والمحفوظات المضغوطة (`.zip`) والتحليل الإحصائي للشرائح وتصدير ملفات Excel تتم محلياً على الجهاز، وتُخفى بيانات المريض افتراضياً حتى يُفعّل خيار إظهارها (`Alt+P`). أما ميزة تحويل نص التقرير إلى صوت فتعتمد على مكتبة `gTTS` وتحتاج إلى اتصال بالإنترنت لإرسال النص المراد نطقه إلى خدمة Google الصوتية (ولا تُرسل صورة الأشعة نفسها إلى الخارج).

**عند حدوث خطأ في الفتح:** يُكتب السبب في `%LOCALAPPDATA%\DICOMReader\startup.log`.

**التحقق:** GitHub Actions يثبّت المكتبات ويشغّل الاختبارات ويبني البرنامج، ثم يجري اختبار دخان بسيطاً: يفتح البرنامج 30 ثانية فقط دون اختيار ملف أو استخدام الصوت؛ إن بقي مفتوحاً دون أن يغلق نفسه يُعدّ البناء ناجحاً. يُنصح بتجربة فتح الملفات وتصدير Excel وتشغيل الصوت على جهاز ويندوز فعلي.

## English

Upload the **contents of dicom-reader** (including `.github`) to the root of a GitHub repository, run **Actions → Build Windows desktop EXE → Run workflow**, download **DICOMReader-Windows-x64** from Artifacts, extract everything and run `DICOMReader.exe` (keep `_internal`).

Requires only 64-bit Windows 10/11 — no Python, browser, WebView2, Gemini, PyTorch, or MONAI. The interface is a native PySide6 (Qt) window, using `pydicom`, `numpy`, and `pandas` for processing. Language follows the Windows display language. No Gemini API key or `GEMINI_API_KEY` setup is required. DICOM/ZIP reading, slice analysis, and Excel exports run locally (with patient details hidden until toggled with `Alt+P`), while text-to-speech uses `gTTS` and requires internet access to send report text (never the image itself) to Google's TTS service. Startup errors are written to `%LOCALAPPDATA%\DICOMReader\startup.log`. The workflow runs the tests, builds the EXE, then runs a simple smoke test: the program is started for 30 seconds without opening a file or audio; if it stays open the build passes. Test file loading, Excel export, and audio playback on a real Windows machine.
