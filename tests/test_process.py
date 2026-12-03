import subprocess
import sys
import time
import psutil
import pytest
from ocr_app.process import run
from ocr_app.errors import ConversionError
from ocr_app.postprocess import suggest
from ocr_app.ir import Word


def test_dictionary_only_suggests():
    words = [Word('viêt', [0,0,1,1], 40), Word('Viêt', [0,0,1,1], 40), Word('việt', [0,0,1,1], 40), Word('viet2', [0,0,1,1], 40)]
    changes = suggest(words, {'việt'})
    assert len(changes) == 1 and changes[0]['suggestions'] == ['việt']
    assert words[0].text == 'viêt' and changes[0]['applied'] is False


def test_timeout_kills_child_tree(tmp_path):
    marker = tmp_path / 'child.pid'
    child_script = f"import os,time,pathlib; pathlib.Path({str(marker)!r}).write_text(str(os.getpid())); time.sleep(60)"
    parent_script = f"import subprocess,sys,time; subprocess.Popen([sys.executable,'-c',{child_script!r}]); time.sleep(60)"
    with pytest.raises(ConversionError) as error:
        run([sys.executable, '-c', parent_script], timeout=2)
    assert error.value.code == 'TIMEOUT' and marker.is_file()
    child_pid = int(marker.read_text())
    assert not psutil.pid_exists(child_pid)
