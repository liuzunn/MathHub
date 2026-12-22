# AI service dependency notices

- FastAPI — MIT: https://github.com/fastapi/fastapi
- pypdf — BSD-3-Clause: https://github.com/py-pdf/pypdf/blob/main/LICENSE
- python-docx — MIT: https://github.com/python-openxml/python-docx/blob/master/LICENSE
- python-pptx — MIT: https://github.com/scanny/python-pptx
- NumPy — BSD-3-Clause: https://github.com/numpy/numpy/blob/main/LICENSE.txt
- pandas — BSD-3-Clause: https://github.com/pandas-dev/pandas/blob/main/LICENSE
- openpyxl — MIT: https://foss.heptapod.net/openpyxl/openpyxl/-/blob/branch/default/LICENCE.rst
- Chroma — Apache-2.0: https://github.com/chroma-core/chroma

Dependencies are installed from `requirements.txt`; review their upstream license files when changing versions or adding packages. `requirements-parser.txt` intentionally stays free of numeric dependencies (numpy/pandas/openpyxl) so parser-only environments and tests keep working.
