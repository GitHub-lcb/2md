import unittest
from pathlib import Path
from unittest import mock

import markitdown_gui as app


class FakeResult:
    text_content = "# Converted"


class FakeConverter:
    def __init__(self):
        self.paths = []

    def convert(self, path):
        self.paths.append(path)
        return FakeResult()


class FakeDoclingDocument:
    def export_to_markdown(self):
        return "| A | B |\n|---|---|\n| 1 | 2 |"


class FakeDoclingResult:
    document = FakeDoclingDocument()


class FakeDoclingConverter:
    def __init__(self, should_fail=False):
        self.paths = []
        self.should_fail = should_fail

    def convert(self, path):
        self.paths.append(path)
        if self.should_fail:
            raise RuntimeError("docling failed")
        return FakeDoclingResult()


class FakePdfTable:
    def __init__(self, rows, bbox=(0, 20, 100, 60)):
        self.rows = rows
        self.bbox = bbox

    def extract(self):
        return self.rows


class FakePdfCrop:
    def __init__(self, text):
        self.text = text

    def extract_text(self, **kwargs):
        return self.text


class FakePdfPage:
    def __init__(self, tables, text="", cropped_texts=None):
        self.tables = tables
        self.text = text
        self.cropped_texts = list(cropped_texts or [])
        self.width = 100
        self.height = 100

    def find_tables(self, table_settings=None):
        return [FakePdfTable(table) for table in self.tables]

    def extract_tables(self, table_settings=None):
        return self.tables

    def extract_text(self, **kwargs):
        return self.text

    def crop(self, bbox):
        text = self.cropped_texts.pop(0) if self.cropped_texts else ""
        return FakePdfCrop(text)


class FakePdf:
    def __init__(self, pages):
        self.pages = pages

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False


class FakePdfPlumber:
    def __init__(self, pages):
        self.pages = pages
        self.paths = []

    def open(self, path):
        self.paths.append(path)
        return FakePdf(self.pages)


class MarkitdownGuiCoreTests(unittest.TestCase):
    def test_output_path_uses_source_stem_when_output_dir_given(self):
        source = Path("C:/docs/report.final.pdf")
        output_dir = Path("C:/out")

        self.assertEqual(
            app.build_output_path(source, output_dir),
            Path("C:/out/report.final.md"),
        )

    def test_output_path_defaults_next_to_source(self):
        source = Path("C:/docs/report.pdf")

        self.assertEqual(app.build_output_path(source, None), Path("C:/docs/report.md"))

    def test_dependency_check_reports_missing_package(self):
        with mock.patch.object(app.importlib.util, "find_spec", return_value=None):
            self.assertFalse(app.is_markitdown_installed())

    def test_docling_dependency_check_reports_present_package(self):
        with mock.patch.object(app.importlib.util, "find_spec", return_value=object()):
            self.assertTrue(app.is_docling_installed())

    def test_markdown_table_escapes_cells_and_normalizes_width(self):
        markdown = app.table_to_markdown(
            [
                ["名称", "说明"],
                ["warehouseCode", "仓库|代码"],
                ["remark"],
            ]
        )

        self.assertEqual(
            markdown,
            "| 名称 | 说明 |\n| --- | --- |\n| warehouseCode | 仓库\\|代码 |\n| remark |  |",
        )

    def test_convert_file_writes_markdown_text(self):
        converter = FakeConverter()
        source = Path("C:/in/sample.pdf")
        output_dir = Path("C:/out")

        with (
            mock.patch.object(Path, "mkdir") as mkdir,
            mock.patch.object(Path, "write_text") as write_text,
        ):
            output_path = app.convert_file(source, output_dir, converter)

        self.assertEqual(output_path, output_dir / "sample.md")
        mkdir.assert_called_once_with(parents=True, exist_ok=True)
        write_text.assert_called_once_with("# Converted", encoding="utf-8")
        self.assertEqual(converter.paths, [source])

    def test_convert_pdf_with_docling_writes_exported_markdown(self):
        converter = FakeDoclingConverter()
        source = Path("C:/in/table.pdf")
        output_dir = Path("C:/out")

        with (
            mock.patch.object(Path, "mkdir"),
            mock.patch.object(Path, "write_text") as write_text,
        ):
            output_path = app.convert_with_docling(source, output_dir, converter)

        self.assertEqual(output_path, output_dir / "table.md")
        write_text.assert_called_once_with("| A | B |\n|---|---|\n| 1 | 2 |", encoding="utf-8")
        self.assertEqual(converter.paths, [source])

    def test_auto_conversion_uses_docling_for_pdf(self):
        markitdown_converter = FakeConverter()
        docling_converter = FakeDoclingConverter()
        source = Path("C:/in/table.pdf")

        with (
            mock.patch.object(Path, "mkdir"),
            mock.patch.object(Path, "write_text") as write_text,
        ):
            app.convert_file_auto(source, None, markitdown_converter, docling_converter)

        write_text.assert_called_once_with("| A | B |\n|---|---|\n| 1 | 2 |", encoding="utf-8")
        self.assertEqual(markitdown_converter.paths, [])
        self.assertEqual(docling_converter.paths, [source])

    def test_auto_conversion_falls_back_to_markitdown_when_docling_fails(self):
        markitdown_converter = FakeConverter()
        docling_converter = FakeDoclingConverter(should_fail=True)
        source = Path("C:/in/table.pdf")

        with (
            mock.patch.object(Path, "mkdir"),
            mock.patch.object(Path, "write_text") as write_text,
        ):
            output_path, engine = app.convert_file_auto(source, None, markitdown_converter, docling_converter)

        self.assertEqual(output_path, Path("C:/in/table.md"))
        self.assertEqual(engine, "MarkItDown fallback")
        write_text.assert_called_once_with("# Converted", encoding="utf-8")

    def test_convert_pdf_with_pdfplumber_tables_keeps_surrounding_text(self):
        pdfplumber_module = FakePdfPlumber(
            [
                FakePdfPage(
                    [
                        [
                            ["名称", "位置", "类型"],
                            ["body", "body", "object"],
                            ["» outNoticeId", "body", "string"],
                        ]
                    ],
                    cropped_texts=["请求参数", "响应示例"],
                )
            ]
        )

        with (
            mock.patch.object(Path, "mkdir"),
            mock.patch.object(Path, "write_text") as write_text,
        ):
            output_path = app.convert_with_pdfplumber_tables(
                Path("C:/in/api.pdf"),
                Path("C:/out"),
                pdfplumber_module,
            )

        self.assertEqual(output_path, Path("C:/out/api.md"))
        write_text.assert_called_once_with(
            "## Page 1\n\n请求参数\n\n| 名称 | 位置 | 类型 |\n| --- | --- | --- |\n| body | body | object |\n| » outNoticeId | body | string |\n\n响应示例",
            encoding="utf-8",
        )

    def test_auto_conversion_uses_pdfplumber_before_docling_for_pdf_tables(self):
        markitdown_converter = FakeConverter()
        docling_converter = FakeDoclingConverter()
        pdfplumber_module = FakePdfPlumber(
            [FakePdfPage([[["名称", "说明"], ["body", "主档"]]])]
        )

        with (
            mock.patch.object(Path, "mkdir"),
            mock.patch.object(Path, "write_text"),
        ):
            output_path, engine = app.convert_file_auto(
                Path("C:/in/api.pdf"),
                None,
                markitdown_converter,
                docling_converter,
                pdfplumber_module,
            )

        self.assertEqual(output_path, Path("C:/in/api.md"))
        self.assertEqual(engine, "pdfplumber tables")
        self.assertEqual(markitdown_converter.paths, [])
        self.assertEqual(docling_converter.paths, [])


if __name__ == "__main__":
    unittest.main()
