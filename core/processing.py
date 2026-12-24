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


def _clean_tag_text(ds, tag):
    """Return a clean non-empty string DICOM tag value, or '' if absent."""
    val = getattr(ds, tag, None)
    if val is None:
        return ""
    if isinstance(val, (list, tuple)):
        parts = [str(v).strip() for v in val if str(v).strip()]
        return ", ".join(parts)
    text = str(val).strip()
    return text if text and text.lower() != "none" else ""


def _infer_plane(ds):
    """Infer anatomical plane (Axial / Sagittal / Coronal) from ImageOrientationPatient."""
    iop = getattr(ds, "ImageOrientationPatient", None)
    if iop is None:
        return ""
    try:
        vals = [float(x) for x in iop]
        if len(vals) != 6:
            return ""
        row = np.asarray(vals[:3], dtype=np.float32)
        col = np.asarray(vals[3:], dtype=np.float32)
        normal = np.abs(np.cross(row, col))
        axis = int(np.argmax(normal))
        if normal[axis] < 0.7:
            return ""
        return ("Sagittal", "Coronal", "Axial")[axis]
    except Exception:
        return ""


def _format_laterality(code):
    c = (code or "").strip().upper()
    if c == "L":
        return tr("أيسر")
    if c == "R":
        return tr("أيمن")
    if c == "B":
        return tr("ثنائي الجانب")
    return code.strip() if code else ""


def _extract_clinical_details(ds, modality):
    """Read useful, non-diagnostic DICOM tags for the medical report (not the basic metadata table)."""
    details = {}
    for key, tag in (
        ("study_desc", "StudyDescription"),
        ("series_desc", "SeriesDescription"),
        ("protocol", "ProtocolName"),
        ("reason", "RequestedProcedureDescription"),
        ("contrast", "ContrastBolusAgent"),
        ("contrast_route", "ContrastBolusRoute"),
        ("manufacturer", "Manufacturer"),
        ("institution", "InstitutionName"),
        ("study_time", "StudyTime"),
        ("spacing", "SpacingBetweenSlices"),
    ):
        val = _clean_tag_text(ds, tag)
        if val:
            details[key] = val

    if "reason" not in details:
        alt_reason = _clean_tag_text(ds, "ReasonForStudy")
        if alt_reason:
            details["reason"] = alt_reason

    lat = _clean_tag_text(ds, "ImageLaterality") or _clean_tag_text(ds, "Laterality")
    if lat:
        details["laterality"] = _format_laterality(lat)

    plane = _infer_plane(ds)
    if plane:
        details["plane"] = plane

    if modality in ("CT", "CR", "DX"):
        for key, tag in (("kvp", "KVP"), ("mas", "Exposure"), ("tube_current", "XRayTubeCurrent")):
            val = _clean_tag_text(ds, tag)
            if val:
                details[key] = val

    if modality == "CT":
        wc = _clean_tag_text(ds, "WindowCenter")
        ww = _clean_tag_text(ds, "WindowWidth")
        if wc and ww:
            details["window_center"] = wc
            details["window_width"] = ww

    if modality == "MR":
        for key, tag in (
            ("field_strength", "MagneticFieldStrength"),
            ("tr", "RepetitionTime"),
            ("te", "EchoTime"),
            ("flip_angle", "FlipAngle"),
            ("sequence", "ScanningSequence"),
        ):
            val = _clean_tag_text(ds, tag)
            if val:
                details[key] = val

    if modality in ("MG", "CR", "DX"):
        vp = _clean_tag_text(ds, "ViewPosition")
        if vp:
            details["view_position"] = vp

    if modality == "MG":
        for key, tag in (("compression_force", "CompressionForce"), ("body_thickness", "BodyPartThickness")):
            val = _clean_tag_text(ds, tag)
            if val:
                details[key] = val

    if modality == "US":
        td = _clean_tag_text(ds, "TransducerType") or _clean_tag_text(ds, "ImageType")
        if td:
            details["us_mode"] = td

    if modality in ("PT", "NM"):
        units = _clean_tag_text(ds, "Units")
        if units:
            details["units"] = units
        rp_seq = getattr(ds, "RadiopharmaceuticalInformationSequence", None)
        if rp_seq:
            first_rp = rp_seq[0]
            agent = _clean_tag_text(first_rp, "Radiopharmaceutical")
            if agent:
                details["radiopharm"] = agent
            dose = _clean_tag_text(first_rp, "RadionuclideTotalDose")
            if dose:
                details["total_dose"] = dose

    return details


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

    hu_stats = None
    tissue_pct = None
    if modality == 'CT':
        hu_img = img2d * slope + intercept
        hu_mean = float(np.mean(hu_img))
        hu_stats = {
            "min": float(np.min(hu_img)),
            "p10": float(np.percentile(hu_img, 10)),
            "p50": float(np.percentile(hu_img, 50)),
            "p90": float(np.percentile(hu_img, 90)),
            "max": float(np.max(hu_img)),
        }
        total_px = float(hu_img.size) or 1.0
        tissue_pct = {
            "air": float(np.sum(hu_img < -200)) * 100.0 / total_px,
            "fat": float(np.sum((hu_img >= -200) & (hu_img < -20))) * 100.0 / total_px,
            "soft": float(np.sum((hu_img >= -20) & (hu_img < 100))) * 100.0 / total_px,
            "bone": float(np.sum(hu_img >= 100)) * 100.0 / total_px,
        }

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
        "hu_stats": hu_stats,
        "tissue_pct": tissue_pct,
        "symmetry": symmetry,
        "norm": norm,
        "modality": modality,
        "details": _extract_clinical_details(ds, modality),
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

    details = a.get("details") or {}

    if details.get("study_desc"):
        lines.append(tr('وصف الفحص: {v0}.', v0=details["study_desc"]))
    if details.get("series_desc"):
        lines.append(tr('السلسلة: {v0}.', v0=details["series_desc"]))
    if details.get("protocol") and details.get("protocol") != details.get("series_desc"):
        lines.append(tr('البروتوكول: {v0}.', v0=details["protocol"]))
    if details.get("reason"):
        lines.append(tr('سبب الفحص: {v0}.', v0=details["reason"]))
    if details.get("laterality"):
        lines.append(tr('الجانب: {v0}.', v0=details["laterality"]))
    if details.get("plane"):
        lines.append(tr('اتجاه المقطع: {v0}.', v0=details["plane"]))
    if details.get("contrast"):
        contrast_text = details["contrast"]
        if details.get("contrast_route"):
            contrast_text += f" ({details['contrast_route']})"
        lines.append(tr('الصبغة: {v0}.', v0=contrast_text))

    hu_stats = a.get("hu_stats")
    tissue_pct = a.get("tissue_pct")
    if mod == 'CT' and hu_stats and tissue_pct:
        lines.append(tr(
            'توزيع الكثافة (HU): الأدنى {v0:.0f}، المئين العاشر {v1:.0f}، الوسيط {v2:.0f}، المئين التسعون {v3:.0f}، الأعلى {v4:.0f}.',
            v0=hu_stats["min"], v1=hu_stats["p10"], v2=hu_stats["p50"],
            v3=hu_stats["p90"], v4=hu_stats["max"],
        ))
        lines.append(tr(
            'نسب الكثافة في الشريحة: هواء {v0:.1f}%، شحم {v1:.1f}%، أنسجة رخوة {v2:.1f}%، عظم {v3:.1f}%.',
            v0=tissue_pct["air"], v1=tissue_pct["fat"],
            v2=tissue_pct["soft"], v3=tissue_pct["bone"],
        ))
        ct_params = []
        if details.get("kvp"):
            ct_params.append(f"kVp {details['kvp']}")
        if details.get("mas"):
            ct_params.append(f"mAs {details['mas']}")
        elif details.get("tube_current"):
            ct_params.append(f"mA {details['tube_current']}")
        if details.get("window_center") and details.get("window_width"):
            ct_params.append(f"W/L {details['window_width']}/{details['window_center']}")
        if ct_params:
            lines.append(tr('إعدادات الأشعة المقطعية: {v0}.', v0=", ".join(ct_params)))

    if mod == 'MR':
        mr_params = []
        if details.get("sequence"):
            mr_params.append(f"Sequence {details['sequence']}")
        if details.get("field_strength"):
            mr_params.append(f"{details['field_strength']} T")
        if details.get("tr"):
            mr_params.append(f"TR {details['tr']} ms")
        if details.get("te"):
            mr_params.append(f"TE {details['te']} ms")
        if details.get("flip_angle"):
            mr_params.append(f"Flip {details['flip_angle']}°")
        if mr_params:
            lines.append(tr('معاملات الرنين المغناطيسي: {v0}.', v0=", ".join(mr_params)))

    if mod in ('MG', 'CR', 'DX'):
        if details.get("view_position"):
            lines.append(tr('وضعية التصوير: {v0}.', v0=details["view_position"]))
        if mod in ('CR', 'DX'):
            xr_params = []
            if details.get("kvp"):
                xr_params.append(f"kVp {details['kvp']}")
            if details.get("mas"):
                xr_params.append(f"mAs {details['mas']}")
            if xr_params:
                lines.append(tr('إعدادات الأشعة: {v0}.', v0=", ".join(xr_params)))
        if mod == 'MG':
            mg_params = []
            if details.get("body_thickness"):
                mg_params.append(tr('سماكة الضغط {v0} ملم', v0=details["body_thickness"]))
            if details.get("compression_force"):
                mg_params.append(tr('قوة الضغط {v0} نيوتن', v0=details["compression_force"]))
            if mg_params:
                lines.append(tr('بيانات تصوير الثدي: {v0}.', v0="، ".join(mg_params)))

    if mod == 'US' and details.get("us_mode"):
        lines.append(tr('بيانات الموجات فوق الصوتية: {v0}.', v0=details["us_mode"]))

    if mod in ('PT', 'NM'):
        nuc_parts = []
        if details.get("radiopharm"):
            nuc_parts.append(details["radiopharm"])
        if details.get("total_dose"):
            nuc_parts.append(tr('الجرعة {v0}', v0=details["total_dose"]))
        if details.get("units"):
            nuc_parts.append(tr('الوحدة {v0}', v0=details["units"]))
        if nuc_parts:
            lines.append(tr('بيانات الطب النووي: {v0}.', v0="، ".join(nuc_parts)))

    sym = a.get("symmetry", 0.0) * 100.0
    sym_desc = tr('جيد') if sym >= 85 else (tr('مقبول') if sym >= 70 else tr('منخفض'))
    lines.append(tr('نسبة التماثل بين الجانبين {v0:.1f} بالمئة، وهو تماثل {v1}.', v0=sym, v1=sym_desc))

    if details.get("study_time"):
        lines.append(tr('وقت الفحص: {v0}.', v0=details["study_time"]))
    if details.get("manufacturer") or details.get("institution"):
        device_parts = [p for p in (details.get("manufacturer"), details.get("institution")) if p]
        lines.append(tr('الجهاز والجهة: {v0}.', v0=" - ".join(device_parts)))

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
    first_details = slices[0].analysis.get('details') or {}
    if first_details.get('study_desc'):
        lines.append(tr('وصف الفحص: {v0}.', v0=first_details['study_desc']))
    if first_details.get('plane'):
        lines.append(tr('اتجاه المقطع: {v0}.', v0=first_details['plane']))
    if first_details.get('contrast'):
        lines.append(tr('الصبغة: {v0}.', v0=first_details['contrast']))
    if len(slices) > 1 and first_details.get('spacing'):
        lines.append(tr('المسافة بين الشرائح: {v0} ملم.', v0=first_details['spacing']))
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
