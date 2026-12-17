# -*- coding: utf-8 -*-
"""Synthetic DICOM files for tests (no real patient data)."""
import io

import numpy as np
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian, generate_uid


def _dataset(pixels, modality='CT', frames=None):
    meta = FileMetaDataset()
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    meta.MediaStorageSOPClassUID = CTImageStorage
    meta.MediaStorageSOPInstanceUID = generate_uid()

    ds = Dataset()
    ds.file_meta = meta
    ds.SOPClassUID = CTImageStorage
    ds.SOPInstanceUID = meta.MediaStorageSOPInstanceUID
    ds.Modality = modality
    ds.PatientName = 'Test^Patient'
    ds.PatientID = 'TEST-001'
    ds.PatientAge = '045Y'
    ds.PatientSex = 'M'
    ds.StudyDate = '20240101'
    ds.BodyPartExamined = 'CHEST'
    ds.SliceLocation = '12.5'
    ds.SliceThickness = '1.0'
    ds.RescaleSlope = 1
    ds.RescaleIntercept = -1024
    ds.SamplesPerPixel = 1
    ds.PhotometricInterpretation = 'MONOCHROME2'
    ds.BitsAllocated = 16
    ds.BitsStored = 16
    ds.HighBit = 15
    ds.PixelRepresentation = 0
    if frames:
        ds.NumberOfFrames = frames
    ds.Rows, ds.Columns = pixels.shape[-2:]
    ds.PixelData = pixels.astype(np.uint16).tobytes()

    buffer = io.BytesIO()
    ds.save_as(buffer, enforce_file_format=True)
    return buffer.getvalue()


def synthetic_dicom(size=64, modality='CT', seed=0):
    rng = np.random.default_rng(seed)
    return _dataset(rng.integers(900, 1100, (size, size)), modality)


def synthetic_multiframe_dicom(frames=3, size=64, modality='CT', seed=1):
    rng = np.random.default_rng(seed)
    return _dataset(rng.integers(0, 2000, (frames, size, size)), modality, frames=frames)
