"""Administrative extraction only: no system-wide Office installation changes."""
import subprocess
from pathlib import Path
root = Path(__file__).resolve().parents[1] / "tools"
command = f'msiexec.exe /a "{root / "LibreOffice.msi"}" /qn TARGETDIR="{root / "libreoffice"}" /L*v "{root / "extract.log"}"'
print(subprocess.run(command).returncode)
