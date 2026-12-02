import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import io
import time
import numpy as np
from pydicom.dataset import FileDataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian, SecondaryCaptureImageStorage, generate_uid

def synthetic_dicom(name='smoke.dcm', rows=16, cols=16):
    metadata = FileMetaDataset()
    metadata.TransferSyntaxUID = ExplicitVRLittleEndian
    metadata.MediaStorageSOPClassUID = SecondaryCaptureImageStorage
    metadata.MediaStorageSOPInstanceUID = generate_uid()
    ds = FileDataset(name, {}, file_meta=metadata, preamble=b'\0' * 128)
    ds.Rows, ds.Columns = rows, cols
    ds.SamplesPerPixel = 1
    ds.PhotometricInterpretation = 'MONOCHROME2'
    ds.BitsAllocated = ds.BitsStored = 16
    ds.HighBit = 15
    ds.PixelRepresentation = 0
    ds.Modality = 'CT'
    ds.BodyPartExamined = 'CHEST'
    ds.PixelData = np.arange(rows * cols, dtype=np.uint16).reshape(rows, cols).tobytes()
    out = io.BytesIO()
    ds.save_as(out, enforce_file_format=True)
    return out.getvalue()


def wait_until(predicate, timeout=120):
    """Process Qt events until predicate() is true (background tasks deliver results via the event loop)."""
    from PySide6.QtCore import QCoreApplication, QThreadPool
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        QCoreApplication.processEvents()
        if predicate():
            return
        QThreadPool.globalInstance().waitForDone(20)
    raise TimeoutError('Timed out waiting for the desktop window.')


def synthetic_multiframe_dicom(name='multiframe.dcm', frames=3, rows=16, cols=16):
    import io
    import numpy as np
    from pydicom.dataset import FileDataset, FileMetaDataset
    from pydicom.uid import ExplicitVRLittleEndian, SecondaryCaptureImageStorage, generate_uid

    metadata = FileMetaDataset()
    metadata.TransferSyntaxUID = ExplicitVRLittleEndian
    metadata.MediaStorageSOPClassUID = SecondaryCaptureImageStorage
    metadata.MediaStorageSOPInstanceUID = generate_uid()
    ds = FileDataset(name, {}, file_meta=metadata, preamble=b'\0' * 128)
    ds.Rows, ds.Columns = rows, cols
    ds.NumberOfFrames = frames
    ds.SamplesPerPixel = 1
    ds.PhotometricInterpretation = 'MONOCHROME2'
    ds.BitsAllocated = ds.BitsStored = 16
    ds.HighBit = 15
    ds.PixelRepresentation = 0
    ds.Modality = 'CT'
    ds.BodyPartExamined = 'CHEST'
    pixels = np.stack([np.arange(rows * cols, dtype=np.uint16).reshape(rows, cols) + i * 100 for i in range(frames)])
    ds.PixelData = pixels.tobytes()
    out = io.BytesIO()
    ds.save_as(out, enforce_file_format=True)
    return out.getvalue()


def qt_app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])
