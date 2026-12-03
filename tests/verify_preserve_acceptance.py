"""Read-only acceptance audit of outputs produced in a separate review directory.

Run with project Python from repository root. Does not change runtime, locks or
the original DOCX. JSON distinguishes line placement from individual word boxes.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys
import zipfile

import pymupdf as fitz
from docx import Document
from ooxml_order import audit_order


def geometry(source, output):
    pages=[]
    for index,(before,after) in enumerate(zip(source,output)):
        reference=before.get_text('words');predicted=after.get_text('words')
        counts_before=Counter(w[4] for w in reference);counts_after=Counter(w[4] for w in predicted)
        buckets=defaultdict(list)
        for word in predicted:buckets[word[4]].append(word)
        deltas=[];line_deltas=[]
        seen_lines=set()
        for word in reference:
            candidates=buckets[word[4]]
            if not candidates:continue
            match=min(candidates,key=lambda w:abs(w[0]-word[0])+abs(w[1]-word[1]))
            candidates.remove(match)
            delta=(abs(match[0]-word[0]),abs(match[1]-word[1]))
            deltas.append(delta)
            if word[5:7] not in seen_lines:
                seen_lines.add(word[5:7]);line_deltas.append(delta)
        overlaps=[]
        for i,a in enumerate(predicted):
            for b in predicted[i+1:]:
                dx=min(a[2],b[2])-max(a[0],b[0])
                dy=min(a[3],b[3])-max(a[1],b[1])
                if dx>.1 and dy>.1:overlaps.append([a[4],b[4],dx,dy])
        pages.append({'page':index+1,'width_pt':after.rect.width,'height_pt':after.rect.height,
                      'source_words':len(reference),'output_words':len(predicted),
                      'missing_words':sum((counts_before-counts_after).values()),
                      'extra_words':sum((counts_after-counts_before).values()),
                      'max_word_dx_pt':max((d[0] for d in deltas),default=0),
                      'max_word_dy_pt':max((d[1] for d in deltas),default=0),
                      'max_line_start_dx_pt':max((d[0] for d in line_deltas),default=0),
                      'max_line_start_dy_pt':max((d[1] for d in line_deltas),default=0),
                      'overlap_pairs':overlaps})
    return {'source_pages':len(source),'output_pages':len(output),'pages':pages}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--review-dir',type=Path,required=True)
    parser.add_argument('--original-dir',type=Path,required=True)
    args=parser.parse_args();root=args.review_dir;original=args.original_dir
    with fitz.open(original/'source.pdf') as source:
        reports={}
        for mode,path in [('before',root/'before-render/result.pdf'),
                          ('after',root/'preserve/render/result.pdf'),
                          ('forced_calibri',root/'calibri/render/result.pdf')]:
            with fitz.open(path) as pdf:reports[mode]=geometry(source,pdf)
        expected=Counter(w[4] for page in source for w in page.get_text('words'))
    flow=Document(root/'flow/result.docx')
    actual=Counter(' '.join(p.text for p in flow.paragraphs).split())
    reports['flow']={'source_words':sum(expected.values()),'output_words':sum(actual.values()),
                     'missing_words':sum((expected-actual).values()),'extra_words':sum((actual-expected).values())}
    reports['ooxml']={'before':audit_order(original/'result.docx'),
                       'after':audit_order(root/'preserve/result.docx'),
                       'flow':audit_order(root/'flow/result.docx')}
    reports['docx_bytes']={'before':(original/'result.docx').stat().st_size,
                           'after':(root/'preserve/result.docx').stat().st_size}
    body_before=[p for p in reports['before']['pages'] if p['page']!=3]
    body_after=[p for p in reports['after']['pages'] if p['page']!=3]
    reports['body_bbox_max_pt']={name:{'dx':max(p['max_word_dx_pt'] for p in pages),
                                      'dy':max(p['max_word_dy_pt'] for p in pages)}
                                for name,pages in [('before',body_before),('after',body_after)]}
    with fitz.open(root/'before-render/result.pdf') as before,fitz.open(root/'preserve/render/result.pdf') as after:
        reports['word_geometry_identical_before_after']=all(a.get_text('words')==b.get_text('words') for a,b in zip(before,after)) and len(before)==len(after)
        # Bbox tops change with font ascenders; compare actual baseline origins too.
        reports['toc_baseline_max_delta_pt']=0
        with fitz.open(original/'source.pdf') as source:
            target=[s for b in after[2].get_text('dict')['blocks'] if b['type']==0 for l in b['lines'] for s in l['spans'] if s['text'].strip()]
            for block in source[2].get_text('dict')['blocks']:
                if block['type']!=0:continue
                for line in block['lines']:
                    spans=[s for s in line['spans'] if s['text'].strip()]
                    if not spans:continue
                    first=spans[0]
                    candidates=[s for s in target if first['text'].strip().startswith(s['text'].strip())]
                    if candidates:
                        match=min(candidates,key=lambda s:abs(s['origin'][0]-first['origin'][0])+abs(s['origin'][1]-first['origin'][1]))
                        reports['toc_baseline_max_delta_pt']=max(reports['toc_baseline_max_delta_pt'],abs(match['origin'][1]-first['origin'][1]))
    snapshot=json.loads((root/'protected-before.json').read_text(encoding='utf-8'))
    reports['protected_files_changed']=[path for path,digest in snapshot.items()
                                        if not Path(path).is_file() or hashlib.sha256(Path(path).read_bytes()).hexdigest()!=digest]
    reports['protected_file_count']=len(snapshot)
    reports['body_word_bbox_gate_passed']=all(v<=1 for v in reports['body_bbox_max_pt']['after'].values())
    (root/'acceptance.json').write_text(json.dumps(reports,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in reports.items() if k not in ('before','after','forced_calibri')},ensure_ascii=False,indent=2))
    return 0 if reports['body_word_bbox_gate_passed'] and not reports['protected_files_changed'] else 1


if __name__=='__main__':
    sys.exit(main())
