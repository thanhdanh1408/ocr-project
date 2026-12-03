"""One-factor tuning only, first page of 3 tune sources; never final labels."""
import hashlib
import json
import os
import sys
import time
import urllib.request
from dataclasses import asdict
from pathlib import Path
import numpy as np
import pymupdf as fitz
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ocr_app.config import ROOT, Settings, tessdata
from ocr_app.ocr import image_page
from ocr_app.metrics import document_text, text_metrics


if __name__ == '__main__':
    directory = ROOT / 'artifacts/probes'; directory.mkdir(parents=True, exist_ok=True)
    original_data = tessdata()
    data_sets = {'bundled-conda-forge': original_data}
    downloads = []
    for model in ('tessdata_fast', 'tessdata_best', 'tessdata'):
        target = ROOT / 'tools' / model; target.mkdir(exist_ok=True)
        try:
            for language in ('vie', 'eng', 'osd'):
                path = target / (language + '.traineddata')
                url = f'https://raw.githubusercontent.com/tesseract-ocr/{model}/main/{language}.traineddata'
                if not path.exists(): urllib.request.urlretrieve(url, path)
                downloads.append({'model':model, 'language':language, 'url':url, 'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
            data_sets[model] = str(target)
        except Exception as error:
            downloads.append({'model':model, 'error':str(error)})
    configs = [{'name':'baseline','dpi':300,'psm':3,'dataset':'bundled-conda-forge'},
               {'name':'dpi200','dpi':200,'psm':3,'dataset':'bundled-conda-forge'},
               {'name':'dpi400','dpi':400,'psm':3,'dataset':'bundled-conda-forge'},
               {'name':'psm4','dpi':300,'psm':4,'dataset':'bundled-conda-forge'},
               {'name':'psm6','dpi':300,'psm':6,'dataset':'bundled-conda-forge'}]
    configs += [{'name':model,'dpi':300,'psm':3,'dataset':model} for model in data_sets if model != 'bundled-conda-forge']
    records = []
    for config in configs:
        os.environ['TESSDATA_PREFIX'] = data_sets[config['dataset']]
        for source in ('clean-1', 'degraded-1', 'tables-1'):
            out = directory / (config['name'] + '-' + source); out.mkdir(exist_ok=True)
            expected = json.loads((ROOT / 'samples' / (source + '.truth.json')).read_text(encoding='utf-8'))[0]['text']
            with fitz.open(ROOT / 'samples' / (source + '.pdf')) as pdf:
                pix = pdf[0].get_pixmap(dpi=config['dpi'], alpha=False, colorspace=fitz.csRGB)
                image = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, 3).copy()
            started = time.perf_counter()
            try:
                page = image_page(image, 0, config['dpi'], out, Settings(), {'psm':config['psm'], 'orientation':False})
                predicted = document_text({'pages':[asdict(page)]})[0]
                result = {'config':config, 'source':source, 'metrics':text_metrics(expected,predicted), 'seconds':time.perf_counter()-started}
            except Exception as error:
                result = {'config':config,'source':source,'error':str(error)}
            records.append(result)
            print(config['name'],source, result.get('metrics',{}).get('cer',{}).get('rate',result.get('error')),flush=True)
            (directory / 'probes.json').write_text(json.dumps({'records':records,'downloads':downloads},ensure_ascii=False,indent=2),encoding='utf-8')
