"""IR 1.0: normalized page pixels, top-left origin, 3x3 source -> page transform."""
import json
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

IDENTITY = [1., 0., 0., 0., 1., 0., 0., 0., 1.]


@dataclass
class Word:
    text: str
    bbox: list[float]
    confidence: float | None = None
    raw_text: str | None = None
    font: str | None = None
    size_pt: float | None = None
    flags: int | None = None
    baseline_px: float | None = None
    color: int | None = None
    normalized_text: str = field(init=False)

    def __post_init__(self):
        if self.raw_text is None:
            self.raw_text = self.text
        self.text = unicodedata.normalize("NFC", self.text)
        self.normalized_text = self.text


@dataclass
class Line:
    bbox: list[float]
    words: list[Word]
    confidence: float | None = None
    is_bold_guess: bool = False
    indent_px: float = 0
    text: str = field(init=False)
    height_px: float = field(init=False)

    def __post_init__(self):
        self.text = " ".join(w.text for w in self.words)
        self.height_px = self.bbox[3] - self.bbox[1]


@dataclass
class Cell:
    row: int
    col: int
    bbox: list[float]
    text: str = ""
    rowspan: int = 1
    colspan: int = 1
    confidence: float | None = None
    raw_text: str | None = None
    lines: list[Line] = field(default_factory=list)
    alignment: str | None = None
    vertical_alignment: str | None = None

    def __post_init__(self):
        if self.raw_text is None:
            self.raw_text = self.text
        self.text = unicodedata.normalize("NFC", self.text)


@dataclass
class Table:
    n_rows: int
    n_cols: int
    cells: list[Cell]
    column_widths: list[float]
    border_width_pt: float | None = None


@dataclass
class Block:
    type: Literal["text", "table", "image", "header", "footer"]
    bbox: list[float]
    reading_order: int = 0
    confidence: float | None = None
    lines: list[Line] = field(default_factory=list)
    table: Table | None = None
    asset: str | None = None
    source_kind: str = "ocr"
    heading_level: int | None = None


@dataclass
class Page:
    index: int
    width_px: float
    height_px: float
    dpi: int | None
    source_kind: str
    blocks: list[Block] = field(default_factory=list)
    rotation_deg: float = 0
    source_to_page_transform: list[float] = field(default_factory=lambda: IDENTITY.copy())
    routing_reason: str = ""
    warnings: list[str] = field(default_factory=list)
    status: str = "ok"
    error: str | None = None
    preprocessing_steps: list[str] = field(default_factory=list)
    failed_regions: list[dict] = field(default_factory=list)
    decoration_asset: str | None = None
    ocr_revisions: list[dict] = field(default_factory=list)


@dataclass
class Document:
    source: str
    task_id: str
    processing_config: dict
    tool_versions: dict
    pages: list[Page] = field(default_factory=list)
    schema_version: str = "1.0"
    coordinate_system: str = "normalized_page_pixels_top_left"
    normalization: str = "NFC; raw_text preserved; automatic correction disabled"
    confidence_definition: str = "Tesseract raw 0..100; arithmetic mean for lines/blocks; null for text_layer; not calibrated accuracy"
    warnings: list[str] = field(default_factory=list)
    changes: list[dict] = field(default_factory=list)

    def save(self, path: Path):
        self.validate()
        path.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")

    def validate(self):
        for page in self.pages:
            if not (page.width_px > 0 and page.height_px > 0):
                raise ValueError('IR page dimensions must be positive')
            if len(page.source_to_page_transform) != 9:
                raise ValueError('IR source-to-page transform must have 9 values')
            if sorted(b.reading_order for b in page.blocks) != list(range(len(page.blocks))):
                raise ValueError('IR reading order must be a permutation of block indexes')
            for block in page.blocks:
                if len(block.bbox) != 4:
                    raise ValueError('IR block bounding box must have 4 values')
                if block.type == "table":
                    table = block.table
                    if not table or not (table.n_rows > 0 and table.n_cols > 0):
                        raise ValueError('IR table must have positive row and column counts')
                    occupied = set()
                    for cell in table.cells:
                        if not (0 <= cell.row < table.n_rows and 0 <= cell.col < table.n_cols):
                            raise ValueError('IR table cell origin is outside the table')
                        if not (cell.rowspan > 0 and cell.row + cell.rowspan <= table.n_rows):
                            raise ValueError('IR table cell row span is invalid')
                        if not (cell.colspan > 0 and cell.col + cell.colspan <= table.n_cols):
                            raise ValueError('IR table cell column span is invalid')
                        for row in range(cell.row, cell.row + cell.rowspan):
                            for col in range(cell.col, cell.col + cell.colspan):
                                if (row, col) in occupied:
                                    raise ValueError('IR table cells overlap')
                                occupied.add((row, col))
                    if len(occupied) != table.n_rows * table.n_cols:
                        raise ValueError('IR table cells do not cover the entire table')


def union(boxes):
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]


def mean_conf(words):
    values = [w.confidence for w in words if w.confidence is not None]
    return sum(values) / len(values) if values else None
