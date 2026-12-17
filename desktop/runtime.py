"""Packaged paths and private local state."""
import os
import sys
from pathlib import Path

_SAMPLE_DIRS = ('samples', 'sample', 'assets', 'data', '')
_SAMPLE_SUFFIXES = ('.dcm', '.zip')


def root() -> Path:
    return Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[1]))


def state_dir() -> Path:
    path = Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'DICOMReader'
    path.mkdir(parents=True, exist_ok=True)
    return path


def resolve_sample_path():
    """Path of the bundled clinical sample (DICOM or ZIP), or None when none is shipped.

    DICOM_SAMPLE_PATH overrides the search; otherwise the first .dcm/.zip file whose
    name contains "sample" is taken from samples/, sample/, assets/, data/ or the app root.
    """
    override = os.environ.get('DICOM_SAMPLE_PATH')
    if override:
        return override if os.path.isfile(override) else None
    base = root()
    for folder in _SAMPLE_DIRS:
        directory = base / folder if folder else base
        if not directory.is_dir():
            continue
        for item in sorted(directory.iterdir()):
            if (item.is_file() and item.suffix.lower() in _SAMPLE_SUFFIXES
                    and 'sample' in item.stem.lower()):
                return str(item)
    return None
