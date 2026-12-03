from pathlib import Path
import json
import pymupdf as fitz
from .config import soffice
from .errors import ConversionError
from .process import run
from .font_audit import source_fonts, canonical_font


def convert_office(source, output_dir, directory, settings, extension="pdf"):
    exe = soffice()
    if not exe:
        raise ConversionError("MISSING_ENGINE", "Chưa tìm thấy LibreOffice; chạy check_env.py để kiểm tra.")
    output_dir.mkdir(parents=True, exist_ok=True)
    profile = directory / ("lo-profile-" + extension)
    user = profile / "user"
    user.mkdir(parents=True, exist_ok=True)
    # Official LibreOffice /org.openoffice.Office.Common/Security/Scripting property.
    # Level 3 (very high): only trusted file locations, empty fresh profile, plus package rejection.
    (user / "registrymodifications.xcu").write_text('''<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry">
<item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop></item>
<item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="DisableMacrosExecution" oor:op="fuse"><value>true</value></prop></item>
<item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="DisableActiveContent" oor:op="fuse"><value>true</value></prop></item>
<item oor:path="/org.openoffice.Office.Calc/Content/Update"><prop oor:name="Link" oor:op="fuse"><value>0</value></prop></item>
</oor:items>''', encoding="utf-8")
    args = [exe, "-env:UserInstallation=" + profile.resolve().as_uri(), "--headless", "--norestore", "--nodefault", "--nofirststartwizard", "--convert-to", extension, "--outdir", output_dir, source]
    out, err = run(args, settings.process_timeout)
    with (directory / "office.log").open("a", encoding="utf-8") as log:
        log.write(out + err + "\n")
    result = output_dir / (source.stem + "." + extension)
    if not result.is_file() or not result.stat().st_size:
        raise ConversionError("RENDER_FAILED", "Bộ văn phòng không tạo được kết quả; kiểm tra file và font.")
    if extension == "pdf":
        try:
            with fitz.open(result) as pdf:
                if not len(pdf):
                    raise ValueError("No pages")
                metadata = {"pages": len(pdf), "fonts": sorted({f[3] for p in pdf for f in p.get_fonts()}), "renderer": "LibreOffice"}
                metadata["source_font_candidates"] = source_fonts(source)
                metadata["source_fonts_not_observed_in_pdf"] = [name for name in metadata["source_font_candidates"] if canonical_font(name) not in {canonical_font(font) for font in metadata["fonts"]}]
                metadata["font_audit_note"] = "Includes direct, inherited-style and theme candidates; unused styles may not appear. Name differences are review signals, not proof of substitution."
            (directory / "render.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as error:
            raise ConversionError("RENDER_FAILED", "PDF kết xuất không mở được.") from error
    return result
