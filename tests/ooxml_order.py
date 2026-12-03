"""Independent ECMA-376 property-order audit; reads the ZIP, never a renderer.

This is a child-order check for these four property containers, not a full XSD
validator. Counts are offending child elements and offending containers.
"""
import zipfile
from lxml import etree

ORDER = {
    'pPr': 'pStyle keepNext keepLines pageBreakBefore framePr widowControl numPr suppressLineNumbers pBdr shd tabs suppressAutoHyphens kinsoku wordWrap overflowPunct topLinePunct autoSpaceDE autoSpaceDN bidi adjustRightInd snapToGrid spacing ind contextualSpacing mirrorIndents suppressOverlap jc textDirection textAlignment textboxTightWrap outlineLvl divId cnfStyle rPr sectPr pPrChange',
    'rPr': 'rStyle rFonts b bCs i iCs caps smallCaps strike dstrike outline shadow emboss imprint noProof snapToGrid vanish webHidden color spacing w kern position sz szCs highlight u effect bdr shd fitText vertAlign rtl cs em lang eastAsianLayout specVanish oMath rPrChange',
    'tblPr': 'tblStyle tblpPr tblOverlap bidiVisual tblStyleRowBandSize tblStyleColBandSize tblW jc tblCellSpacing tblInd tblBorders shd tblLayout tblCellMar tblLook tblCaption tblDescription tblPrChange',
    'sectPr': 'headerReference footerReference footnotePr endnotePr type pgSz pgMar paperSrc pgBorders lnNumType pgNumType cols formProt vAlign noEndnote titlePg textDirection bidi rtlGutter docGrid printerSettings sectPrChange',
}
NS = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}


def audit_order(path):
    with zipfile.ZipFile(path) as archive:
        root = etree.fromstring(archive.read('word/document.xml'))
    result = {}
    for name, sequence in ORDER.items():
        ranks = {tag: i for i, tag in enumerate(sequence.split())}
        bad_children = bad_containers = 0
        unknown = []
        for parent in root.xpath(f'//w:{name}', namespaces=NS):
            highest = -1
            bad = 0
            for child in parent:
                tag = etree.QName(child).localname
                if etree.QName(child).namespace != NS['w'] or tag not in ranks:
                    unknown.append(tag)
                    continue
                rank = ranks[tag]
                if rank < highest:
                    bad += 1
                highest = max(highest, rank)
            bad_children += bad
            bad_containers += bool(bad)
        result[name] = {'out_of_order_children': bad_children,
                        'bad_containers': bad_containers, 'unknown_children': unknown}
    return result
