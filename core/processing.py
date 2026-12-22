# -*- coding: utf-8 -*-
"""
DICOM medical processing engine: reading, clinical analysis, medical report generation, and TTS.
"""
import io
import os
import zipfile
import re
import unicodedata
import wave
from html import unescape
from itertools import chain
from pathlib import Path

import numpy as np
import pandas as pd
import pydicom

from desktop.i18n import is_arabic, language, tr
from desktop.runtime import root as runtime_root, state_dir

try:
    from piper_tts import PiperVoice
    TTS_OK, TTS_ERROR = True, ""
except Exception as _error:
    PiperVoice = None
    TTS_OK, TTS_ERROR = False, f"{type(_error).__name__}: {_error}"

_voice_cache = {}

MAX_MB = 200
MAX_BYTES = MAX_MB * 1024 * 1024


def check_size(nbytes):
    """Refuse files (or archive contents) larger than MAX_MB."""
    if nbytes > MAX_BYTES:
        raise ValueError(tr('حجم الملف يتجاوز الحد المسموح ({v0} ميغابايت).', v0=MAX_MB))


def _number(value, default):
    """DICOM numeric tag as float; empty or broken values fall back to the default."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def safe(ds, tag, default=None):
    if default is None:
        default = tr('غير متوفر')
    v = getattr(ds, tag, None)
    if v is None or str(v).strip() == "":
        return default
    return str(v)


def modality_names():
    return {
        "CT": tr('أشعة مقطعية (CT)'),
        "MR": tr('رنين مغناطيسي (MRI)'),
        "CR": tr('أشعة سينية محوسبة (CR)'),
        "DX": tr('أشعة سينية رقمية (DX)'),
        "US": tr('موجات فوق صوتية (US)'),
        "MG": tr('تصوير الثدي الشعاعي (MG)'),
        "PT": tr('تصوير مقطعي بالإصدار البوزيتروني (PET)'),
        "NM": tr('طب نووي (NM)'),
        "XA": tr('تصوير الأوعية (XA)'),
    }


def modality_name(code):
    """Readable clinical name of a DICOM modality code (CT, MR, MG...)."""
    return modality_names().get(code, code)


# English keys that tests and callers may use instead of the translated labels
_META_ALIASES = {
    'filename': 'اسم الملف',
    'modality': 'نوع الجهاز',
    'body_part': 'الجزء المفحوص',
    'study_date': 'تاريخ الفحص',
    'slice_location': 'موقع الشريحة',
    'slice_thickness': 'سماكة الشريحة',
    'slice': 'الشريحة الحالية',
}


class ClinicalMeta(dict):
    """Ordinary dict of translated labels that also answers meta['filename'] etc."""

    def __missing__(self, key):
        alias = _META_ALIASES.get(key)
        if alias is not None:
            label_key = tr(alias)
            if dict.__contains__(self, label_key):
                return dict.__getitem__(self, label_key)
        raise KeyError(key)


def read_dicom(file_bytes):
    with io.BytesIO(file_bytes) as buf:
        ds = pydicom.dcmread(buf, force=True)
        arr = ds.pixel_array.astype(np.float32)
    samples = int(getattr(ds, 'SamplesPerPixel', 1) or 1)
    if samples > 1 and arr.ndim >= 3 and arr.shape[-1] == samples:
        # colour image (RGB/YBR): convert to grayscale so it is not split into fake slices
        arr = arr[..., :3].mean(axis=-1).astype(np.float32)
    return ds, arr


def frame_count(ds, arr):
    try:
        frames = int(getattr(ds, 'NumberOfFrames', 1) or 1)
    except (TypeError, ValueError):
        frames = 1
    if arr.ndim == 3 and frames > 1 and arr.shape[0] == frames:
        return frames
    return 1


def to_2d(arr):
    if arr.ndim == 2:
        return arr
    if arr.ndim == 3:
        return arr[arr.shape[0] // 2]
    if arr.ndim == 4:
        return arr[0, 0]
    return arr.reshape((arr.shape[-2], arr.shape[-1]))


def clinical_analysis(ds, img2d):
    modality = getattr(ds, 'Modality', 'OT')
    p_min = float(np.min(img2d))
    p_max = float(np.max(img2d))
    p_mean = float(np.mean(img2d))
    p_std = float(np.std(img2d))

    hu_mean = None
    slope = _number(getattr(ds, 'RescaleSlope', None), 1.0)
    intercept = _number(getattr(ds, 'RescaleIntercept', None), 0.0)

    if modality == 'CT':
        hu_mean = p_mean * slope + intercept

    h, w = img2d.shape
    mid = w // 2
    if mid == 0:
        # one pixel wide: there are no two sides to compare
        symmetry = 1.0
    else:
        left_part = img2d[:, :mid]
        right_part = np.fliplr(img2d[:, mid:mid + left_part.shape[1]])
        left_std, right_std = float(np.std(left_part)), float(np.std(right_part))
        if left_std < 1e-6 and right_std < 1e-6:
            # both sides flat: identical means a perfectly symmetric image
            symmetry = 1.0 if abs(float(np.mean(left_part)) - float(np.mean(right_part))) < 1e-6 else 0.0
        else:
            corr = float(np.mean((left_part - np.mean(left_part)) * (right_part - np.mean(right_part)))
                         / (left_std * right_std + 1e-5))
            symmetry = max(0.0, min(1.0, (corr + 1.0) / 2.0))

    denom_norm = (p_max - p_min) if p_max > p_min else 1.0
    norm = ((img2d - p_min) / denom_norm).astype(np.float32)

    return {
        "mean": p_mean,
        "std": p_std,
        "hu_mean": hu_mean,
        "symmetry": symmetry,
        "norm": norm,
        "modality": modality,
    }


def build_report(meta, a):
    mod = a.get("modality", "")
    lines = [
        tr('نوع الفحص: {v0}.', v0=meta.get(tr('نوع الجهاز'), tr('غير متوفر'))),
        tr('الجزء المفحوص: {v0}.', v0=meta.get(tr('الجزء المفحوص'), tr('غير محدد'))),
    ]

    slice_loc = meta.get(tr('موقع الشريحة'), '')
    slice_thick = meta.get(tr('سماكة الشريحة'), '')
    if slice_loc and slice_loc != tr('غير متوفر'):
        lines.append(tr('موقع الشريحة {v0} ملم، وسماكتها {v1} ملم.', v0=slice_loc, v1=slice_thick))

    if mod == 'CT' and a.get("hu_mean") is not None:
        hu = a["hu_mean"]
        if hu < -200:
            desc = tr('كثافة هوائية')
        elif hu < -20:
            desc = tr('كثافة شحمية')
        elif hu < 45:
            desc = tr('كثافة نسيجية رخوة')
        elif hu < 100:
            desc = tr('كثافة نسيجية صلبة')
        else:
            desc = tr('كثافة عظمية عالية')
        lines.append(tr('متوسط كثافة الأنسجة {v0:.1f} وحدة هونسفيلد (HU)، وهو ما يتوافق مع {v1}.', v0=hu, v1=desc))
    elif mod == 'MR':
        lines.append(tr('متوسط شدة الإشارة المعيارية {v0:.1f} بانحراف معياري {v1:.1f}.', v0=a['mean'], v1=a['std']))
    elif mod == 'MG':
        lines.append(tr('متوسط الكثافة الإشعاعية لنسيج الثدي {v0:.1f} بانحراف معياري {v1:.1f}.', v0=a['mean'], v1=a['std']))
    else:
        lines.append(tr('متوسط شدة الإشارة {v0:.1f} بانحراف معياري {v1:.1f}.', v0=a['mean'], v1=a['std']))

    sym = a.get("symmetry", 0.0) * 100.0
    sym_desc = tr('جيد') if sym >= 85 else (tr('مقبول') if sym >= 70 else tr('منخفض'))
    lines.append(tr('نسبة التماثل بين الجانبين {v0:.1f} بالمئة، وهو تماثل {v1}.', v0=sym, v1=sym_desc))
    lines.append(tr('تنبيه طبي: هذا التقرير آلي للمساعدة السريرية فقط، ويجب مراجعته من قبل الطبيب المختص.'))
    return lines


def speech_text(text):
    text = re.sub(r'</?[A-Za-z][^>]*>', ' ', text)
    text = unescape(text)
    text = re.sub(r'!\[([^\]]*)\]\([^)]*\)', r'\1', text)
    text = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', text)
    text = re.sub(r'https?://\S+', ' ', text)
    text = re.sub(r'^\s*```[^\n]*$', '', text, flags=re.MULTILINE)
    text = re.sub(r'^\s*(?:[-*•]+|\d+[.)])\s+', '', text, flags=re.MULTILINE)
    text = re.sub(r'^\s*[-_:| ]{3,}\s*$', '', text, flags=re.MULTILINE)
    operators = {
        '%': ('بالمئة', 'percent'),
        '٪': ('بالمئة', 'percent'),
        '±': ('زائد أو ناقص', 'plus or minus'),
        '×': ('في', 'by'),
        '÷': ('مقسوم على', 'divided by'),
        '≤': ('أقل من أو يساوي', 'less than or equal to'),
        '≥': ('أكبر من أو يساوي', 'greater than or equal to'),
        '<': ('أقل من', 'less than'),
        '>': ('أكبر من', 'greater than'),
        '=': ('يساوي', 'equals'),
        '+': ('زائد', 'plus'),
    }
    for symbol, words in operators.items():
        text = text.replace(symbol, ' ' + words[0 if is_arabic() else 1] + ' ')
    text = re.sub(r'(?<=\d)\s*[-–]\s*(?=\d)', ' إلى ' if is_arabic() else ' to ', text)
    text = re.sub(r'(?<!\w)[−-](?=\d)', 'سالب ' if is_arabic() else 'minus ', text)
    text = text.replace('^2', ' تربيع ' if is_arabic() else ' squared ')
    text = text.replace('^3', ' تكعيب ' if is_arabic() else ' cubed ')
    text = ''.join(char if (unicodedata.category(char)[0] in 'LNM' or char.isspace()
                            or char in '.,،;؛:!?؟/٫٬') else ' ' for char in text)
    return ' '.join(text.split())


def _find_piper_voice(lang):
    """Locate a bundled or local Piper .onnx voice model for the active language."""
    override = os.environ.get("DICOM_PIPER_VOICE")
    if override and os.path.isfile(override):
        return Path(override)
    prefix = "ar_" if lang == "ar" else "en_"
    search_dirs = (
        runtime_root() / "assets" / "voices",
        runtime_root() / "voices",
        state_dir() / "voices",
    )
    for folder in search_dirs:
        if not folder.is_dir():
            continue
        matches = sorted(p for p in folder.glob("*.onnx") if p.name.startswith(prefix))
        if matches:
            return matches[0]
    return None


def _load_piper_voice(voice_path):
    key = str(voice_path)
    if key not in _voice_cache:
        _voice_cache[key] = PiperVoice.load(key, use_cuda=False)
    return _voice_cache[key]


def _synthesize_wav_bytes(voice, text):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav_file:
        voice.synthesize_wav(text, wav_file)
    data = buf.getvalue()
    if len(data) <= 44:
        raise RuntimeError(tr('خدمة تحويل النص إلى صوت غير متوفرة.'))
    return data


def _synthesize_mp3_bytes(voice, text, lameenc):
    chunks = iter(voice.synthesize(text))
    try:
        first = next(chunks)
    except StopIteration as error:
        raise RuntimeError(tr('خدمة تحويل النص إلى صوت غير متوفرة.')) from error

    encoder = lameenc.Encoder()
    encoder.set_in_sample_rate(first.sample_rate)
    encoder.set_channels(first.sample_channels)
    encoder.set_bit_rate(64)
    encoder.set_quality(5)

    out = bytearray()
    for chunk in chain((first,), chunks):
        if (
            chunk.sample_rate != first.sample_rate
            or chunk.sample_channels != first.sample_channels
        ):
            raise RuntimeError(tr('خدمة تحويل النص إلى صوت غير متوفرة.'))
        encoded = encoder.encode(chunk.audio_int16_bytes)
        if encoded:
            out.extend(encoded)
    out.extend(encoder.flush())
    if not out:
        raise RuntimeError(tr('خدمة تحويل النص إلى صوت غير متوفرة.'))
    return bytes(out)


def tts_bytes(text):
    if not TTS_OK:
        raise RuntimeError(TTS_ERROR or tr('خدمة تحويل النص إلى صوت غير متوفرة.'))
    clean = speech_text(text)
    if not clean:
        raise ValueError(tr('لا يوجد نص صالح للتحويل إلى صوت.'))
    voice_path = _find_piper_voice(language())
    if voice_path is None:
        raise RuntimeError(tr('خدمة تحويل النص إلى صوت غير متوفرة.'))
    voice = _load_piper_voice(voice_path)
    try:
        import lameenc
    except ImportError:
        return _synthesize_wav_bytes(voice, clean)
    return _synthesize_mp3_bytes(voice, clean, lameenc)


def build_excel(meta, a, report_lines):
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine='openpyxl') as writer:
        meta_items = list(meta.items())
        pd.DataFrame(meta_items, columns=[tr('البيان الطبي'), tr('القيمة')]).to_excel(writer, sheet_name=tr('معلومات الفحص'), index=False)
        pd.DataFrame({tr('التقرير الطبي'): report_lines}).to_excel(writer, sheet_name=tr('التقرير الطبي'), index=False)
    return buf.getvalue()


def build_examination_summary(slices):
    """Spoken/readable summary of a whole examination (all slices together)."""
    slices = list(slices)
    if not slices:
        return [tr('لا توجد شرائح في هذا الفحص.')]
    first = slices[0].meta
    lines = [
        tr('ملخص الفحص بالكامل'),
        tr('عدد الشرائح: {v0}.', v0=len(slices)),
        tr('نوع الفحص: {v0}.', v0=first.get(tr('نوع الجهاز'), tr('غير متوفر'))),
        tr('الجزء المفحوص: {v0}.', v0=first.get(tr('الجزء المفحوص'), tr('غير محدد'))),
    ]
    hu_values = [s.analysis['hu_mean'] for s in slices if s.analysis.get('hu_mean') is not None]
    if hu_values:
        lines.append(tr('متوسط الكثافة عبر الشرائح من {v0:.1f} إلى {v1:.1f} وحدة هونسفيلد (HU).',
                        v0=min(hu_values), v1=max(hu_values)))
    else:
        means = [s.analysis['mean'] for s in slices]
        lines.append(tr('متوسط شدة الإشارة عبر الشرائح من {v0:.1f} إلى {v1:.1f}.',
                        v0=min(means), v1=max(means)))
    lines.append(tr('تنبيه طبي: هذا التقرير آلي للمساعدة السريرية فقط، ويجب مراجعته من قبل الطبيب المختص.'))
    return lines


def build_slices_excel(slices):
    slices = list(slices)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine='openpyxl') as writer:
        pd.DataFrame({tr('التقرير الطبي'): build_examination_summary(slices)}).to_excel(
            writer, sheet_name=tr('التقرير الطبي'), index=False)
        summary_rows = []
        for s in slices:
            summary_rows.append({
                tr('الشريحة'): s.meta.get(tr('الشريحة الحالية'), ''),
                tr('نوع الجهاز'): s.meta.get(tr('نوع الجهاز'), ''),
                tr('موقع الشريحة'): s.meta.get(tr('موقع الشريحة'), ''),
                tr('متوسط الشدة'): f"{s.analysis['mean']:.2f}",
                tr('وحدات هونسفيلد (HU)'): f"{s.analysis['hu_mean']:.1f}" if s.analysis.get('hu_mean') is not None else '-',
            })
        pd.DataFrame(summary_rows).to_excel(writer, sheet_name=tr('ملخص الفحص بالكامل'), index=False)
    return buf.getvalue()


# names used by the tests and older callers
to_excel_bytes = build_excel
examination_excel_bytes = build_slices_excel


class ExaminationResult:
    def __init__(self, meta, analysis, lines, slices=()):
        self.meta = meta
        self.analysis = analysis
        self.lines = lines
        self.slices = list(slices)

    @property
    def is_multiframe(self):
        return len(self.slices) > 1

    def __iter__(self):
        # allows: meta, analysis, lines = analyze_one(...)
        return iter((self.meta, self.analysis, self.lines))


def _analyze_frame(ds, name, data_size, img2d, slice_number=None, frame_count=None):
    mod = safe(ds, 'Modality', tr('غير متوفر'))
    meta = ClinicalMeta({
        tr('اسم الملف'): name,
        tr('نوع الجهاز'): modality_names().get(mod, mod),
        tr('الجزء المفحوص'): safe(ds, 'BodyPartExamined', tr('غير محدد')),
        tr('تاريخ الفحص'): safe(ds, 'StudyDate', tr('غير متوفر')),
        tr('موقع الشريحة'): safe(ds, 'SliceLocation', tr('غير متوفر')),
        tr('سماكة الشريحة'): safe(ds, 'SliceThickness', tr('غير متوفر')),
        tr('معرّف المريض'): safe(ds, 'PatientID', tr('محجوب')),
        tr('اسم المريض'): safe(ds, 'PatientName', tr('محجوب')),
        tr('عمر المريض'): safe(ds, 'PatientAge', tr('غير متوفر')),
        tr('جنس المريض'): safe(ds, 'PatientSex', tr('غير متوفر')),
    })
    if slice_number is not None:
        meta[tr('الشريحة الحالية')] = f"{slice_number} / {frame_count}"

    a = clinical_analysis(ds, img2d)
    lines = build_report(meta, a)
    return ExaminationResult(meta, a, lines)


def analyze_one(name, data):
    ds, arr = read_dicom(data)
    total = frame_count(ds, arr)
    if total > 1:
        slices = []
        for i in range(total):
            frame_2d = to_2d(arr[i])
            slices.append(_analyze_frame(ds, name, len(data), frame_2d, i + 1, total))
        first = slices[0]
        return ExaminationResult(first.meta, first.analysis, first.lines, slices)
    img2d = to_2d(arr)
    return _analyze_frame(ds, name, len(data), img2d)


def extract_dicoms_from_zip(zip_bytes):
    out = []
    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes), 'r')
    except zipfile.BadZipFile:
        raise ValueError(tr('الملف المضغوط تالف أو غير صالح.')) from None
    with zf:
        members = [info for info in zf.infolist() if not info.is_dir()]
        check_size(sum(info.file_size for info in members))
        for info in members:
            if info.filename.startswith('__MACOSX/') or '/__MACOSX/' in info.filename:
                continue
            base = info.filename.rsplit('/', 1)[-1]
            if base.startswith(('.', '__MACOSX')):
                continue
            raw = zf.read(info.filename)
            if len(raw) < 132:
                continue
            if raw[128:132] == b'DICM' or base.lower().endswith(('.dcm', '.dicom', '.ima')):
                out.append((base, raw))
    return out


def examination_slices(results):
    all_slices = []
    for r in results:
        if r.slices:
            all_slices.extend(r.slices)
        else:
            all_slices.append(r)
    return all_slices


def load_files(file_name, raw):
    check_size(len(raw))
    if file_name.lower().endswith('.zip'):
        dicoms = extract_dicoms_from_zip(raw)
        if not dicoms:
            raise ValueError(tr('لم يُعثر على أي ملف أشعة داخل الملف المضغوط.'))
        return dicoms
    return [(file_name, raw)]


def analyze_all(files, progress=None):
    results, failed = [], []
    for i, (name, data) in enumerate(files):
        try:
            results.append(analyze_one(name, data))
        except Exception as e:
            failed.append((name, str(e)))
        if progress:
            progress(i + 1, len(files))
    return results, failed
