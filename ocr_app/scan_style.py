"""Estimate scan typography from raster evidence, never from heading keywords.

These are visual estimates, not embedded font metadata. OCR raw text is retained.
"""
from statistics import median
import cv2
import numpy as np
from PIL import Image, ImageDraw
from .word_builder import font_measure
from .ir import union

STYLES = ((False, False), (True, False), (False, True), (True, True))


def style_scores(gray, word, family):
    x0,y0,x1,y1 = [int(round(v)) for v in word.bbox]
    h,w=gray.shape
    x0,x1=max(0,x0),min(w,x1); y0,y1=max(0,y0),min(h,y1)
    if x1<=x0 or y1<=y0 or len(word.text)>100:
        return []
    target=(gray[y0:y1,x0:x1]<180).astype(np.uint8)
    if not target.any():
        return []
    tolerance=max(1,round((y1-y0)/45))
    kernel=np.ones((2*tolerance+1,2*tolerance+1),np.uint8)
    dilated_target=cv2.dilate(target,kernel)
    result=[]
    for bold,italic in STYLES:
        font=font_measure(family,bold,italic)
        if font is None:return []
        box=font.getbbox(word.text)
        size=(x1-x0)/max(1,box[2]-box[0])*1000
        # Avoid pathological allocation from bad OCR boxes.
        if not 5<=size<=400:return []
        fitted=font.font_variant(size=max(5,round(size)))
        box=fitted.getbbox(word.text)
        canvas=Image.new('L',(max(1,box[2]-box[0]),max(1,box[3]-box[1])))
        ImageDraw.Draw(canvas).text((-box[0],-box[1]),word.text,font=fitted,fill=255)
        mask=(cv2.resize(np.array(canvas),(x1-x0,y1-y0))>100).astype(np.uint8)
        precision=float((mask*dilated_target).sum())/max(1,int(mask.sum()))
        recall=float((target*cv2.dilate(mask,kernel)).sum())/max(1,int(target.sum()))
        score=2*precision*recall/max(.001,precision+recall)
        result.append((score,size))
    return result


def segments(line):
    groups=[]
    for i,word in enumerate(line.words):
        if not groups or (i and (line.words[i-1].text.endswith(':') or
                word.bbox[0]-line.words[i-1].bbox[2] > line.height_px*.8)):
            groups.append([])
        groups[-1].append(word)
    return groups


def scan_lines(page):
    for block in page.blocks:
        if block.type=='table' and block.table:
            for cell in block.table.cells:
                yield from cell.lines
        else:
            yield from block.lines


def apply_scan_styles(image,page):
    gray=cv2.cvtColor(image,cv2.COLOR_RGB2GRAY)
    lines=list(scan_lines(page))
    words=[word for line in lines for word in line.words]
    useful=[word for word in words if sum(c.isalnum() for c in word.text)>=4]
    if not useful:return
    # Pick a common font family by comparing pixels, not by file name or text.
    sample=useful[::max(1,len(useful)//16)][:16]
    candidates=[]
    cache={}
    for family in ('Times New Roman','Arial','Calibri','Cambria'):
        scores=[]
        for word in sample:
            values=style_scores(gray,word,family)
            cache[(id(word),family)]=values
            if values:scores.append(max(s for s,_ in values))
        if scores:candidates.append((median(scores),family))
    if not candidates:return
    _,family=max(candidates)
    estimates=[];chosen=[]
    for line in lines:
        for group in segments(line):
            evidence=[]
            for word in group:
                if sum(c.isalnum() for c in word.text)<3:continue
                values=cache.get((id(word),family))
                if values is None:
                    values=style_scores(gray,word,family);cache[(id(word),family)]=values
                if values and max(v[0] for v in values)>=.65:evidence.append(values)
            if evidence:
                scores=[median(values[i][0] for values in evidence) for i in range(4)]
                selected=max(range(4),key=lambda i:scores[i])
                # Blur can make regular strokes marginally resemble bold. Require
                # a meaningful gain before inventing emphasis absent in metadata.
                if STYLES[selected][0] and scores[selected]-scores[selected-1]<.04:
                    selected-=1
                if STYLES[selected][1] and scores[selected]-scores[selected-2]<.04:
                    selected-=2
            else:selected=0
            chosen.append((line,group,selected))
            for word in group:
                values=cache.get((id(word),family),[])
                if values and values[selected][0]>=.85:
                    estimates.append(values[selected][1])
    if not estimates:return
    dpi=page.dpi or 300
    common=median(estimates)*72/dpi
    common=round(common*2)/2
    for line,group,selected in chosen:
        bold,italic=STYLES[selected]
        for word in group:
            word.font=family
            word.size_pt=common
            word.flags=(16 if bold else 0)|(2 if italic else 0)
    for line in lines:
        baselines=[]
        for word in line.words:
            font=font_measure(family,bool((word.flags or 0)&16),bool((word.flags or 0)&2))
            if font is not None and any(c.isalnum() for c in word.text):
                ink=font.getbbox(word.text,anchor='ls')
                baselines.append(word.bbox[1]-ink[1]*word.size_pt*dpi/72000)
        if baselines:
            baseline=median(baselines)
            for word in line.words:word.baseline_px=baseline
    for block in page.blocks:
        if block.type!='table' or not block.table:continue
        block.table.border_width_pt=.75
        for cell in block.table.cells:
            if not cell.lines:continue
            box=union([line.bbox for line in cell.lines]);x0,y0,x1,y1=cell.bbox
            # Geometric alignment survives even when a header has several lines.
            centered=abs((box[0]+box[2]-x0-x1)/2)<max(3,(x1-x0)*.1)
            cell.alignment='center' if centered else 'left'
            cell.vertical_alignment='center' if abs((box[1]+box[3]-y0-y1)/2)<(y1-y0)*.2 else 'top'
    page.warnings.append('Font, cỡ chữ, đậm/nghiêng và căn ô của bản scan được ước lượng từ ảnh; cần đối chiếu nguồn.')
