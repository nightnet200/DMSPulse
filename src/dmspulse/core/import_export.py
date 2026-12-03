"""Importación validada y exportación local de documentos."""

from __future__ import annotations

import csv
import json
import os
import re
from dataclasses import dataclass, fields, replace
from pathlib import Path
from typing import Iterable
from uuid import uuid4

from dmspulse.core.document_manager import DocumentManager, DuplicateMatch
from dmspulse.core.search_engine import SearchEngine, SearchFilters
from dmspulse.models import Document

EXPORT_SCHEMA_VERSION = 1
_DOCUMENT_FIELDS = frozenset(field.name for field in fields(Document))
_LIST_FIELDS = frozenset({"technologies", "tags", "keywords"})
_BOOL_FIELDS = frozenset({"validated", "is_favorite"})


class ImportExportError(ValueError):
    """El archivo no cumple el formato de importación admitido."""


@dataclass(frozen=True, slots=True)
class ImportCandidate:
    document: Document
    duplicates: tuple[DuplicateMatch, ...] = ()


@dataclass(frozen=True, slots=True)
class ImportPreview:
    candidates: tuple[ImportCandidate, ...]

    @property
    def duplicate_count(self) -> int:
        return sum(bool(candidate.duplicates) for candidate in self.candidates)


@dataclass(frozen=True, slots=True)
class ImportReport:
    imported_count: int
    skipped_duplicate_count: int


class ImportExportManager:
    """Convierte archivos a documentos y exporta consultas por páginas."""

    def load_documents(self, file_path: str | Path) -> tuple[Document, ...]:
        path = Path(file_path)
        suffix = path.suffix.casefold()
        try:
            if suffix == ".json":
                raw_documents = self._load_json(path)
            elif suffix == ".csv":
                raw_documents = self._load_csv(path)
            elif suffix in {".txt", ".md", ".markdown"}:
                content = path.read_text(encoding="utf-8-sig")
                if not content.strip():
                    raise ImportExportError("El archivo de texto está vacío.")
                raw_documents = [self._load_text_document(path, content)]
            else:
                raise ImportExportError(f"Formato no admitido: {suffix or '(sin extensión)'}")
            documents = tuple(self._document_from_mapping(item) for item in raw_documents)
        except ImportExportError:
            raise
        except (OSError, UnicodeError, csv.Error, json.JSONDecodeError, TypeError, ValueError) as error:
            raise ImportExportError(f"No se pudo importar {path.name}: {error}") from error

        if not documents:
            raise ImportExportError("El archivo no contiene documentos.")
        return documents

    def preview_import(
        self, file_path: str | Path, document_manager: DocumentManager
    ) -> ImportPreview:
        candidates = []
        for document in self.load_documents(file_path):
            duplicates = tuple(document_manager.find_duplicates(document))
            candidates.append(ImportCandidate(document, duplicates))
        return ImportPreview(tuple(candidates))

    @staticmethod
    def save_preview(
        preview: ImportPreview,
        document_manager: DocumentManager,
        *,
        save_duplicates: bool = False,
    ) -> ImportReport:
        imported = 0
        skipped = 0
        for candidate in preview.candidates:
            document = candidate.document
            duplicates = document_manager.find_duplicates(document)
            if duplicates and not save_duplicates:
                skipped += 1
                continue
            if document_manager.get(document.id, include_deleted=True) is not None:
                document = replace(document, id=str(uuid4()))
            document_manager.create(document)
            imported += 1
        return ImportReport(imported, skipped)

    def export_documents(
        self, documents: Iterable[Document], file_path: str | Path
    ) -> int:
        path = Path(file_path)
        suffix = path.suffix.casefold()
        supported = {".json", ".txt", ".md", ".markdown", ".csv"}
        if suffix not in supported:
            raise ImportExportError(f"Formato de exportación no admitido: {suffix or '(sin extensión)'}")
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + ".tmp")
        count = 0
        try:
            if suffix == ".json":
                with temporary.open("w", encoding="utf-8", newline="\n") as stream:
                    stream.write('{"schema_version": 1, "documents": [')
                    for document in documents:
                        if count:
                            stream.write(",")
                        json.dump(document.to_dict(), stream, ensure_ascii=False, separators=(",", ":"))
                        count += 1
                    stream.write("]}\n")
            elif suffix == ".csv":
                with temporary.open("w", encoding="utf-8-sig", newline="") as stream:
                    writer = csv.DictWriter(stream, fieldnames=[field.name for field in fields(Document)])
                    writer.writeheader()
                    for document in documents:
                        writer.writerow(self._csv_row(document))
                        count += 1
            else:
                with temporary.open("w", encoding="utf-8", newline="\n") as stream:
                    for document in documents:
                        self._write_text_document(stream, document, markdown=suffix != ".txt")
                        count += 1
            os.replace(temporary, path)
        except OSError:
            temporary.unlink(missing_ok=True)
            raise
        return count

    def export_search_results(
        self,
        search_engine: SearchEngine,
        file_path: str | Path,
        *,
        query: str = "",
        filters: SearchFilters | None = None,
        page_size: int = 250,
    ) -> int:
        if not 1 <= page_size <= 1000:
            raise ValueError("page_size debe estar entre 1 y 1000.")

        def iter_documents():
            offset = 0
            total: int | None = None
            while total is None or offset < total:
                page = search_engine.search(
                    query,
                    filters,
                    limit=page_size,
                    offset=offset,
                    sort_by="created_at",
                )
                total = page.total
                if not page.results:
                    break
                for result in page.results:
                    yield result.document
                offset += len(page.results)

        return self.export_documents(iter_documents(), file_path)

    @staticmethod
    def _load_json(path: Path) -> list[dict]:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(data, list):
            return data
        if not isinstance(data, dict):
            raise ImportExportError("La raíz del JSON debe ser un objeto o una lista.")
        if "documents" in data:
            if data.get("schema_version") != EXPORT_SCHEMA_VERSION:
                raise ImportExportError("Versión de esquema JSON no admitida.")
            documents = data["documents"]
            if not isinstance(documents, list):
                raise ImportExportError("El campo documents debe ser una lista.")
            return documents
        return [data]

    @staticmethod
    def _load_csv(path: Path) -> list[dict]:
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if not reader.fieldnames or "title" not in reader.fieldnames:
                raise ImportExportError("El CSV debe incluir una columna title.")
            return [row for row in reader]

    @staticmethod
    def _load_text_document(path: Path, content: str) -> dict:
        lines = content.splitlines()
        first_line_index = next((index for index, line in enumerate(lines) if line.strip()), 0)
        title_line = lines[first_line_index].strip() if lines else ""
        markdown = path.suffix.casefold() in {".md", ".markdown"}
        title_match = re.match(r"^#(?!#)\s+(.+)$", title_line) if markdown else None
        title = title_match.group(1).strip() if title_match else (path.stem if markdown else title_line)
        data: dict[str, object] = {
            "title": title or path.stem or "Documento importado",
            "content_type": "note",
        }

        field_names = {
            "Incidencia": "problem",
            "Prompt original": "prompt",
            "Respuesta": "response",
            "Solución": "solution",
            "Observaciones": "observations",
        }
        caption_pattern = "|".join(re.escape(caption) for caption in field_names)
        marker_pattern = (
            re.compile(rf"(?m)^## ({caption_pattern})\s*$")
            if markdown
            else re.compile(rf"(?m)^({caption_pattern}):\s*$")
        )
        markers = list(marker_pattern.finditer(content))
        if not markers:
            data["solution"] = content
            return data

        metadata_pattern = re.compile(r"^Categoría:\s*(.*?)\s*\|\s*Tipo:\s*(.*?)\s*$", re.IGNORECASE)
        for line in lines:
            metadata = metadata_pattern.match(line.strip())
            if metadata:
                data["category"] = metadata.group(1).strip()
                data["content_type"] = metadata.group(2).strip()
                break
            if line.strip().casefold().startswith("etiquetas:"):
                data["tags"] = [value.strip() for value in line.split(":", 1)[1].split(",") if value.strip()]

        for index, marker in enumerate(markers):
            end = markers[index + 1].start() if index + 1 < len(markers) else len(content)
            value = content[marker.end():end].strip()
            value = re.sub(r"\n?={3,}\s*$", "", value).strip()
            caption = marker.group(1)
            data[field_names[caption]] = value
        return data

    @staticmethod
    def _document_from_mapping(item: dict) -> Document:
        if not isinstance(item, dict):
            raise ImportExportError("Cada documento importado debe ser un objeto JSON o fila CSV.")
        data = {key: value for key, value in item.items() if key in _DOCUMENT_FIELDS and value not in (None, "")}
        for field_name in _LIST_FIELDS:
            value = data.get(field_name)
            if isinstance(value, str):
                try:
                    decoded = json.loads(value)
                    data[field_name] = decoded if isinstance(decoded, list) else [value]
                except json.JSONDecodeError:
                    data[field_name] = [part.strip() for part in value.split(",") if part.strip()]
        for field_name in _BOOL_FIELDS:
            value = data.get(field_name)
            if isinstance(value, str):
                data[field_name] = value.strip().casefold() in {"1", "true", "yes", "si", "sí"}
        if "rating" in data:
            data["rating"] = int(data["rating"])
        if "schema_version" in data:
            data["schema_version"] = int(data["schema_version"])
        return Document(**data)

    @staticmethod
    def _csv_row(document: Document) -> dict[str, str]:
        row = document.to_dict()
        for field_name in _LIST_FIELDS:
            row[field_name] = json.dumps(row[field_name], ensure_ascii=False)
        for field_name in _BOOL_FIELDS:
            row[field_name] = "true" if row[field_name] else "false"
        return row

    @staticmethod
    def _write_text_document(stream, document: Document, *, markdown: bool) -> None:
        heading = "#" if markdown else ""
        separator = "\n\n" if markdown else "\n" + ("=" * 72) + "\n"
        stream.write(f"{heading} {document.title}\n" if markdown else f"{document.title}\n")
        stream.write(f"Categoría: {document.category} | Tipo: {document.content_type}\n")
        if document.tags:
            stream.write(f"Etiquetas: {', '.join(document.tags)}\n")
        for field_name, caption in (
            ("problem", "Incidencia"),
            ("prompt", "Prompt original"),
            ("response", "Respuesta"),
            ("solution", "Solución"),
            ("observations", "Observaciones"),
        ):
            content = getattr(document, field_name)
            if content:
                stream.write(f"\n## {caption}\n\n" if markdown else f"\n{caption}:\n")
                stream.write(content.rstrip() + "\n")
        stream.write(separator)
