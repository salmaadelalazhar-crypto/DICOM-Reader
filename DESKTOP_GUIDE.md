# إنشاء برنامج ويندوز / Build the Windows program

## بالعربية

1. فك ضغط حزمة المصدر، وارفع **محتويات مجلد dicom-reader** إلى جذر مستودع GitHub، بما فيها المجلد المخفي `.github`.
2. افتح **Actions → Build Windows desktop EXE → Run workflow** (فعّل Actions أولاً إن طُلب).
3. بعد النجاح نزّل **DICOMReader-Windows-x64** من **Artifacts**. يستغرق البناء وقتاً بسبب PyTorch وMONAI.
4. فك ضغط الحزمة كاملة وشغّل `DICOMReader.exe`. احتفظ بالمجلد `_internal` بجواره.

**المتطلبات:** ويندوز 10/11 ‏64-bit فقط. لا يلزم Python ولا متصفح ولا WebView2. البرنامج نافذة عادية لا تفتح أي منفذ شبكة على الجهاز.

**اللغة:** تُختار من لغة عرض ويندوز: العربية ← عربي، وأي لغة أخرى ← إنجليزي.

**مفتاح Gemini:** عند أول فتح تظهر شاشة بخطوات إنشاء المفتاح من Google AI Studio؛ الصق المفتاح واضغط «حفظ»، ويُحفظ في `%LOCALAPPDATA%\DICOMReader` على جهاز المستخدم فقط. زر «تغيير مفتاح API» يحذفه لإدخال غيره. يمكن أيضاً ضبط متغير البيئة `GEMINI_API_KEY`. لا يوجد أي مفتاح داخل المصدر أو البرنامج.

**الإنترنت والخصوصية:** قراءة DICOM والتحليل محليان. Gemini وgTTS والتحدث بالميكروفون تحتاج الإنترنت وتُرسل التقرير والمؤشرات والمرفقات والكلام إلى Google — لا تُرسل صورة الأشعة نفسها. القارئ البديل يعمل بأصوات ويندوز دون إنترنت (يلزم تثبيت صوت عربي في ويندوز للقراءة بالعربية).

**عند حدوث خطأ في الفتح:** يُكتب السبب في `%LOCALAPPDATA%\DICOMReader\startup.log`.

**التحقق أثناء البناء:** ملف البناء وحده يثبّت المكتبات ويشغّل الاختبارات ويبني البرنامج، ثم يفتح البرنامج بالطريقة المعتادة لمدة 30 ثانية دون اختيار ملف أو استخدام الصوت أو المفتاح؛ إن بقي مفتوحاً دون أن يُغلق نفسه ينجح فحص بدء التشغيل. لا يوجد قسم تحقق أو وضع تحقق داخل البرنامج. يجب تجربة الصوت والميكروفون والمفتاح على جهاز ويندوز فعلي.

**اختبار البرنامج المبني (اختبار أساسي دون الذكاء الاصطناعي):** بعد نجاح البناء يعمل ملف **Test Windows app build (basic, no AI)** تلقائياً، ويمكن تشغيله يدوياً من **Actions → Test Windows app build (basic, no AI) → Run workflow**. يأخذ آخر نسخة مبنية من البرنامج في المستودع، ويختبرها في **بيئة نظيفة**: هذا الملف لا يثبّت Python ولا أي مكتبة إطلاقاً، بل يُخفي Python وpip وConda الموجودة مسبقاً على جهاز GitHub ويتأكد أنها لم تعد موجودة، فيعمل البرنامج بما داخل مجلده فقط. ثم:
1. يتأكد من وجود `DICOMReader.exe` والمجلد `_internal`، ويثبّت البرنامج بنسخ المجلد كاملاً إلى `%LOCALAPPDATA%\Programs\DICOMReader` (البرنامج لا يحتاج برنامج تثبيت).
2. ينزّل ملف DICOM خارجياً، ويفتح البرنامج بالطريقة العادية ثم يرفعه بزر «اختيار ملف»؛ لا يحتوي البرنامج نفسه على ملف تجريبي أو وضع تحقق.
3. يتأكد من ظهور الصورة والبيانات التقنية وتقرير MONAI، ومن استخدام MONAI + PyTorch.
4. يضغط زر الاستماع ويتأكد أن التقرير تحوّل إلى ملف MP3 عبر gTTS ويمكن تنزيله؛ يبلغ عن تعذّر تشغيل الصوت إن أظهر البرنامج ذلك، ولا يثبت سماع الصوت فعلياً لأن جهاز GitHub قد لا يحتوي على سماعات.
5. لا يتصل بـ Gemini، ولا يحتاج مفتاح API أو أي أسرار.

يتكرر الاختبار بالإنجليزية والعربية. تُعرض نتيجة كل خطوة (PASS/FAIL) في السجل، وتُحفظ في **DICOMReader-basic-check-results** مع نص التقرير وملف الصوت للاستماع إليه. إذا انتهت صلاحية آخر نسخة مبنية (14 يوماً) أعد تشغيل البناء أولاً.

**عند الفشل:** تظهر في أعلى صفحة الاختبار وفي ملخصه رسالة واضحة. إذا كان السبب نقص Python أو مكتبة داخل مجلد البرنامج تكون الرسالة: **App did not work: Python or a library is missing from the app folder**، ومعها رسالة الخطأ الدقيقة التي أظهرها البرنامج (مثل `ModuleNotFoundError: No module named 'torch'`). لأي خطأ آخر تكون الرسالة **App did not work** مع رسالة البرنامج نفسها. إذا ظهرت نافذة خطأ أو علق البرنامج، يُقرأ نص النافذة وتُلتقط صورة للشاشة `screen.png` ضمن النتائج.

## English

Upload the **contents of dicom-reader** (including `.github`) to the root of a GitHub repository, run **Actions → Build Windows desktop EXE → Run workflow**, download **DICOMReader-Windows-x64** from Artifacts, extract everything and run `DICOMReader.exe` (keep `_internal`).

Requires only 64-bit Windows 10/11 — no Python, browser or WebView2. The interface is a native PySide6 (Qt) window. Language follows the Windows display language. On first launch a setup screen guides each user to create a Gemini API key; it is stored only under `%LOCALAPPDATA%\DICOMReader` (or use the `GEMINI_API_KEY` environment variable). DICOM processing is local; Gemini, gTTS and speech recognition send their inputs (never the image itself) to Google. Startup errors are written to `%LOCALAPPDATA%\DICOMReader\startup.log`. The workflow runs the tests, builds the EXE, then runs a simple smoke test: the program is started for 30 seconds without opening a file, audio or the API key; if it stays open the build passes.

**Testing the built program (basic, no AI):** after a successful build, **Test Windows app build (basic, no AI)** runs automatically (or via Run workflow). It downloads the latest DICOMReader-Windows-x64 artifact, installs it by copying the folder to `%LOCALAPPDATA%\Programs\DICOMReader`, opens the program normally and uploads an externally downloaded DICOM through Choose file. It checks the image, technical data and MONAI + PyTorch report, generates gTTS audio and saves an MP3 — in English and Arabic. It reports playback errors if shown; it does not prove audible playback on a runner without speakers. No verification mode or sample scan is shipped inside the program. Gemini is not contacted and no API key is needed. This artifact-test workflow never installs Python or any library; it hides the Python, pip and Conda preinstalled on the GitHub server and confirms none can be found, so the app can only use what is inside its own folder. Step results, the report text and the MP3 are saved as **DICOMReader-basic-check-results**. On failure the run page and summary show a clear message — **App did not work: Python or a library is missing from the app folder** when that is the cause, otherwise **App did not work** — followed by the exact error the program showed. If an error window appears or the app hangs, the window text is read and a screenshot `screen.png` is saved.
