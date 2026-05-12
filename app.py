import importlib.util
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk


SUPPORTED_FILE_TYPES = (
    ("Supported documents", "*.pdf *.docx *.pptx *.xlsx *.html *.htm *.csv *.json *.xml *.epub *.txt *.md *.zip"),
    ("PDF files", "*.pdf"),
    ("Word documents", "*.docx"),
    ("PowerPoint files", "*.pptx"),
    ("Excel files", "*.xlsx"),
    ("Web files", "*.html *.htm"),
    ("Text data", "*.csv *.json *.xml *.txt *.md"),
    ("All files", "*.*"),
)


def is_package_installed(package_name: str) -> bool:
    return importlib.util.find_spec(package_name) is not None


def is_markitdown_installed() -> bool:
    return is_package_installed("markitdown")


def is_docling_installed() -> bool:
    return is_package_installed("docling")


def is_pdfplumber_installed() -> bool:
    return is_package_installed("pdfplumber")


def is_pdf(source_path: Path) -> bool:
    return source_path.suffix.lower() == ".pdf"


def build_output_path(source_path: Path, output_dir: Path | None) -> Path:
    target_dir = output_dir if output_dir else source_path.parent
    return target_dir / f"{source_path.stem}.md"


def write_markdown_output(source_path: Path, output_dir: Path | None, markdown_text: str) -> Path:
    output_path = build_output_path(source_path, output_dir)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(markdown_text, encoding="utf-8")
    return output_path


def convert_with_markitdown(source_path: Path, output_dir: Path | None, converter) -> Path:
    result = converter.convert(source_path)
    return write_markdown_output(source_path, output_dir, result.text_content)


def convert_with_docling(source_path: Path, output_dir: Path | None, converter) -> Path:
    result = converter.convert(source_path)
    markdown_text = result.document.export_to_markdown()
    return write_markdown_output(source_path, output_dir, markdown_text)


def clean_table_cell(value) -> str:
    if value is None:
        return ""
    return " ".join(str(value).replace("\n", " ").split()).replace("|", "\\|")


def table_to_markdown(rows) -> str:
    cleaned_rows = []
    max_width = 0

    for row in rows:
        cleaned_row = [clean_table_cell(cell) for cell in row]
        if any(cleaned_row):
            cleaned_rows.append(cleaned_row)
            max_width = max(max_width, len(cleaned_row))

    if len(cleaned_rows) < 2 or max_width < 2:
        return ""

    normalized_rows = [row + [""] * (max_width - len(row)) for row in cleaned_rows]
    header = normalized_rows[0]
    body = normalized_rows[1:]

    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(["---"] * max_width) + " |",
    ]
    lines.extend("| " + " | ".join(row) + " |" for row in body)
    return "\n".join(lines)


def get_pdf_table_settings() -> dict:
    return {
        "vertical_strategy": "lines",
        "horizontal_strategy": "lines",
        "snap_tolerance": 3,
        "join_tolerance": 3,
        "intersection_tolerance": 5,
        "text_x_tolerance": 2,
        "text_y_tolerance": 2,
    }


def extract_region_text(page, top: float, bottom: float) -> str:
    if bottom <= top:
        return ""

    crop = page.crop((0, top, page.width, bottom))
    return (crop.extract_text(x_tolerance=2, y_tolerance=2) or "").strip()


def extract_pdf_mixed_markdown(source_path: Path, pdfplumber_module) -> str:
    table_settings = {
        **get_pdf_table_settings(),
    }
    chunks = []

    with pdfplumber_module.open(str(source_path)) as pdf:
        for page_index, page in enumerate(pdf.pages, start=1):
            page_chunks = []

            try:
                tables = page.find_tables(table_settings=table_settings)
            except Exception:
                tables = []

            for table_index, table in enumerate(tables or [], start=1):
                top = table.bbox[1]
                bottom = table.bbox[3]

                previous_bottom = 0 if table_index == 1 else tables[table_index - 2].bbox[3]
                before_text = extract_region_text(page, previous_bottom, top)
                if before_text:
                    page_chunks.append(before_text)

                markdown_table = table_to_markdown(table.extract())
                if markdown_table:
                    page_chunks.append(markdown_table)

                if table_index == len(tables):
                    after_text = extract_region_text(page, bottom, page.height)
                    if after_text:
                        page_chunks.append(after_text)

            if not page_chunks:
                page_text = (page.extract_text(x_tolerance=2, y_tolerance=2) or "").strip()
                if page_text:
                    page_chunks.append(page_text)

            if page_chunks:
                chunks.append(f"## Page {page_index}\n\n" + "\n\n".join(page_chunks))

    return "\n\n".join(chunks)


def convert_with_pdfplumber_tables(source_path: Path, output_dir: Path | None, pdfplumber_module) -> Path:
    markdown_text = extract_pdf_mixed_markdown(source_path, pdfplumber_module)
    if not markdown_text.strip():
        raise RuntimeError("pdfplumber did not find extractable text or tables.")
    return write_markdown_output(source_path, output_dir, markdown_text)


def convert_file(source_path: Path, output_dir: Path | None, converter) -> Path:
    return convert_with_markitdown(source_path, output_dir, converter)


def convert_file_auto(
    source_path: Path,
    output_dir: Path | None,
    markitdown_converter,
    docling_converter,
    pdfplumber_module=None,
):
    if is_pdf(source_path) and pdfplumber_module is not None:
        try:
            return convert_with_pdfplumber_tables(source_path, output_dir, pdfplumber_module), "pdfplumber tables"
        except Exception:
            pass

    if is_pdf(source_path) and docling_converter is not None:
        try:
            return convert_with_docling(source_path, output_dir, docling_converter), "Docling"
        except Exception:
            if markitdown_converter is None:
                raise
            return convert_with_markitdown(source_path, output_dir, markitdown_converter), "MarkItDown fallback"

    if markitdown_converter is None:
        raise RuntimeError("MarkItDown is required for non-PDF files.")

    return convert_with_markitdown(source_path, output_dir, markitdown_converter), "MarkItDown"


def create_markitdown_converter():
    from markitdown import MarkItDown

    return MarkItDown()


def create_docling_converter():
    from docling.document_converter import DocumentConverter

    return DocumentConverter()


def load_pdfplumber_module():
    import pdfplumber

    return pdfplumber


class MarkItDownGui(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Document to Markdown")
        self.geometry("820x540")
        self.minsize(720, 480)

        self.selected_files: list[Path] = []
        self.output_dir: Path | None = None
        self.log_queue: queue.Queue[str] = queue.Queue()
        self.worker: threading.Thread | None = None

        self._build_ui()
        self._check_dependency()
        self.after(100, self._drain_log_queue)

    def _build_ui(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        toolbar = ttk.Frame(self, padding=12)
        toolbar.grid(row=0, column=0, sticky="ew")
        toolbar.columnconfigure(3, weight=1)

        self.pick_files_button = ttk.Button(toolbar, text="选择文件", command=self.pick_files)
        self.pick_files_button.grid(row=0, column=0, padx=(0, 8))

        self.pick_output_button = ttk.Button(toolbar, text="选择输出目录", command=self.pick_output_dir)
        self.pick_output_button.grid(row=0, column=1, padx=(0, 8))

        self.clear_button = ttk.Button(toolbar, text="清空", command=self.clear_files)
        self.clear_button.grid(row=0, column=2, padx=(0, 8))

        self.convert_button = ttk.Button(toolbar, text="开始转换", command=self.start_conversion)
        self.convert_button.grid(row=0, column=4)

        self.status_var = tk.StringVar(value="请选择要转换的文件")
        ttk.Label(self, textvariable=self.status_var, padding=(12, 0, 12, 8)).grid(row=1, column=0, sticky="ew")

        main = ttk.PanedWindow(self, orient=tk.VERTICAL)
        main.grid(row=2, column=0, sticky="nsew", padx=12, pady=(0, 12))

        file_frame = ttk.LabelFrame(main, text="文件")
        file_frame.columnconfigure(0, weight=1)
        file_frame.rowconfigure(0, weight=1)
        main.add(file_frame, weight=1)

        self.file_list = tk.Listbox(file_frame, height=8, activestyle="none")
        self.file_list.grid(row=0, column=0, sticky="nsew", padx=(8, 0), pady=8)

        file_scroll = ttk.Scrollbar(file_frame, orient=tk.VERTICAL, command=self.file_list.yview)
        file_scroll.grid(row=0, column=1, sticky="ns", padx=(0, 8), pady=8)
        self.file_list.configure(yscrollcommand=file_scroll.set)

        log_frame = ttk.LabelFrame(main, text="日志")
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
        main.add(log_frame, weight=2)

        self.log_text = tk.Text(log_frame, height=12, wrap="word", state="disabled")
        self.log_text.grid(row=0, column=0, sticky="nsew", padx=(8, 0), pady=8)

        log_scroll = ttk.Scrollbar(log_frame, orient=tk.VERTICAL, command=self.log_text.yview)
        log_scroll.grid(row=0, column=1, sticky="ns", padx=(0, 8), pady=8)
        self.log_text.configure(yscrollcommand=log_scroll.set)

    def _check_dependency(self):
        markitdown_ok = is_markitdown_installed()
        docling_ok = is_docling_installed()

        if docling_ok:
            self.log("已检测到 Docling：PDF 将优先使用 Docling 转换。")
        else:
            self.log('未检测到 Docling。安装命令：pip install docling')

        if is_pdfplumber_installed():
            self.log("已检测到 pdfplumber：PDF 会先尝试专用表格抽取。")
        else:
            self.log("未检测到 pdfplumber：PDF 表格抽取能力会弱一些。安装命令：pip install pdfplumber")

        if markitdown_ok:
            self.log("已检测到 MarkItDown：非 PDF 文件将使用 MarkItDown 转换。")
        else:
            self.log('未检测到 MarkItDown。安装命令：pip install "markitdown[all]"')

        if not markitdown_ok and not docling_ok:
            messagebox.showwarning(
                "缺少依赖",
                '请至少安装一个转换引擎：\n\npip install docling\npip install "markitdown[all]"',
            )

    def pick_files(self):
        paths = filedialog.askopenfilenames(title="选择要转换的文件", filetypes=SUPPORTED_FILE_TYPES)
        if not paths:
            return

        existing = set(self.selected_files)
        for raw_path in paths:
            path = Path(raw_path)
            if path not in existing:
                self.selected_files.append(path)
                existing.add(path)

        self.refresh_file_list()

    def pick_output_dir(self):
        path = filedialog.askdirectory(title="选择 Markdown 输出目录")
        if not path:
            return

        self.output_dir = Path(path)
        self.status_var.set(f"输出目录：{self.output_dir}")
        self.log(f"输出目录设置为：{self.output_dir}")

    def clear_files(self):
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("正在转换", "转换过程中不能清空文件列表。")
            return

        self.selected_files.clear()
        self.refresh_file_list()
        self.status_var.set("请选择要转换的文件")

    def refresh_file_list(self):
        self.file_list.delete(0, tk.END)
        for path in self.selected_files:
            self.file_list.insert(tk.END, str(path))
        self.status_var.set(f"已选择 {len(self.selected_files)} 个文件")

    def start_conversion(self):
        if self.worker and self.worker.is_alive():
            return

        if not self.selected_files:
            messagebox.showinfo("没有文件", "请先选择一个或多个文件。")
            return

        if not is_markitdown_installed() and not is_docling_installed():
            messagebox.showwarning("缺少依赖", '请先安装：pip install docling 或 pip install "markitdown[all]"')
            return

        self._set_busy(True)
        self.worker = threading.Thread(target=self._convert_selected_files, daemon=True)
        self.worker.start()

    def _convert_selected_files(self):
        try:
            markitdown_converter = None
            docling_converter = None
            pdfplumber_module = None

            if is_markitdown_installed():
                markitdown_converter = create_markitdown_converter()
            if is_docling_installed():
                docling_converter = create_docling_converter()
            if is_pdfplumber_installed():
                pdfplumber_module = load_pdfplumber_module()

            total = len(self.selected_files)
            self.log(f"开始转换 {total} 个文件...")

            for index, source_path in enumerate(self.selected_files, start=1):
                try:
                    self.log(f"[{index}/{total}] 转换：{source_path}")
                    output_path, engine = convert_file_auto(
                        source_path,
                        self.output_dir,
                        markitdown_converter,
                        docling_converter,
                        pdfplumber_module,
                    )
                    self.log(f"成功（{engine}）：{output_path}")
                except Exception as exc:
                    self.log(f"失败：{source_path}\n  {type(exc).__name__}: {exc}")

            self.log("转换完成。")
        finally:
            self.log_queue.put("__DONE__")

    def _set_busy(self, busy: bool):
        state = tk.DISABLED if busy else tk.NORMAL
        self.pick_files_button.configure(state=state)
        self.pick_output_button.configure(state=state)
        self.clear_button.configure(state=state)
        self.convert_button.configure(state=state)
        self.status_var.set("正在转换..." if busy else f"已选择 {len(self.selected_files)} 个文件")

    def log(self, message: str):
        self.log_queue.put(message)

    def _append_log(self, message: str):
        self.log_text.configure(state="normal")
        self.log_text.insert(tk.END, message + "\n")
        self.log_text.see(tk.END)
        self.log_text.configure(state="disabled")

    def _drain_log_queue(self):
        while True:
            try:
                message = self.log_queue.get_nowait()
            except queue.Empty:
                break

            if message == "__DONE__":
                self._set_busy(False)
            else:
                self._append_log(message)

        self.after(100, self._drain_log_queue)


def main():
    app = MarkItDownGui()
    app.mainloop()


if __name__ == "__main__":
    main()
