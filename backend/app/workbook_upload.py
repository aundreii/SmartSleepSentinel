import base64
import binascii
import csv
import io
import zipfile
from openpyxl import load_workbook

def workbook_csv(encoded, user_id=None):
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        raise ValueError('Invalid Excel upload. Choose an .xlsx workbook.')
    if len(raw) > 10_000_000:
        raise ValueError('Choose an Excel workbook no larger than 10 MB.')
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            if sum(item.file_size for item in archive.infolist()) > 100_000_000:
                raise ValueError('This workbook is too large when expanded.')
        book = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except ValueError:
        raise
    except Exception:
        raise ValueError('Could not read this Excel file. Choose a valid .xlsx workbook.')
    try:
        if 'Model_Ready_Features' not in book.sheetnames:
            raise ValueError('The workbook needs a Model_Ready_Features sheet for prediction.')
        iterator = book['Model_Ready_Features'].iter_rows(values_only=True)
        header = list(next(iterator, ()))
        while header and header[-1] is None:
            header.pop()
        if not header or any(not isinstance(h,str) or not h.strip() for h in header) or len(set(header)) != len(header):
            raise ValueError('Model_Ready_Features needs unique, non-empty column names.')
        records = []
        for row in iterator:
            if not any(value is not None for value in row):
                continue
            record = dict(zip(header,row))
            if user_id is not None and str(record.get('user_id')) != str(user_id):
                continue
            if user_id is None and record.get('user_id') is not None:
                raise ValueError('Select the user whose workbook records you want to analyze.')
            if user_id is not None and record.get('input_provenance_json'):
                raise ValueError('Rebuild diary-derived model rows from connected records.')
            records.append(record)
            if len(records) > 5000:
                raise ValueError('Use up to 5,000 model-ready rows per analysis.')
        if not records:
            raise ValueError('This workbook stores your inputs, but Model_Ready_Features has no rows for this selection. Baseline profiles, ESS/ISI and sleep logs are saved separately and cannot yet supply all 31 trained model inputs automatically.')
        output = io.StringIO(newline='')
        writer = csv.DictWriter(output, fieldnames=header)
        writer.writeheader()
        writer.writerows(records)
        return output.getvalue()
    finally:
        book.close()
