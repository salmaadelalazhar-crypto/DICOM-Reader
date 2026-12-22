# قارئ ملفات الأشعة الطبية (DICOM Reader) — المساعد السريري الميسر

برنامج ويندوز سريري موجه خصيصاً لمساعدة الأطباء وأطباء الأشعة المكفوفين وضعاف البصر في استكشاف وفحص صور الأشعة الطبية بصيغة DICOM من خلال تقارير طبية وصفية واضحة ومخرجات صوتية محلية ميسرة، دون الحاجة إلى عارض بصري تقليدي أو اتصال بالإنترنت.

الواجهة مبنية بـ **PySide6 (Qt)**: تعمل محلياً بالكامل على الجهاز لحماية خصوصية المرضى والبيانات الطبية، بدون متصفح، وبدون خادم محلي، وبدون أي اعتماد على واجهات خارجية.

> **تنبيه طبي:** هذا التقرير هو وصف تحليلي آلي للمساعدة السريرية الميسرة، ولا يُغني عن الفحص الطبي المباشر والقرار السريري للطبيب المعالج.

## الميزات السريرية الميسرة

1. **واجهة صوتية متوافقة بالكامل مع قارئات الشاشة:**
   - دعم كامل للتنقل عبر لوحة المفاتيح: زر `Enter` لتفعيل الخيارات، وزر `Space` لتشغيل وإيقاف القراءة الصوتية.
   - اختصارات لوحة المفاتيح الصريحة:
     - `Ctrl+O`: فتح ملف أشعة DICOM فردي أو أرشيف ZIP مضغوط.
     - `Page Down`: الانتقال للشريحة التالية في الفحوصات متعددة الشرائح.
     - `Page Up`: الانتقال للشريحة السابقة.
     - `Alt+P`: إظهار أو إخفاء بيانات المريض.
     - `Ctrl+S`: حفظ الملف الصوتي للتقرير بصيغة MP3.

2. **تقارير طبية سريرية بدلاً من المقاييس التقنية:**
   - التخلص التام من الأرقام والبيانات التقنية المضللة (مثل إنتروبيا الصورة، كثافة البكسلات المجردة، أبعاد الإطار).
   - صياغة تقرير طبي يصف نوع الفحص (CT, MRI, X-Ray, MG, Ultrasound, PET)، طبيعة العضو أو المنطقة المفحوصة، وخصائص الأنسجة (وحدات هونسفيلد للأشعة المقطعية، شدة الإشارة للرنين، الكثافة للأشعة السينية وتصوير الثدي).
   - توحيد العناوين لتكون واضحة ومباشرة: «التقرير الطبي» للملف الفردي، «التقرير الطبي للشريحة» للفحوصات متعددة الشرائح، و«ملخص الفحص بالكامل» للأرشيف الشامل.

3. **خصوصية وأمان تام لبيانات المريض (عمل محلي 100%):**
   - قراءة ملفات DICOM وتحليلها وتصدير Excel وتوليد الصوت عبر **Piper TTS** تتم كلها محلياً على الجهاز دون اتصال بالإنترنت أو إرسال أي نص أو صورة إلى خوادم خارجية.
   - مربع اختيار `[ ] إظهار بيانات المريض` (مغلق افتراضياً): لا يظهر اسم المريض أو هويته إلا عند التفعيل الصريح بطلب من الطبيب.

4. **تصدير النتائج والمقاطع الصوتية:**
   - توليد وحفظ ملف صوتي طبيعي وواضح بصيغة **MP3** باستخدام **Piper TTS** و`lameenc` (مع دعم الرجوع إلى **WAV** عند غياب `lameenc`).
   - تصدير جداول ميسرة بصيغة **Excel** (الشريحة الحالية أو ملخص الفحص بالكامل) متوافقة مع القراءة من اليمين لليسار.

## التشغيل من المصدر (للمطورين)

```bash
python -m pip install -r requirements.txt
python -m piper_tts.download_voices --data-dir assets/voices ar_JO-kareem-medium en_US-lessac-medium
python main.py
```

## English

**DICOM Reader (Accessible Clinical Edition)** is a native Windows desktop application built with **PySide6 (Qt)** for blind and low-vision clinicians to inspect DICOM scans through clear descriptive reports and natural offline spoken audio.

- **Fully offline & private:** DICOM/ZIP reading, slice analysis, Excel export, and **Piper TTS** voice synthesis all run 100% locally on the device. Patient details stay hidden by default (`Alt+P`).
- **Keyboard shortcuts:** `Ctrl+O` (open DICOM/ZIP), `Page Up` / `Page Down` (navigate slices), `Space` (play/pause audio), `Ctrl+S` (save MP3), `Alt+P` (toggle patient details).
- **Run from source:**

```bash
python -m pip install -r requirements.txt
python -m piper_tts.download_voices --data-dir assets/voices ar_JO-kareem-medium en_US-lessac-medium
python main.py
```
