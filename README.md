# Document to Markdown GUI

一个用 Python 标准库 `tkinter` 封装的图形界面工具。

PDF 会先使用 `pdfplumber` 尝试抽取真实 Markdown 表格，适合接口文档、参数表这类网格表；如果抽不到表，再使用 Docling；如果 Docling 转换失败，并且已安装 MarkItDown，会自动回退到 MarkItDown。非 PDF 文件继续使用 MarkItDown。

## 安装依赖

推荐同时安装两个引擎：

```powershell
pip install pdfplumber
pip install docling
pip install "markitdown[all]"
```

只想先试 PDF 表格效果，也可以只安装：

```powershell
pip install pdfplumber
pip install docling
```

## 启动

在本目录的上一级执行：

```powershell
python -m markitdown_gui.app
```

或者进入本目录后执行：

```powershell
python app.py
```

## 使用

1. 点击“选择文件”，可一次选择多个文档。
2. 点击“选择输出目录”，可指定所有 Markdown 文件的输出位置；不选择时会输出到源文件旁边。
3. 点击“开始转换”。
4. 日志区域会显示每个文件使用的引擎和转换结果。

输出文件名使用源文件名，仅后缀改为 `.md`。
