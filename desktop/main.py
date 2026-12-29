from __future__ import annotations

import base64
import json
import tempfile
from copy import deepcopy
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

from PySide6.QtCore import QMimeData, QPoint, QRect, QRectF, QSize, Qt, Signal, QUrl
from PySide6.QtGui import (
    QAction,
    QColor,
    QDragEnterEvent,
    QDropEvent,
    QDesktopServices,
    QFont,
    QImage,
    QImageReader,
    QKeySequence,
    QMouseEvent,
    QPainter,
    QPen,
    QPixmap,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFontComboBox,
    QFormLayout,
    QGroupBox,
    QInputDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
    QPlainTextEdit,
)


APP_NAME = "科研图片排版器"
PROJECT_SUFFIX = ".sfig"
IMAGE_FILTER = "图片 (*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp)"
SLOT_MIME_TYPE = "application/x-research-figure-maker-slot"
UNDO_LIMIT = 100


def portable_project(snapshot: dict) -> dict:
    """Embed original image bytes once, without copying local directory names."""
    result = deepcopy(snapshot)
    assets = result["embedded_images"] = {}
    keys = {}
    for slot in result["slots"]:
        for field_name in ("path", "nested_path"):
            path = slot[field_name]
            if not path:
                continue
            if path not in keys:
                source = Path(path)
                if not QImageReader(path).canRead():
                    raise ValueError(f"无法读取图片：{source.name}")
                key = f"assets/{len(keys)+1:04d}-{source.name}"
                assets[key] = base64.b64encode(source.read_bytes()).decode("ascii")
                keys[path] = key
            slot[field_name] = keys[path]
    return result


def read_project(path: Path, scratch: str):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("工程应为 JSON 对象")
    for field_name in ("rows", "columns"):
        value = data.get(field_name, 1)
        if type(value) is not int or not 1 <= value <= 20:
            raise ValueError("行列数应在 1 和 20 之间")
    assets = data.pop("embedded_images", None)
    if assets is not None:
        if not isinstance(assets, dict):
            raise ValueError("图片数据格式错误")
        # Never interpret a supplied filename as an extraction path.
        directory = Path(tempfile.mkdtemp(dir=scratch))
        extracted = {}
        for slot in data["slots"]:
            for field_name in ("path", "nested_path"):
                key = slot.get(field_name)
                if not key:
                    continue
                if key not in extracted:
                    raw = base64.b64decode(assets[key], validate=True)
                    image = QImage.fromData(raw)
                    if image.isNull():
                        raise ValueError("内嵌图片无法解码")
                    extension = Path(key).suffix.lower()
                    if extension not in {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".tif", ".gif"}:
                        extension = ".img"
                    target = directory / f"{len(extracted)+1:04d}{extension}"
                    target.write_bytes(raw)
                    extracted[key] = str(target)
                slot[field_name] = extracted[key]
    return FigureDocument.from_dict(data), assets is not None


def write_project(path: Path, snapshot: dict, portable: bool):
    data = portable_project(snapshot) if portable else snapshot
    handle = tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="utf-8")
    temp = Path(handle.name)
    try:
        with handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


@dataclass
class ImageSlot:
    path: str = ""
    zoom: float = 1.0
    offset_x: float = 0.0
    offset_y: float = 0.0
    magnifier_enabled: bool = False
    magnifier_x: float = 0.4
    magnifier_y: float = 0.4
    magnifier_width: float = 0.15
    magnifier_height: float = 0.15
    magnifier_size: float = 0.38
    magnifier_position: str = "top_right"
    nested_enabled: bool = False
    nested_path: str = ""
    nested_position: str = "right"
    nested_ratio: float = 0.30
    nested_gap: int = 6
    nested_zoom: float = 1.0
    nested_offset_x: float = 0.0
    nested_offset_y: float = 0.0
    nested_border: bool = True


@dataclass
class FigureDocument:
    rows: int = 5
    columns: int = 2
    row_labels: list[str] = field(
        default_factory=lambda: [f"Row {index}" for index in range(1, 6)]
    )
    column_labels: list[str] = field(
        default_factory=lambda: [f"Column {index}" for index in range(1, 3)]
    )
    slots: list[ImageSlot] = field(default_factory=lambda: [ImageSlot() for _ in range(10)])
    cell_width: int = 340
    cell_height: int = 255
    row_label_width: int = 210
    top_margin: int = 28
    right_margin: int = 28
    bottom_label_height: int = 74
    column_label_position: str = "top"
    horizontal_gap: int = 0
    vertical_gap: int = 0
    font_family: str = "Times New Roman"
    font_size: int = 22
    chinese_font_family: str = "Microsoft YaHei"
    english_font_family: str = "Times New Roman"
    row_font_size: int = 22
    row_font_bold: bool = False
    row_font_italic: bool = False
    column_font_size: int = 22
    column_font_bold: bool = False
    column_font_italic: bool = False
    text_color: str = "#111111"
    background_color: str = "#ffffff"
    fit_mode: str = "cover"
    show_cell_outline: bool = False

    def normalize(self) -> None:
        self.rows = max(1, int(self.rows))
        self.columns = max(1, int(self.columns))
        needed = self.rows * self.columns
        while len(self.row_labels) < self.rows:
            self.row_labels.append(f"Row {len(self.row_labels) + 1}")
        while len(self.column_labels) < self.columns:
            self.column_labels.append(f"Column {len(self.column_labels) + 1}")
        self.row_labels = self.row_labels[: self.rows]
        self.column_labels = self.column_labels[: self.columns]
        if any(self.row_labels) and self.row_label_width < 56:
            self.row_label_width = 180
        converted: list[ImageSlot] = []
        for item in self.slots[:needed]:
            converted.append(item if isinstance(item, ImageSlot) else ImageSlot(**item))
        converted.extend(ImageSlot() for _ in range(needed - len(converted)))
        self.slots = converted

    @property
    def canvas_width(self) -> int:
        return (
            self.row_label_width
            + self.columns * self.cell_width
            + (self.columns - 1) * self.horizontal_gap
            + self.right_margin
        )

    @property
    def canvas_height(self) -> int:
        return (
            self.top_margin
            + self.rows * self.cell_height
            + (self.rows - 1) * self.vertical_gap
            + self.bottom_label_height
        )

    def to_dict(self) -> dict:
        return asdict(self)

    def resize_grid(self, rows: int, columns: int) -> None:
        """Keep each existing image at its row/column when dimensions change."""
        old_columns, old_rows, old_slots = self.columns, self.rows, self.slots
        slots = [ImageSlot() for _ in range(rows * columns)]
        for row in range(min(rows, old_rows)):
            for column in range(min(columns, old_columns)):
                slots[row * columns + column] = old_slots[row * old_columns + column]
        self.rows, self.columns, self.slots = rows, columns, slots
        self.row_labels = (self.row_labels + [""] * rows)[:rows]
        self.column_labels = (self.column_labels + [""] * columns)[:columns]

    def insert_grid(self, axis: str, position: int) -> None:
        """Insert an empty row/column and move complete slots with their settings."""
        limit = self.rows if axis == "row" else self.columns
        if axis not in ("row", "column") or not 0 <= position <= limit:
            raise ValueError("Invalid insertion position")
        old_rows, old_columns, old_slots = self.rows, self.columns, self.slots
        self.rows += axis == "row"
        self.columns += axis == "column"
        self.slots = [ImageSlot() for _ in range(self.rows * self.columns)]
        for row in range(old_rows):
            for column in range(old_columns):
                new_row = row + (axis == "row" and row >= position)
                new_column = column + (axis == "column" and column >= position)
                self.slots[new_row * self.columns + new_column] = old_slots[row * old_columns + column]
        (self.row_labels if axis == "row" else self.column_labels).insert(position, "")

    @classmethod
    def from_dict(cls, data: dict) -> "FigureDocument":
        allowed = cls.__dataclass_fields__.keys()
        doc = cls(**{key: value for key, value in data.items() if key in allowed})
        # Older projects placed column titles below the images.
        if "column_label_position" not in data:
            doc.column_label_position = "bottom"
        doc.normalize()
        return doc


class FigureCanvas(QWidget):
    selection_changed = Signal(int)
    document_changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.document = FigureDocument()
        self.selected_index = -1
        self._pixmap_cache: dict[str, QPixmap] = {}
        self._drag_start: QPoint | None = None
        self._drag_origin = (0.0, 0.0)
        self.magnifier_mode = False
        self.magnifier_scope = "current"
        self._magnifier_start: QPoint | None = None
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.refresh_size()

    def set_document(self, document: FigureDocument) -> None:
        self.document = document
        self.document.normalize()
        self.selected_index = -1
        self._drag_start = None
        self._magnifier_start = None
        self.magnifier_mode = False
        self.unsetCursor()
        self._pixmap_cache.clear()
        self.refresh_size()
        self.selection_changed.emit(-1)
        self.update()

    def refresh_size(self) -> None:
        self.setFixedSize(self.document.canvas_width, self.document.canvas_height)
        self.updateGeometry()
        self.update()

    def cell_rect(self, index: int) -> QRectF:
        row, column = divmod(index, self.document.columns)
        x = self.document.row_label_width + column * (
            self.document.cell_width + self.document.horizontal_gap
        )
        y = self.document.top_margin + row * (
            self.document.cell_height + self.document.vertical_gap
        )
        if self.document.column_label_position == "top":
            y += self.document.bottom_label_height
        return QRectF(x, y, self.document.cell_width, self.document.cell_height)

    def cell_at(self, point: QPoint) -> int:
        for index in range(len(self.document.slots)):
            if self.cell_rect(index).contains(point):
                return index
        return -1

    def _load_pixmap(self, path: str) -> QPixmap:
        if path not in self._pixmap_cache:
            self._pixmap_cache[path] = QPixmap(path)
        return self._pixmap_cache[path]

    @staticmethod
    def contains_chinese(text: str) -> bool:
        return any(
            "\u3400" <= char <= "\u4dbf"
            or "\u4e00" <= char <= "\u9fff"
            or "\uf900" <= char <= "\ufaff"
            for char in text
        )

    def create_text_font(
        self,
        text: str,
        font_size: int,
        bold: bool = False,
        italic: bool = False,
    ) -> QFont:
        family = (
            self.document.chinese_font_family
            if self.contains_chinese(text)
            else self.document.english_font_family
        )
        font = QFont(family, font_size)
        font.setBold(bold)
        font.setItalic(italic)
        return font

    def _image_mapping(
        self, rect: QRectF, pixmap: QPixmap, slot: ImageSlot
    ) -> tuple[QRectF, QRectF]:
        source = QRectF(pixmap.rect())
        if self.document.fit_mode == "stretch":
            return rect, source

        src_ratio = source.width() / source.height()
        dst_ratio = rect.width() / rect.height()
        if self.document.fit_mode == "contain":
            if src_ratio > dst_ratio:
                width = rect.width()
                height = width / src_ratio
            else:
                height = rect.height()
                width = height * src_ratio
            target = QRectF(
                rect.center().x() - width / 2,
                rect.center().y() - height / 2,
                width,
                height,
            )
            return target, source

        # cover: crop the source while keeping the cell geometry unchanged.
        zoom = max(1.0, slot.zoom)
        if src_ratio > dst_ratio:
            crop_height = source.height() / zoom
            crop_width = crop_height * dst_ratio
        else:
            crop_width = source.width() / zoom
            crop_height = crop_width / dst_ratio
        center_x = source.center().x() + slot.offset_x * max(0.0, source.width() - crop_width) / 2
        center_y = source.center().y() + slot.offset_y * max(0.0, source.height() - crop_height) / 2
        left = min(max(0.0, center_x - crop_width / 2), source.width() - crop_width)
        top = min(max(0.0, center_y - crop_height / 2), source.height() - crop_height)
        cropped = QRectF(left, top, crop_width, crop_height)
        return rect, cropped

    @staticmethod
    def _zoomed_cover_mapping(
        rect: QRectF, pixmap: QPixmap, zoom: float, offset_x: float, offset_y: float
    ) -> tuple[QRectF, QRectF]:
        source = QRectF(pixmap.rect())
        src_ratio = source.width() / source.height()
        dst_ratio = rect.width() / rect.height()
        zoom = max(1.0, zoom)
        if src_ratio > dst_ratio:
            crop_height = source.height() / zoom
            crop_width = crop_height * dst_ratio
        else:
            crop_width = source.width() / zoom
            crop_height = crop_width / dst_ratio
        center_x = source.center().x() + offset_x * max(0.0, source.width() - crop_width) / 2
        center_y = source.center().y() + offset_y * max(0.0, source.height() - crop_height) / 2
        left = min(max(0.0, center_x - crop_width / 2), source.width() - crop_width)
        top = min(max(0.0, center_y - crop_height / 2), source.height() - crop_height)
        return rect, QRectF(left, top, crop_width, crop_height)

    def _draw_slot_image(self, painter: QPainter, rect: QRectF, slot: ImageSlot) -> None:
        pixmap = self._load_pixmap(slot.path)
        if pixmap.isNull():
            self._draw_placeholder(painter, rect, "图片无法读取")
            return
        main_rect, nested_rect = self._nested_rects(rect, slot)
        target, source = self._image_mapping(main_rect, pixmap, slot)
        painter.save()
        painter.setClipRect(main_rect)
        painter.drawPixmap(target, pixmap, source)
        painter.restore()
        if nested_rect is not None:
            nested_pixmap = self._load_pixmap(slot.nested_path)
            if nested_pixmap.isNull():
                self._draw_placeholder(painter, nested_rect, "子图无法读取")
            else:
                nested_target, nested_source = self._zoomed_cover_mapping(
                    nested_rect, nested_pixmap, slot.nested_zoom,
                    slot.nested_offset_x, slot.nested_offset_y,
                )
                painter.save()
                painter.setClipRect(nested_rect)
                painter.drawPixmap(nested_target, nested_pixmap, nested_source)
                painter.restore()
                if slot.nested_border:
                    painter.save()
                    painter.setPen(QPen(QColor("#30343b"), 1.5))
                    painter.drawRect(nested_rect.adjusted(0.75, 0.75, -0.75, -0.75))
                    painter.restore()
        if slot.magnifier_enabled:
            self._draw_magnifier(painter, main_rect, pixmap, target, source, slot)

    def _nested_rects(self, rect: QRectF, slot: ImageSlot) -> tuple[QRectF, QRectF | None]:
        if not slot.nested_enabled or not slot.nested_path:
            return QRectF(rect), None
        ratio = max(0.15, min(0.70, slot.nested_ratio))
        gap = max(0.0, float(slot.nested_gap))
        position = slot.nested_position
        if position in ("top_left", "top_right", "bottom_left", "bottom_right"):
            nested_width = max(2.0, (rect.width() - 2 * gap) * ratio)
            nested_height = max(2.0, (rect.height() - 2 * gap) * ratio)
            x = rect.left() + gap if "left" in position else rect.right() - gap - nested_width
            y = rect.top() + gap if "top" in position else rect.bottom() - gap - nested_height
            return QRectF(rect), QRectF(x, y, nested_width, nested_height)
        if position in ("left", "right"):
            available = max(2.0, rect.width() - gap)
            nested_width = available * ratio
            main_width = available - nested_width
            if position == "left":
                nested = QRectF(rect.left(), rect.top(), nested_width, rect.height())
                main = QRectF(nested.right() + gap, rect.top(), main_width, rect.height())
            else:
                main = QRectF(rect.left(), rect.top(), main_width, rect.height())
                nested = QRectF(main.right() + gap, rect.top(), nested_width, rect.height())
        else:
            available = max(2.0, rect.height() - gap)
            nested_height = available * ratio
            main_height = available - nested_height
            if position == "top":
                nested = QRectF(rect.left(), rect.top(), rect.width(), nested_height)
                main = QRectF(rect.left(), nested.bottom() + gap, rect.width(), main_height)
            else:
                main = QRectF(rect.left(), rect.top(), rect.width(), main_height)
                nested = QRectF(rect.left(), main.bottom() + gap, rect.width(), nested_height)
        return main, nested

    def _draw_magnifier(
        self,
        painter: QPainter,
        cell: QRectF,
        pixmap: QPixmap,
        image_target: QRectF,
        image_source: QRectF,
        slot: ImageSlot,
    ) -> None:
        selection = QRectF(
            cell.left() + slot.magnifier_x * cell.width(),
            cell.top() + slot.magnifier_y * cell.height(),
            slot.magnifier_width * cell.width(),
            slot.magnifier_height * cell.height(),
        ).intersected(image_target)
        if selection.width() < 2 or selection.height() < 2:
            return

        rel_left = (selection.left() - image_target.left()) / image_target.width()
        rel_top = (selection.top() - image_target.top()) / image_target.height()
        rel_width = selection.width() / image_target.width()
        rel_height = selection.height() / image_target.height()
        detail_source = QRectF(
            image_source.left() + rel_left * image_source.width(),
            image_source.top() + rel_top * image_source.height(),
            rel_width * image_source.width(),
            rel_height * image_source.height(),
        ).intersected(QRectF(pixmap.rect()))

        inset_width = max(36.0, cell.width() * slot.magnifier_size)
        inset_height = inset_width * selection.height() / selection.width()
        max_height = cell.height() * 0.48
        if inset_height > max_height:
            inset_height = max_height
            inset_width = inset_height * selection.width() / selection.height()
        pad = max(6.0, min(cell.width(), cell.height()) * 0.025)
        positions = {
            "top_left": (cell.left() + pad, cell.top() + pad),
            "top_right": (cell.right() - inset_width - pad, cell.top() + pad),
            "bottom_left": (cell.left() + pad, cell.bottom() - inset_height - pad),
            "bottom_right": (cell.right() - inset_width - pad, cell.bottom() - inset_height - pad),
        }
        inset_x, inset_y = positions.get(slot.magnifier_position, positions["top_right"])
        inset = QRectF(inset_x, inset_y, inset_width, inset_height)

        pen_width = max(2.0, min(cell.width(), cell.height()) / 120.0)
        painter.save()
        painter.setPen(QPen(QColor("#ff3b30"), pen_width))
        painter.drawRect(selection)
        painter.fillRect(inset.adjusted(-pen_width, -pen_width, pen_width, pen_width), QColor("#ffffff"))
        painter.drawPixmap(inset, pixmap, detail_source)
        painter.drawRect(inset)
        painter.drawLine(selection.topRight(), inset.bottomLeft())
        painter.drawLine(selection.bottomRight(), inset.bottomLeft())
        painter.restore()

    def _scope_indices(self, scope: str | None = None) -> list[int]:
        """Return slot indices covered by the requested magnifier scope."""
        if self.selected_index < 0:
            return []
        scope = scope or self.magnifier_scope
        row, column = divmod(self.selected_index, self.document.columns)
        if scope == "row":
            return [row * self.document.columns + col for col in range(self.document.columns)]
        if scope == "column":
            return [r * self.document.columns + column for r in range(self.document.rows)]
        if scope == "all":
            return list(range(len(self.document.slots)))
        return [self.selected_index]

    def start_magnifier_selection(self, scope: str = "current") -> bool:
        if self.selected_index < 0 or not self.document.slots[self.selected_index].path:
            return False
        self.magnifier_scope = scope
        self.magnifier_mode = True
        self._magnifier_start = None
        self.setCursor(Qt.CrossCursor)
        return True

    def remove_magnifier(self, scope: str = "current") -> None:
        if self.selected_index >= 0:
            for index in self._scope_indices(scope):
                self.document.slots[index].magnifier_enabled = False
            self.document_changed.emit()
            self.selection_changed.emit(self.selected_index)
            self.update()

    def _draw_placeholder(self, painter: QPainter, rect: QRectF, text: str = "双击或拖入图片") -> None:
        painter.fillRect(rect, QColor("#f4f6f8"))
        painter.setPen(QPen(QColor("#c4cad0"), 2, Qt.DashLine))
        painter.drawRect(rect.adjusted(1, 1, -1, -1))
        painter.setPen(QColor("#7a828a"))
        painter.setFont(QFont(self.document.font_family, max(10, self.document.font_size - 5)))
        painter.drawText(rect, Qt.AlignCenter | Qt.TextWordWrap, text)

    def render_document(self, painter: QPainter, include_selection: bool = True) -> None:
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        painter.fillRect(self.rect(), QColor(self.document.background_color))
        painter.setPen(QColor(self.document.text_color))

        for index, slot in enumerate(self.document.slots):
            rect = self.cell_rect(index)
            painter.save()
            painter.setClipRect(rect)
            if slot.path:
                self._draw_slot_image(painter, rect, slot)
            else:
                self._draw_placeholder(painter, rect)
            painter.restore()

            if self.document.show_cell_outline:
                painter.setPen(QPen(QColor("#8b949e"), 1))
                painter.drawRect(rect.adjusted(0, 0, -1, -1))
            if include_selection and index == self.selected_index:
                painter.setPen(QPen(QColor("#1677ff"), 3))
                painter.drawRect(rect.adjusted(2, 2, -2, -2))

        painter.setPen(QColor(self.document.text_color))
        for row, label in enumerate(self.document.row_labels):
            cell = self.cell_rect(row * self.document.columns)
            label_rect = QRectF(12, cell.top(), self.document.row_label_width - 28, cell.height())
            painter.setFont(
                self.create_text_font(
                    label,
                    self.document.row_font_size,
                    self.document.row_font_bold,
                    self.document.row_font_italic,
                )
            )
            painter.drawText(label_rect, Qt.AlignVCenter | Qt.AlignRight | Qt.TextWordWrap, label)

        last_row_bottom = self.cell_rect((self.document.rows - 1) * self.document.columns).bottom()
        for column, label in enumerate(self.document.column_labels):
            cell = self.cell_rect(column)
            label_rect = QRectF(
                cell.left(),
                self.document.top_margin if self.document.column_label_position == "top" else last_row_bottom,
                cell.width(),
                self.document.bottom_label_height,
            )
            painter.setFont(
                self.create_text_font(
                    label,
                    self.document.column_font_size,
                    self.document.column_font_bold,
                    self.document.column_font_italic,
                )
            )
            painter.drawText(label_rect, Qt.AlignHCenter | Qt.AlignVCenter | Qt.TextWordWrap, label)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        self.render_document(painter)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if event.button() == Qt.LeftButton:
            index = self.cell_at(event.position().toPoint())
            self.selected_index = index
            self.selection_changed.emit(index)
            if self.magnifier_mode and index >= 0 and self.document.slots[index].path:
                self._magnifier_start = event.position().toPoint()
                return
            if index >= 0 and self.document.slots[index].path:
                self._drag_start = event.position().toPoint()
                slot = self.document.slots[index]
                self._drag_origin = (slot.offset_x, slot.offset_y)
            self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if self.magnifier_mode and self._magnifier_start is not None and self.selected_index >= 0:
            cell = self.cell_rect(self.selected_index)
            current = event.position().toPoint()
            left = max(cell.left(), min(self._magnifier_start.x(), current.x()))
            top = max(cell.top(), min(self._magnifier_start.y(), current.y()))
            right = min(cell.right(), max(self._magnifier_start.x(), current.x()))
            bottom = min(cell.bottom(), max(self._magnifier_start.y(), current.y()))
            if right > left and bottom > top:
                reference = self.document.slots[self.selected_index]
                region = (
                    (left - cell.left()) / cell.width(),
                    (top - cell.top()) / cell.height(),
                    (right - left) / cell.width(),
                    (bottom - top) / cell.height(),
                )
                for index in self._scope_indices():
                    slot = self.document.slots[index]
                    if not slot.path:
                        continue
                    slot.magnifier_enabled = True
                    slot.magnifier_x, slot.magnifier_y = region[0], region[1]
                    slot.magnifier_width, slot.magnifier_height = region[2], region[3]
                    slot.magnifier_position = reference.magnifier_position
                    slot.magnifier_size = reference.magnifier_size
                self.update()
            return
        if self._drag_start is None or self.selected_index < 0:
            return
        if not (event.buttons() & Qt.LeftButton) or self.document.fit_mode != "cover":
            return
        delta = event.position().toPoint() - self._drag_start
        slot = self.document.slots[self.selected_index]
        slot.offset_x = max(-1.0, min(1.0, self._drag_origin[0] + delta.x() / 100.0))
        slot.offset_y = max(-1.0, min(1.0, self._drag_origin[1] + delta.y() / 100.0))
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        if self.magnifier_mode and self._magnifier_start is not None:
            self._magnifier_start = None
            self.magnifier_mode = False
            self.unsetCursor()
            self.document_changed.emit()
            self.selection_changed.emit(self.selected_index)
            self.update()
            return
        if self._drag_start is not None and self.selected_index >= 0:
            slot = self.document.slots[self.selected_index]
            if (slot.offset_x, slot.offset_y) != self._drag_origin:
                self.document_changed.emit()
            self.selection_changed.emit(self.selected_index)
        self._drag_start = None

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # type: ignore[override]
        index = self.cell_at(event.position().toPoint())
        if index >= 0:
            path, _ = QFileDialog.getOpenFileName(self, "选择图片", "", IMAGE_FILTER)
            if path:
                self.set_slot_path(index, path)

    def wheelEvent(self, event: QWheelEvent) -> None:  # type: ignore[override]
        index = self.cell_at(event.position().toPoint())
        if index >= 0 and self.document.fit_mode == "cover" and self.document.slots[index].path:
            slot = self.document.slots[index]
            factor = 1.08 if event.angleDelta().y() > 0 else 1 / 1.08
            slot.zoom = max(1.0, min(5.0, slot.zoom * factor))
            self.selected_index = index
            self.selection_changed.emit(index)
            self.document_changed.emit()
            self.update()
            event.accept()
            return
        super().wheelEvent(event)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # type: ignore[override]
        if event.mimeData().hasUrls() and any(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:  # type: ignore[override]
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        paths = [path for path in paths if QPixmap(path).isNull() is False]
        if not paths:
            return
        start = self.cell_at(event.position().toPoint())
        self.fill_images(paths, start if start >= 0 else None)
        event.acceptProposedAction()

    def set_slot_path(self, index: int, path: str) -> None:
        self.set_slot(index, ImageSlot(path=os.path.abspath(path)))

    def set_slot(self, index: int, slot: ImageSlot) -> None:
        self.document.slots[index] = slot
        self._pixmap_cache.pop(slot.path, None)
        self.selected_index = index
        self.selection_changed.emit(index)
        self.document_changed.emit()
        self.update()

    def fill_images(self, paths: list[str], start_index: int | None = None) -> None:
        if start_index is None:
            empty = next((i for i, slot in enumerate(self.document.slots) if not slot.path), 0)
            start_index = empty
        for offset, path in enumerate(paths):
            index = start_index + offset
            if index >= len(self.document.slots):
                break
            self.document.slots[index] = ImageSlot(path=os.path.abspath(path))
        self.selected_index = min(start_index + len(paths) - 1, len(self.document.slots) - 1)
        self.selection_changed.emit(self.selected_index)
        self.document_changed.emit()
        self.update()

    def clear_selected(self) -> None:
        if self.selected_index >= 0:
            self.document.slots[self.selected_index] = ImageSlot()
            self.document_changed.emit()
            self.selection_changed.emit(self.selected_index)
            self.update()

    def reset_selected_crop(self) -> None:
        if self.selected_index >= 0:
            slot = self.document.slots[self.selected_index]
            slot.zoom = 1.0
            slot.offset_x = 0.0
            slot.offset_y = 0.0
            self.document_changed.emit()
            self.selection_changed.emit(self.selected_index)
            self.update()

    def export_image(self, path: str, scale: float) -> bool:
        width = max(1, round(self.document.canvas_width * scale))
        height = max(1, round(self.document.canvas_height * scale))
        image = QImage(width, height, QImage.Format_ARGB32)
        image.fill(QColor(self.document.background_color))
        painter = QPainter(image)
        painter.scale(scale, scale)
        self.render_document(painter, include_selection=False)
        painter.end()
        quality = 95 if Path(path).suffix.lower() in {".jpg", ".jpeg"} else -1
        return image.save(path, quality=quality)


class PropertyPanel(QWidget):
    changed = Signal()
    import_requested = Signal()
    clear_requested = Signal()
    reset_crop_requested = Signal()
    magnifier_requested = Signal()
    remove_magnifier_requested = Signal()
    open_source_requested = Signal()
    copy_source_requested = Signal()
    nested_import_requested = Signal()
    nested_clear_requested = Signal()
    insert_row_requested = Signal()
    insert_column_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._loading = False
        self.document = FigureDocument()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 8)

        self.selected_label = QLabel()
        self.selected_label.setStyleSheet("font-weight: bold;")
        self.source_name = QLineEdit()
        self.source_name.setReadOnly(True)
        self.source_name.setFrame(False)
        layout.addWidget(self.selected_label)
        layout.addWidget(self.source_name)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        layout.addWidget(self.tabs, 1)
        image_controls = self._add_page("图片")
        grid_controls = self._add_page("布局")
        title_controls = self._add_page("标题")
        detail_controls = self._add_page("子图与放大")

        template_group = QGroupBox("快速模板")
        template_layout = QVBoxLayout(template_group)
        self.template_combo = QComboBox()
        self.template_combo.addItems([
            "5 × 2 双列场景对比",
            "3 × 4 多方法对比",
            "1 × 5 横向消融对比",
            "自定义网格",
        ])
        self.apply_template_button = QPushButton("应用模板")
        template_layout.addWidget(self.template_combo)
        template_layout.addWidget(self.apply_template_button)
        grid_controls.addWidget(template_group)

        grid_group = QGroupBox("网格与画布")
        grid_form = QFormLayout(grid_group)
        self.rows = self._spin(1, 20)
        self.columns = self._spin(1, 20)
        self.rows.setKeyboardTracking(False)
        self.columns.setKeyboardTracking(False)
        self.cell_width = self._spin(80, 1200)
        self.cell_height = self._spin(60, 1200)
        self.h_gap = self._spin(0, 200)
        self.v_gap = self._spin(0, 200)
        self.row_label_width = self._spin(0, 600)
        self.bottom_height = self._spin(0, 300)
        self.column_position = QComboBox()
        self.column_position.addItem("图像上方", "top")
        self.column_position.addItem("图像下方", "bottom")
        insert_row_button = QPushButton("插入行…")
        insert_column_button = QPushButton("插入列…")
        insert_row_button.clicked.connect(self.insert_row_requested)
        insert_column_button.clicked.connect(self.insert_column_requested)
        row_controls = QHBoxLayout()
        row_controls.addWidget(self.rows, 1)
        row_controls.addWidget(insert_row_button)
        column_controls = QHBoxLayout()
        column_controls.addWidget(self.columns, 1)
        column_controls.addWidget(insert_column_button)
        grid_form.addRow("行数", row_controls)
        grid_form.addRow("列数", column_controls)
        grid_form.addRow("单元格宽度", self.cell_width)
        grid_form.addRow("单元格高度", self.cell_height)
        grid_form.addRow("水平间距", self.h_gap)
        grid_form.addRow("垂直间距", self.v_gap)
        grid_controls.insertWidget(0, grid_group)

        labels_group = QGroupBox("标题（每行一个）")
        labels_layout = QVBoxLayout(labels_group)
        labels_layout.addWidget(QLabel("行标题"))
        self.row_labels = QPlainTextEdit()
        self.row_labels.setFixedHeight(82)
        labels_layout.addWidget(self.row_labels)
        labels_layout.addWidget(QLabel("列标题"))
        self.column_labels = QPlainTextEdit()
        self.column_labels.setFixedHeight(82)
        labels_layout.addWidget(self.column_labels)
        title_controls.addWidget(labels_group)

        label_layout_group = QGroupBox("标题位置与空间")
        label_form = QFormLayout(label_layout_group)
        label_form.addRow("行标题宽度", self.row_label_width)
        label_form.addRow("列标题高度", self.bottom_height)
        label_form.addRow("列标题位置", self.column_position)
        title_controls.addWidget(label_layout_group)

        style_group = QGroupBox("所有图片")
        style_form = QFormLayout(style_group)
        self.fit_mode = QComboBox()
        self.fit_mode.addItem("填满并裁剪", "cover")
        self.fit_mode.addItem("完整显示", "contain")
        self.fit_mode.addItem("拉伸填充", "stretch")
        self.outline = QCheckBox("显示单元格边框")
        style_form.addRow("图片填充", self.fit_mode)
        grid_form.addRow(self.outline)
        image_controls.addWidget(style_group)

        text_group = QGroupBox("文字格式")
        text_layout = QVBoxLayout(text_group)
        font_form = QFormLayout()
        self.chinese_font = QFontComboBox()
        self.english_font = QFontComboBox()
        font_form.addRow("中文字体", self.chinese_font)
        font_form.addRow("英文字体", self.english_font)
        text_layout.addLayout(font_form)

        self.row_font_size = self._spin(8, 96)
        self.row_font_bold = QCheckBox("粗体")
        self.row_font_italic = QCheckBox("斜体")
        row_styles = QHBoxLayout()
        row_styles.addWidget(self.row_font_size, 1)
        row_styles.addWidget(self.row_font_bold)
        row_styles.addWidget(self.row_font_italic)
        font_form.addRow("行标题字号", row_styles)

        self.column_font_size = self._spin(8, 96)
        self.column_font_bold = QCheckBox("粗体")
        self.column_font_italic = QCheckBox("斜体")
        column_styles = QHBoxLayout()
        column_styles.addWidget(self.column_font_size, 1)
        column_styles.addWidget(self.column_font_bold)
        column_styles.addWidget(self.column_font_italic)
        font_form.addRow("列标题字号", column_styles)

        self.color_button = QPushButton("选择文字颜色")
        text_layout.addWidget(self.color_button)
        title_controls.addWidget(text_group)

        slot_group = QGroupBox("当前图片")
        slot_layout = QVBoxLayout(slot_group)
        self.crop_group = QGroupBox("缩放与裁剪")
        crop_form = QFormLayout(self.crop_group)
        self.image_zoom = QDoubleSpinBox()
        self.image_zoom.setRange(1.0, 5.0)
        self.image_zoom.setSingleStep(0.05)
        self.image_zoom.setDecimals(2)
        self.image_zoom.setSuffix(" ×")
        self.image_x = QSpinBox()
        self.image_x.setRange(-100, 100)
        self.image_x.setSuffix(" %")
        self.image_y = QSpinBox()
        self.image_y.setRange(-100, 100)
        self.image_y.setSuffix(" %")
        crop_form.addRow("图片缩放", self.image_zoom)
        crop_form.addRow("水平位置", self.image_x)
        crop_form.addRow("垂直位置", self.image_y)
        self.import_button = QPushButton("导入图片…")
        reset_button = QPushButton("重置裁剪")
        self.picture_menu_button = QPushButton("更多")
        picture_menu = QMenu(self.picture_menu_button)
        picture_menu.addAction("打开原图所在文件夹", self.open_source_requested.emit)
        picture_menu.addAction("复制原图路径", self.copy_source_requested.emit)
        picture_menu.addSeparator()
        picture_menu.addAction("清空当前图片", self.clear_requested.emit)
        self.picture_menu_button.setMenu(picture_menu)
        picture_actions = QHBoxLayout()
        picture_actions.addWidget(self.import_button, 1)
        picture_actions.addWidget(self.picture_menu_button)
        slot_layout.addLayout(picture_actions)
        crop_form.addRow(reset_button)
        slot_layout.addWidget(self.crop_group)
        self.crop_hint = QLabel("切换为“填满并裁剪”后，可调整缩放和裁剪。")
        self.crop_hint.setWordWrap(True)
        slot_layout.addWidget(self.crop_hint)
        image_controls.insertWidget(0, slot_group)

        self.nested_group = QGroupBox("嵌套子图")
        nested_layout = QVBoxLayout(self.nested_group)
        self.nested_settings = QWidget()
        nested_form = QFormLayout(self.nested_settings)
        nested_form.setContentsMargins(0, 0, 0, 0)
        self.nested_position = QComboBox()
        for title, value in [
            ("右侧", "right"), ("左侧", "left"), ("下方", "bottom"), ("上方", "top"),
            ("右上角（覆盖）", "top_right"), ("左上角（覆盖）", "top_left"),
            ("右下角（覆盖）", "bottom_right"), ("左下角（覆盖）", "bottom_left"),
        ]:
            self.nested_position.addItem(title, value)
        self.nested_ratio = QSpinBox()
        self.nested_ratio.setRange(15, 70)
        self.nested_ratio.setSuffix(" %")
        self.nested_gap = QSpinBox()
        self.nested_gap.setRange(0, 80)
        self.nested_gap.setSuffix(" px")
        self.nested_zoom = QDoubleSpinBox()
        self.nested_zoom.setRange(1.0, 10.0)
        self.nested_zoom.setSingleStep(0.05)
        self.nested_zoom.setDecimals(2)
        self.nested_zoom.setSuffix(" ×")
        self.nested_x = QSpinBox()
        self.nested_x.setRange(-100, 100)
        self.nested_x.setSuffix(" %")
        self.nested_y = QSpinBox()
        self.nested_y.setRange(-100, 100)
        self.nested_y.setSuffix(" %")
        self.nested_border = QCheckBox("显示子图边框")
        nested_form.addRow("分区位置", self.nested_position)
        nested_form.addRow("子图占比", self.nested_ratio)
        nested_form.addRow("分区间距", self.nested_gap)
        nested_form.addRow("子图缩放", self.nested_zoom)
        nested_form.addRow("子图水平位置", self.nested_x)
        nested_form.addRow("子图垂直位置", self.nested_y)
        nested_form.addRow(self.nested_border)
        self.nested_import_button = QPushButton("导入子图…")
        nested_clear_button = QPushButton("移除子图")
        self.nested_name = QLineEdit()
        self.nested_name.setReadOnly(True)
        self.nested_name.setFrame(False)
        nested_actions = QHBoxLayout()
        nested_actions.addWidget(self.nested_import_button, 1)
        nested_actions.addWidget(nested_clear_button)
        nested_layout.addLayout(nested_actions)
        nested_layout.addWidget(self.nested_name)
        nested_layout.addWidget(self.nested_settings)
        self.nested_clear_button = nested_clear_button
        detail_controls.addWidget(self.nested_group)

        self.magnifier_group = QGroupBox("局部放大")
        magnifier_layout = QVBoxLayout(self.magnifier_group)
        magnifier_form = QFormLayout()
        self.magnifier_scope = QComboBox()
        self.magnifier_scope.addItem("仅当前图片", "current")
        self.magnifier_scope.addItem("当前行（相同区域）", "row")
        self.magnifier_scope.addItem("当前列（相同区域）", "column")
        self.magnifier_scope.addItem("全部图片（相同区域）", "all")
        self.magnifier_position = QComboBox()
        self.magnifier_position.addItem("右上角", "top_right")
        self.magnifier_position.addItem("左上角", "top_left")
        self.magnifier_position.addItem("右下角", "bottom_right")
        self.magnifier_position.addItem("左下角", "bottom_left")
        self.magnifier_size = QSpinBox()
        self.magnifier_size.setRange(20, 65)
        self.magnifier_size.setSuffix(" %")
        magnifier_form.addRow("应用范围", self.magnifier_scope)
        magnifier_form.addRow("放大图位置", self.magnifier_position)
        magnifier_form.addRow("放大图尺寸", self.magnifier_size)
        add_magnifier_button = QPushButton("框选放大区域")
        add_magnifier_button.setToolTip("点击后，在图像上拖出要放大的区域")
        remove_magnifier_button = QPushButton("移除放大")
        magnifier_actions = QHBoxLayout()
        magnifier_actions.addWidget(add_magnifier_button, 1)
        magnifier_actions.addWidget(remove_magnifier_button)
        magnifier_layout.addLayout(magnifier_form)
        magnifier_layout.addLayout(magnifier_actions)
        detail_controls.addWidget(self.magnifier_group)
        for page in (image_controls, grid_controls, title_controls, detail_controls):
            page.addStretch(1)

        for widget in [
            self.rows,
            self.columns,
            self.cell_width,
            self.cell_height,
            self.h_gap,
            self.v_gap,
            self.row_label_width,
            self.bottom_height,
        ]:
            widget.valueChanged.connect(self._emit_changed)
        self.fit_mode.currentIndexChanged.connect(self._emit_changed)
        self.column_position.currentIndexChanged.connect(self._emit_changed)
        self.outline.toggled.connect(self._emit_changed)
        self.row_labels.textChanged.connect(self._emit_changed)
        self.column_labels.textChanged.connect(self._emit_changed)
        self.color_button.clicked.connect(self.choose_text_color)
        self.chinese_font.currentFontChanged.connect(self._emit_changed)
        self.english_font.currentFontChanged.connect(self._emit_changed)
        self.row_font_size.valueChanged.connect(self._emit_changed)
        self.row_font_bold.toggled.connect(self._emit_changed)
        self.row_font_italic.toggled.connect(self._emit_changed)
        self.column_font_size.valueChanged.connect(self._emit_changed)
        self.column_font_bold.toggled.connect(self._emit_changed)
        self.column_font_italic.toggled.connect(self._emit_changed)
        self.apply_template_button.clicked.connect(self.apply_template)
        self.import_button.clicked.connect(self.import_requested)
        reset_button.clicked.connect(self.reset_crop_requested)
        add_magnifier_button.clicked.connect(self.magnifier_requested)
        remove_magnifier_button.clicked.connect(self.remove_magnifier_requested)
        self.nested_import_button.clicked.connect(self.nested_import_requested)
        nested_clear_button.clicked.connect(self.nested_clear_requested)
        self.image_zoom.valueChanged.connect(lambda value: self._set_slot_value("zoom", value))
        self.image_x.valueChanged.connect(lambda percent: self._set_slot_value("offset_x", percent / 100))
        self.image_y.valueChanged.connect(lambda percent: self._set_slot_value("offset_y", percent / 100))
        self.magnifier_position.currentIndexChanged.connect(
            lambda: self._set_slot_value("magnifier_position", self.magnifier_position.currentData(), scoped=True)
        )
        self.magnifier_size.valueChanged.connect(
            lambda percent: self._set_slot_value("magnifier_size", percent / 100, scoped=True)
        )
        self.nested_position.currentIndexChanged.connect(
            lambda: self._set_slot_value("nested_position", self.nested_position.currentData())
        )
        self.nested_ratio.valueChanged.connect(lambda percent: self._set_slot_value("nested_ratio", percent / 100))
        self.nested_gap.valueChanged.connect(lambda value: self._set_slot_value("nested_gap", value))
        self.nested_zoom.valueChanged.connect(lambda value: self._set_slot_value("nested_zoom", value))
        self.nested_x.valueChanged.connect(lambda percent: self._set_slot_value("nested_offset_x", percent / 100))
        self.nested_y.valueChanged.connect(lambda percent: self._set_slot_value("nested_offset_y", percent / 100))
        self.nested_border.toggled.connect(lambda checked: self._set_slot_value("nested_border", checked))
        self.set_selection(-1)

    def _add_page(self, name: str) -> QVBoxLayout:
        contents = QWidget()
        layout = QVBoxLayout(contents)
        layout.setContentsMargins(4, 10, 4, 4)
        scroll = QScrollArea()
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setWidget(contents)
        self.tabs.addTab(scroll, name)
        return layout

    @staticmethod
    def _spin(minimum: int, maximum: int) -> QSpinBox:
        spin = QSpinBox()
        spin.setRange(minimum, maximum)
        return spin

    def load_document(self, document: FigureDocument) -> None:
        self._loading = True
        self.document = document
        self.rows.setValue(document.rows)
        self.columns.setValue(document.columns)
        self.cell_width.setValue(document.cell_width)
        self.cell_height.setValue(document.cell_height)
        self.h_gap.setValue(document.horizontal_gap)
        self.v_gap.setValue(document.vertical_gap)
        self.row_label_width.setValue(document.row_label_width)
        self.bottom_height.setValue(document.bottom_label_height)
        self.column_position.setCurrentIndex(max(0, self.column_position.findData(document.column_label_position)))
        self.chinese_font.setCurrentFont(QFont(document.chinese_font_family))
        self.english_font.setCurrentFont(QFont(document.english_font_family))
        self.row_font_size.setValue(document.row_font_size)
        self.row_font_bold.setChecked(document.row_font_bold)
        self.row_font_italic.setChecked(document.row_font_italic)
        self.column_font_size.setValue(document.column_font_size)
        self.column_font_bold.setChecked(document.column_font_bold)
        self.column_font_italic.setChecked(document.column_font_italic)
        self.outline.setChecked(document.show_cell_outline)
        fit_index = self.fit_mode.findData(document.fit_mode)
        self.fit_mode.setCurrentIndex(max(0, fit_index))
        self.row_labels.setPlainText("\n".join(label.replace("\n", " / ") for label in document.row_labels))
        self.column_labels.setPlainText("\n".join(document.column_labels))
        self._loading = False

    def apply_to_document(self, document: FigureDocument) -> None:
        document.resize_grid(self.rows.value(), self.columns.value())
        document.cell_width = self.cell_width.value()
        document.cell_height = self.cell_height.value()
        document.horizontal_gap = self.h_gap.value()
        document.vertical_gap = self.v_gap.value()
        document.row_label_width = self.row_label_width.value()
        document.bottom_label_height = self.bottom_height.value()
        document.column_label_position = str(self.column_position.currentData())
        document.chinese_font_family = self.chinese_font.currentFont().family()
        document.english_font_family = self.english_font.currentFont().family()
        document.row_font_size = self.row_font_size.value()
        document.row_font_bold = self.row_font_bold.isChecked()
        document.row_font_italic = self.row_font_italic.isChecked()
        document.column_font_size = self.column_font_size.value()
        document.column_font_bold = self.column_font_bold.isChecked()
        document.column_font_italic = self.column_font_italic.isChecked()
        document.fit_mode = str(self.fit_mode.currentData())
        document.show_cell_outline = self.outline.isChecked()
        # An entirely empty editor produces an empty list.  Pad with blank
        # labels before normalize(), otherwise normalize() would restore the
        # default "Row 1" / "Column 1" names.
        row_lines = [
            line.strip().replace(" / ", "\n")
            for line in self.row_labels.toPlainText().splitlines()
        ]
        col_lines = [
            line.strip()
            for line in self.column_labels.toPlainText().splitlines()
        ]
        row_lines.extend([""] * max(0, document.rows - len(row_lines)))
        col_lines.extend([""] * max(0, document.columns - len(col_lines)))
        document.row_labels = row_lines[: document.rows]
        document.column_labels = col_lines[: document.columns]
        document.normalize()
        if self.row_label_width.value() != document.row_label_width:
            self.row_label_width.blockSignals(True)
            self.row_label_width.setValue(document.row_label_width)
            self.row_label_width.blockSignals(False)

    def _emit_changed(self, *args) -> None:
        if not self._loading:
            self.changed.emit()

    def choose_text_color(self) -> None:
        color = QColorDialog.getColor(QColor(self.document.text_color), self, "选择文字颜色")
        if color.isValid():
            self.document.text_color = color.name()
            self.changed.emit()

    def set_selection(self, index: int) -> None:
        self._loading = True
        has_selection = 0 <= index < len(self.document.slots)
        slot = self.document.slots[index] if has_selection else ImageSlot()
        has_image = bool(slot.path)
        has_nested = bool(has_image and slot.nested_enabled and slot.nested_path)
        if has_selection:
            row, column = divmod(index, self.document.columns)
            self.selected_label.setText(f"第 {row + 1} 行 · 第 {column + 1} 列")
        else:
            self.selected_label.setText("未选择单元格")
        self.source_name.setText(Path(slot.path).name if has_image else (
            "空单元格" if has_selection else "点击画布中的单元格"
        ))
        self.source_name.setToolTip(slot.path)
        self.source_name.setCursorPosition(0)
        self.import_button.setEnabled(has_selection)
        self.import_button.setText("替换图片…" if has_image else "导入图片…")
        self.picture_menu_button.setEnabled(has_image)
        self.crop_group.setVisible(has_image)
        self.crop_group.setEnabled(has_image and self.document.fit_mode == "cover")
        self.crop_hint.setVisible(has_image and self.document.fit_mode != "cover")
        self.nested_group.setEnabled(has_image)
        self.nested_import_button.setText("替换子图…" if has_nested else "导入子图…")
        self.nested_clear_button.setEnabled(has_nested)
        self.nested_settings.setVisible(has_nested)
        self.nested_name.setVisible(has_nested)
        self.nested_name.setText(Path(slot.nested_path).name if has_nested else "")
        self.nested_name.setToolTip(slot.nested_path if has_nested else "")
        self.nested_name.setCursorPosition(0)
        self.magnifier_group.setEnabled(has_image)
        self.image_zoom.setValue(slot.zoom)
        self.image_x.setValue(round(slot.offset_x * 100))
        self.image_y.setValue(round(slot.offset_y * 100))
        position_index = self.magnifier_position.findData(slot.magnifier_position)
        self.magnifier_position.setCurrentIndex(max(0, position_index))
        self.magnifier_size.setValue(round(slot.magnifier_size * 100))
        nested_position_index = self.nested_position.findData(slot.nested_position)
        self.nested_position.setCurrentIndex(max(0, nested_position_index))
        self.nested_ratio.setValue(round(slot.nested_ratio * 100))
        self.nested_gap.setValue(slot.nested_gap)
        self.nested_zoom.setValue(slot.nested_zoom)
        self.nested_x.setValue(round(slot.nested_offset_x * 100))
        self.nested_y.setValue(round(slot.nested_offset_y * 100))
        self.nested_border.setChecked(slot.nested_border)
        self._loading = False

    def _set_slot_value(self, attribute: str, value, *, scoped: bool = False) -> None:
        if self._loading:
            return
        window = self.window()
        canvas = getattr(window, "canvas", None)
        if canvas is None or canvas.selected_index < 0:
            return
        indices = canvas._scope_indices(self.current_magnifier_scope() if scoped else "current")
        for index in indices:
            target = self.document.slots[index]
            if target.path:
                setattr(target, attribute, value)
        canvas.document_changed.emit()
        canvas.update()

    def current_magnifier_scope(self) -> str:
        return str(self.magnifier_scope.currentData())

    def apply_template(self) -> None:
        template = self.template_combo.currentIndex()
        if template == 3:
            return
        self._loading = True
        if template == 0:
            self.rows.setValue(5)
            self.columns.setValue(2)
            self.row_labels.setPlainText("Row 1\nRow 2\nRow 3\nRow 4\nRow 5")
            self.column_labels.setPlainText("Column 1\nColumn 2")
        elif template == 1:
            self.rows.setValue(3)
            self.columns.setValue(4)
            self.row_labels.setPlainText("Row 1\nRow 2\nRow 3")
            self.column_labels.setPlainText("Column 1\nColumn 2\nColumn 3\nColumn 4")
        elif template == 2:
            self.rows.setValue(1)
            self.columns.setValue(5)
            self.row_labels.setPlainText("Row 1")
            self.column_labels.setPlainText("Column 1\nColumn 2\nColumn 3\nColumn 4\nColumn 5")
        self._loading = False
        self.changed.emit()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1450, 900)
        self.project_path: str | None = None
        self.scratch = tempfile.TemporaryDirectory(prefix="figure-")
        self.portable = False
        self.dirty = False

        self.canvas = FigureCanvas()
        self._saved_document = self.canvas.document.to_dict()
        self._history = [self._saved_document]
        self._history_index = 0
        scroll = QScrollArea()
        scroll.setWidget(self.canvas)
        scroll.setAlignment(Qt.AlignCenter)
        scroll.setWidgetResizable(False)
        scroll.setStyleSheet("QScrollArea { background: #d9dde2; border: none; }")

        self.panel = PropertyPanel()
        self.panel.setMinimumWidth(310)

        splitter = QSplitter()
        splitter.addWidget(scroll)
        splitter.addWidget(self.panel)
        splitter.setCollapsible(1, False)
        splitter.setStretchFactor(0, 1)
        splitter.setSizes([1100, 350])
        self.setCentralWidget(splitter)
        self._create_toolbar()
        self._create_edit_menu()
        self.statusBar().showMessage(
            "提示：选择图片后可精确调整缩放和裁剪位置；局部放大模式下在小目标周围拖出矩形。"
        )

        self.panel.load_document(self.canvas.document)
        self.panel.changed.connect(self.apply_properties)
        self.panel.import_requested.connect(self.import_selected)
        self.panel.clear_requested.connect(self.canvas.clear_selected)
        self.panel.reset_crop_requested.connect(self.canvas.reset_selected_crop)
        self.panel.magnifier_requested.connect(self.start_magnifier)
        self.panel.remove_magnifier_requested.connect(self.remove_magnifier)
        self.panel.open_source_requested.connect(self.open_selected_source)
        self.panel.copy_source_requested.connect(self.copy_selected_source)
        self.panel.nested_import_requested.connect(self.import_nested_image)
        self.panel.nested_clear_requested.connect(self.clear_nested_image)
        self.panel.insert_row_requested.connect(lambda: self.insert_grid("row"))
        self.panel.insert_column_requested.connect(lambda: self.insert_grid("column"))
        self.canvas.selection_changed.connect(self.panel.set_selection)
        self.canvas.selection_changed.connect(self.update_edit_actions)
        self.canvas.document_changed.connect(self.record_edit)
        QApplication.clipboard().dataChanged.connect(self.update_edit_actions)
        self.update_edit_actions()

    def _create_toolbar(self) -> None:
        toolbar = QToolBar("主工具栏")
        toolbar.setMovable(False)
        toolbar.setIconSize(QSize(20, 20))
        self.addToolBar(toolbar)
        actions = [
            ("新建", self.new_project, "Ctrl+N"),
            ("打开工程", self.open_project, "Ctrl+O"),
            ("保存工程", self.save_project, "Ctrl+S"),
            ("另存含图工程", self.save_portable, "Ctrl+Shift+S"),
            ("批量导入", self.import_images, "Ctrl+I"),
            ("导出图片", self.export_image, "Ctrl+E"),
            ("插入行", lambda: self.insert_grid("row"), ""),
            ("插入列", lambda: self.insert_grid("column"), ""),
        ]
        for title, callback, shortcut in actions:
            action = QAction(title, self)
            action.setShortcut(shortcut)
            action.triggered.connect(callback)
            toolbar.addAction(action)

    def _create_edit_menu(self) -> None:
        menu = self.menuBar().addMenu("编辑(&E)")
        self.undo_action = menu.addAction("撤销", self.undo)
        self.undo_action.setShortcut(QKeySequence.StandardKey.Undo)
        self.redo_action = menu.addAction("重做", self.redo)
        self.redo_action.setShortcuts([QKeySequence("Ctrl+Y"), QKeySequence("Ctrl+Shift+Z")])
        menu.addSeparator()
        self.cut_action = menu.addAction("剪切单元格", self.cut_slot)
        self.cut_action.setShortcut(QKeySequence.StandardKey.Cut)
        self.copy_action = menu.addAction("复制单元格", self.copy_slot)
        self.copy_action.setShortcut(QKeySequence.StandardKey.Copy)
        self.paste_action = menu.addAction("粘贴到单元格", self.paste_slot)
        self.paste_action.setShortcut(QKeySequence.StandardKey.Paste)
        self.clear_action = menu.addAction("清空单元格", self.canvas.clear_selected)
        self.clear_action.setShortcut(QKeySequence.StandardKey.Delete)
        for action in (self.cut_action, self.paste_action, self.clear_action):
            action.setAutoRepeat(False)

    def update_edit_actions(self) -> None:
        index = self.canvas.selected_index
        slots = self.canvas.document.slots
        selected = 0 <= index < len(slots)
        has_image = selected and bool(slots[index].path)
        mime = QApplication.clipboard().mimeData()
        can_paste = mime is not None and (mime.hasFormat(SLOT_MIME_TYPE) or self.clipboard_file(mime))
        for action in (self.cut_action, self.copy_action, self.clear_action):
            action.setEnabled(has_image)
        self.paste_action.setEnabled(selected and bool(can_paste))
        self.undo_action.setEnabled(self._history_index > 0)
        self.redo_action.setEnabled(self._history_index < len(self._history) - 1)

    @staticmethod
    def clipboard_file(mime: QMimeData) -> str:
        urls = mime.urls()
        if len(urls) == 1 and urls[0].isLocalFile():
            return urls[0].toLocalFile()
        return ""

    def copy_slot(self) -> bool:
        index = self.canvas.selected_index
        if index < 0:
            return False
        slot = self.canvas.document.slots[index]
        if not slot.path:
            return False
        mime = QMimeData()
        mime.setData(SLOT_MIME_TYPE, json.dumps(asdict(slot), ensure_ascii=False).encode("utf-8"))
        QApplication.clipboard().setMimeData(mime)
        self.statusBar().showMessage("已复制单元格", 2500)
        return True

    def cut_slot(self) -> None:
        if self.copy_slot():
            self.canvas.clear_selected()
            self.statusBar().showMessage("已剪切单元格", 2500)

    def paste_slot(self) -> None:
        index = self.canvas.selected_index
        mime = QApplication.clipboard().mimeData()
        if index < 0 or mime is None:
            return
        if mime.hasFormat(SLOT_MIME_TYPE):
            try:
                data = json.loads(bytes(mime.data(SLOT_MIME_TYPE)))
                if not isinstance(data, dict) or not data.get("path"):
                    raise ValueError("No image path")
                values = asdict(ImageSlot())
                for name, default in values.items():
                    if name not in data:
                        continue
                    value = data[name]
                    if isinstance(default, float):
                        valid = type(value) in (float, int) and -1e6 <= value <= 1e6
                    else:
                        valid = type(value) is type(default)
                    if not valid:
                        raise ValueError(f"Invalid slot field: {name}")
                    values[name] = value
                self.canvas.set_slot(index, ImageSlot(**values))
            except ValueError:
                self.statusBar().showMessage("剪贴板中的单元格无法读取", 3500)
                return
        else:
            path = self.clipboard_file(mime)
            if not path or not QImageReader(path).canRead():
                self.statusBar().showMessage("剪贴板中没有可读取的单张图片文件", 3500)
                return
            self.canvas.set_slot_path(index, path)
        self.statusBar().showMessage("已粘贴到当前单元格", 2500)

    def set_document(self, document: FigureDocument) -> None:
        self._load_document(document)
        self._saved_document = self.canvas.document.to_dict()
        self._history = [self._saved_document]
        self._history_index = 0
        self._update_history_status()

    def _load_document(self, document: FigureDocument) -> None:
        self.canvas.set_document(document)
        self.panel.load_document(document)

    def apply_properties(self) -> None:
        old_columns = self.canvas.document.columns
        selected = self.canvas.selected_index
        self.panel.apply_to_document(self.canvas.document)
        if selected >= 0:
            row, column = divmod(selected, old_columns)
            doc = self.canvas.document
            self.canvas.selected_index = row * doc.columns + column if row < doc.rows and column < doc.columns else -1
        self.panel.document = self.canvas.document
        self.canvas.refresh_size()
        self.panel.set_selection(self.canvas.selected_index)
        self.record_edit()

    def insert_grid(self, axis: str) -> None:
        doc = self.canvas.document
        count = doc.rows if axis == "row" else doc.columns
        label = "行" if axis == "row" else "列"
        if count >= 20:
            QMessageBox.information(self, "无法插入", f"最多支持 20 {label}。")
            return
        selected = self.canvas.selected_index
        default = count + 1
        if selected >= 0:
            row, column = divmod(selected, doc.columns)
            default = (row if axis == "row" else column) + 1
        position, accepted = QInputDialog.getInt(
            self, f"插入{label}",
            f"在第几{label}之前插入？\n输入 {count + 1} 表示追加到末尾。已有图片和标题将整体顺移。",
            default, 1, count + 1,
        )
        if not accepted:
            return
        doc.insert_grid(axis, position - 1)
        self.canvas.set_document(doc)
        self.panel.load_document(doc)
        self.record_edit()

    def record_edit(self) -> None:
        snapshot = self.canvas.document.to_dict()
        if snapshot != self._history[self._history_index]:
            del self._history[self._history_index + 1:]
            self._history.append(snapshot)
            if len(self._history) > UNDO_LIMIT + 1:
                self._history.pop(0)
            self._history_index = len(self._history) - 1
        self._update_history_status()

    def undo(self) -> None:
        if self._history_index > 0:
            self._restore_history(self._history_index - 1)
            self.statusBar().showMessage("已撤销", 2500)

    def redo(self) -> None:
        if self._history_index < len(self._history) - 1:
            self._restore_history(self._history_index + 1)
            self.statusBar().showMessage("已重做", 2500)

    def _restore_history(self, index: int) -> None:
        selected = self.canvas.selected_index
        old_columns = self.canvas.document.columns
        self._history_index = index
        document = FigureDocument.from_dict(self._history[index])
        self._load_document(document)
        if selected >= 0:
            row, column = divmod(selected, old_columns)
            if row < document.rows and column < document.columns:
                self.canvas.selected_index = row * document.columns + column
                self.canvas.selection_changed.emit(self.canvas.selected_index)
        self._update_history_status()

    def _update_history_status(self) -> None:
        self.dirty = self._history[self._history_index] != self._saved_document
        self.update_title()
        self.update_edit_actions()

    def update_title(self) -> None:
        name = Path(self.project_path).name if self.project_path else "未命名工程"
        marker = " *" if self.dirty else ""
        self.setWindowTitle(f"{name}{marker} — {APP_NAME}")

    def maybe_save(self) -> bool:
        if not self.dirty:
            return True
        result = QMessageBox.question(
            self,
            "保存修改",
            "当前工程有未保存的修改，是否保存？",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
        )
        if result == QMessageBox.Cancel:
            return False
        if result == QMessageBox.Save:
            return self.save_project()
        return True

    def new_project(self) -> None:
        if self.maybe_save():
            self.project_path = None
            self.portable = False
            self.set_document(FigureDocument())

    def import_images(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "批量导入图片", "", IMAGE_FILTER)
        if paths:
            self.canvas.fill_images(paths)

    def import_selected(self) -> None:
        if self.canvas.selected_index < 0:
            QMessageBox.information(self, "请选择单元格", "请先在画布中点击一个图片单元格。")
            return
        path, _ = QFileDialog.getOpenFileName(self, "导入／替换图片", "", IMAGE_FILTER)
        if path:
            self.canvas.set_slot_path(self.canvas.selected_index, path)

    def selected_source_path(self) -> str:
        index = self.canvas.selected_index
        if index < 0:
            return ""
        return self.canvas.document.slots[index].path

    def open_selected_source(self) -> None:
        path = self.selected_source_path()
        if not path:
            QMessageBox.information(self, "没有原图", "当前单元格没有导入图片。")
            return
        source = Path(path)
        folder = source.parent
        if not folder.exists():
            QMessageBox.warning(
                self,
                "原图位置不存在",
                f"记录的原图文件夹当前无法访问：\n{folder}",
            )
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def copy_selected_source(self) -> None:
        path = self.selected_source_path()
        if not path:
            QMessageBox.information(self, "没有原图", "当前单元格没有导入图片。")
            return
        QApplication.clipboard().setText(path)
        self.statusBar().showMessage(f"已复制原图路径：{path}", 5000)

    def import_nested_image(self) -> None:
        index = self.canvas.selected_index
        if index < 0 or not self.canvas.document.slots[index].path:
            QMessageBox.information(self, "请选择图片", "请先选择一个已经导入主图的单元格。")
            return
        path, _ = QFileDialog.getOpenFileName(self, "导入／替换嵌套子图", "", IMAGE_FILTER)
        if not path:
            return
        slot = self.canvas.document.slots[index]
        slot.nested_path = path
        slot.nested_enabled = True
        self.canvas.document_changed.emit()
        self.canvas.selection_changed.emit(index)
        self.canvas.update()

    def clear_nested_image(self) -> None:
        index = self.canvas.selected_index
        if index < 0:
            return
        slot = self.canvas.document.slots[index]
        slot.nested_enabled = False
        slot.nested_path = ""
        slot.nested_zoom = 1.0
        slot.nested_offset_x = 0.0
        slot.nested_offset_y = 0.0
        self.canvas.document_changed.emit()
        self.canvas.selection_changed.emit(index)
        self.canvas.update()

    def start_magnifier(self) -> None:
        scope = self.panel.current_magnifier_scope()
        if not self.canvas.start_magnifier_selection(scope):
            QMessageBox.information(self, "请选择图片", "请先选择一个已经导入图片的单元格。")
            return
        self.statusBar().showMessage("局部放大：请在当前图片的小目标周围按住左键拖出矩形。", 10000)

    def remove_magnifier(self) -> None:
        self.canvas.remove_magnifier(self.panel.current_magnifier_scope())

    def save_portable(self) -> None:
        stem = Path(self.project_path).stem if self.project_path else "科研对比图"
        path, _ = QFileDialog.getSaveFileName(self, "另存含图工程", stem + "-portable.sfig", "科研排版工程 (*.sfig)")
        if not path:
            return
        if not path.lower().endswith(PROJECT_SUFFIX):
            path += PROJECT_SUFFIX
        try:
            write_project(Path(path), self.canvas.document.to_dict(), True)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "保存失败", str(exc))
            return
        self.project_path = path
        self.portable = True
        self.record_edit()
        self._saved_document = self.canvas.document.to_dict()
        self._update_history_status()
        self.statusBar().showMessage("已另存含图工程，可在浏览器版中打开", 5000)

    def save_project(self) -> bool:
        path = self.project_path
        if not path:
            path, _ = QFileDialog.getSaveFileName(
                self, "保存工程", "科研对比图.sfig", f"科研排版工程 (*{PROJECT_SUFFIX})"
            )
            if not path:
                return False
            if not path.lower().endswith(PROJECT_SUFFIX):
                path += PROJECT_SUFFIX
        self.record_edit()
        snapshot = self._history[self._history_index]
        try:
            snapshot_uses_temp = any(
                Path(slot[key]).is_relative_to(self.scratch.name)
                for slot in snapshot["slots"] for key in ("path", "nested_path") if slot[key]
            )
            self.portable = self.portable or snapshot_uses_temp
            write_project(Path(path), snapshot, self.portable)
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "保存失败", str(exc))
            return False
        self.project_path = path
        self._saved_document = snapshot
        self._update_history_status()
        self.statusBar().showMessage(f"工程已保存：{path}", 5000)
        return True

    def open_project(self) -> None:
        if not self.maybe_save():
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "打开工程", "", f"科研排版工程 (*{PROJECT_SUFFIX});;JSON (*.json)"
        )
        if not path:
            return
        try:
            document, portable = read_project(Path(path), self.scratch.name)
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            QMessageBox.critical(self, "打开失败", f"工程文件无法读取：\n{exc}")
            return
        self.project_path = path
        self.portable = portable
        self.set_document(document)
        missing = sum(1 for slot in document.slots if slot.path and not Path(slot.path).exists())
        if missing:
            QMessageBox.warning(self, "图片缺失", f"工程中有 {missing} 张原始图片无法找到，请重新指定。")

    def export_image(self) -> None:
        dialog = ExportDialog(self)
        if not dialog.exec():
            return
        scale = dialog.scale.value()
        suffix = dialog.format.currentText().lower()
        path, _ = QFileDialog.getSaveFileName(
            self,
            "导出图片",
            f"科研对比图.{suffix}",
            "PNG 图片 (*.png);;JPEG 图片 (*.jpg *.jpeg)",
        )
        if not path:
            return
        if Path(path).suffix.lower() not in {".png", ".jpg", ".jpeg"}:
            path += f".{suffix}"
        if self.canvas.export_image(path, scale):
            self.statusBar().showMessage(f"已导出：{path}", 8000)
            QMessageBox.information(self, "导出完成", f"图片已导出：\n{path}")
        else:
            QMessageBox.critical(self, "导出失败", "无法写入目标文件，请检查路径和文件权限。")

    def closeEvent(self, event) -> None:  # type: ignore[override]
        event.accept() if self.maybe_save() else event.ignore()


class ExportDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("导出设置")
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("选择最终图片格式和导出倍率。"))
        form = QFormLayout()
        self.format = QComboBox()
        self.format.addItems(["PNG", "JPG"])
        self.scale = QDoubleSpinBox()
        self.scale.setRange(0.5, 8.0)
        self.scale.setSingleStep(0.5)
        self.scale.setValue(2.0)
        self.scale.setSuffix(" ×")
        form.addRow("格式", self.format)
        form.addRow("分辨率倍率", self.scale)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

