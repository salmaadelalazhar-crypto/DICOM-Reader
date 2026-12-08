"""Gemini conversation state for one MONAI report (the logic of the old ui.py, without any UI library)."""
import mimetypes
import os
from dataclasses import dataclass, field

from desktop.i18n import tr
from .service import Attachment

ATTACHMENT_TYPES = ("pdf", "txt", "csv", "json", "jpg", "jpeg", "png", "webp")


def model_title(label: str) -> str:
    return "Google Gemini " + label.removeprefix("Gemini ").strip()


def resolve_api_key() -> str | None:
    """GEMINI_API_KEY from the environment first, then the key saved on this device."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        from desktop.api_key import load_api_key
        key = load_api_key()
        if key:
            os.environ["GEMINI_API_KEY"] = key
    return key or None


def attachment_from_path(path: str) -> Attachment:
    with open(path, "rb") as fh:
        data = fh.read()
    name = os.path.basename(path)
    return Attachment(name, mimetypes.guess_type(name)[0] or "application/octet-stream", data)


@dataclass
class Message:
    role: str  # "user" | "assistant"
    text: str
    files: list[str] = field(default_factory=list)
    audio: bytes | None = None
    slice_index: int | None = None


class Conversation:
    """One report = one conversation. Changing the report means a new Conversation (no mixing of cases)."""

    def __init__(self, monai_report: str, study_reports: tuple[str, ...] = ()):
        self.study_reports = tuple(study_reports)
        self.active_index = 0
        self.monai_report = monai_report
        self.analysis: str | None = None
        self.ai_audio: bytes | None = None
        self.messages: list[Message] = []
        self.auto_attempted = False

    def should_auto_send(self, notes: str, files) -> bool:
        """At most one automatic attempt per report (including failures), with the default prompt."""
        return not notes.strip() and not files and not self.auto_attempted

    def select_slice(self, index):
        if not 0 <= index < len(self.study_reports):
            return
        self.active_index = index
        self.monai_report = self.study_reports[index]

    def context(self, focus_active=True) -> str:
        text = self.monai_report
        if self.study_reports:
            text = (tr('ركز الإجابة على الشريحة النشطة رقم {v0}، واستخدم بقية الشرائح كسياق للفحص نفسه فقط.', v0=self.active_index + 1)
                    if focus_active else tr('لخّص الفحص بأكمله باستخدام جميع تقارير الشرائح المتاحة، ولا تقتصر على الشريحة النشطة.'))
            text += tr('\n\n[تقرير الشريحة النشطة]:\n') + self.monai_report
            text += tr('\n\n[سياق الفحص الكامل]:\n') + "\n\n".join(self.study_reports)
        if self.analysis:
            text += tr('\n\n[تقرير الذكاء الاصطناعي السابق]:\n') + self.analysis
        if self.messages:
            text += tr('\n\n[المحادثة السابقة لهذا الفحص]:\n')
            text += "\n".join(f"{m.role} [{(m.slice_index or 0) + 1}]: {m.text}" for m in self.messages)
        return text

    def ask(self, service, model: str, notes: str, files: tuple[Attachment, ...], speak, request_context=None, slice_index=None) -> bool:
        """Runs one request. Returns True when it produced the first AI report, False for a chat reply.
        Raises ServiceError/ValueError with a safe message."""
        first = not self.analysis
        result = service.analyze(request_context if request_context is not None else self.context(), model, notes, files)
        audio = speak(result)
        if first:
            self.analysis = result
            self.ai_audio = audio
        else:
            self.messages.append(Message("user", notes.strip() or tr('سؤال حول التقرير'), [f.name for f in files], slice_index=slice_index))
            self.messages.append(Message("assistant", result, audio=audio, slice_index=slice_index))
        return first
