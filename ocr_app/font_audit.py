"""Font candidates include inherited styles and theme mappings, not only direct runs."""
import re
import zipfile
import xml.etree.ElementTree as ET


def canonical_font(name):
    name = re.sub(r'^[A-Z]{6}\+', '', name)
    return re.sub(r'[^a-z0-9]', '', name.lower()).replace('regular','').replace('bold','').replace('italic','')


def source_fonts(source):
    names = set()
    with zipfile.ZipFile(source) as archive:
        for name in archive.namelist():
            if not name.endswith('.xml') or not any(token in name for token in ('word/', 'xl/styles', 'theme/')):
                continue
            for element in ET.fromstring(archive.read(name)).iter():
                tag = element.tag.split('}')[-1]
                if tag == 'rFonts':
                    names.update(value for key, value in element.attrib.items() if key.split('}')[-1] in ('ascii','hAnsi','eastAsia','cs') and value)
                elif tag in ('latin','ea','cs') and element.get('typeface'):
                    names.add(element.get('typeface'))
                elif tag == 'name' and name.startswith('xl/styles') and element.get('val'):
                    names.add(element.get('val'))
    return sorted(names)
