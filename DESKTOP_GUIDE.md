# إنشاء برنامج ويندوز / Build the Windows program

## بالعربية

1. فك ضغط حزمة المصدر، وارفع **محتويات مجلد dicom-reader** إلى جذر مستودع GitHub، بما فيها المجلد المخفي `.github`.
2. افتح **Actions → Build Windows desktop EXE → Run workflow** (فعّل Actions أولاً إن طُلب).
3. بعد النجاح نزّل **DICOMReader-Windows-x64** من **Artifacts**.
4. فك ضغط الحزمة كاملة وشغّل `DICOMReader.exe`. احتفظ بالمجلد `_internal` بجواره (يحتوي على مكتبات البرنامج وأصوات Piper داخل `_internal/assets/voices`).

**المتطلبات:** ويندوز 10/11 ‏64-bit فقط. لا يلزم Python ولا متصفح ولا WebView2. الواجهة نافذة أصلية مبنية بـ **PySide6 (Qt)**، وتعتمد معالجة الصور على `pydicom` و`numpy` و`pandas`، والنطق المحلي على **Piper TTS** (`piper-tts`) مع ترميز MP3 عبر `lameenc`.

**اللغة:** تُختار تلقائياً من لغة عرض ويندوز: العربية ← عربي، وأي لغة أخرى ← إنجليزي.

**الخصوصية والعمل بدون إنترنت:** قراءة ملفات DICOM والمحفوظات المضغوطة (`.zip`) والتحليل الإحصائي للشرائح وتصدير ملفات Excel وتوليد الصوت عبر **Piper TTS** تتم كلها **محلياً بالكامل على الجهاز** دون إرسال أي نص أو صورة إلى أي خادم خارجي. تُخفى بيانات المريض افتراضياً حتى يُفعّل خيار إظهارها (`Alt+P`).

**الأصوات المدمجة:** يقوم سير العمل على GitHub Actions تلقائياً بتحميل صوتَي **Piper TTS** (العربي `ar_JO-kareem-medium` والإنجليزي `en_US-lessac-medium`) ودمجهما داخل `dist/DICOMReader/_internal/assets/voices`.

**عند حدوث خطأ في الفتح:** يُكتب السبب في `%LOCALAPPDATA%\DICOMReader\startup.log`.

**التحقق:** GitHub Actions يثبّت المكتبات، ويحمّل أصوات Piper، ويشغّل الاختبارات، ويبني البرنامج، ويدمج الأصوات داخل `_internal/assets/voices`، ثم يجري اختبار دخان بسيطاً (فتح البرنامج 30 ثانية والتأكد من بقائه مفتوحاً). يُنصح بتجربة فتح الملفات وتصدير Excel وتشغيل الصوت على جهاز ويندوز فعلي.

## English

Upload the **contents of dicom-reader** (including `.github`) to the root of a GitHub repository, run **Actions → Build Windows desktop EXE → Run workflow**, download **DICOMReader-Windows-x64** from Artifacts, extract everything, and run `DICOMReader.exe` (keep `_internal` next to it, as it includes the bundled Piper voices under `_internal/assets/voices`).

Requires only 64-bit Windows 10/11 — no Python, browser, or WebView2. The interface is a native **PySide6 (Qt)** window using `pydicom`, `numpy`, and `pandas` for processing, and **Piper TTS** (`piper-tts`) with `lameenc` for local MP3 audio generation. Language follows the Windows display language (Arabic → Arabic, anything else → English).

Everything runs **100% locally offline**: DICOM/ZIP reading, slice analysis, Excel export, and Piper TTS speech synthesis never send any text or images to external servers. Patient details remain hidden until toggled with `Alt+P`. The GitHub Actions workflow automatically downloads the Arabic (`ar_JO-kareem-medium`) and English (`en_US-lessac-medium`) Piper voices and bundles them into `dist/DICOMReader/_internal/assets/voices`. Startup errors are written to `%LOCALAPPDATA%\DICOMReader\startup.log`. After building, the workflow runs a 30-second smoke test; test file loading, Excel export, and audio playback on a real Windows machine.
