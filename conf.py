# Configuration file for the Sphinx documentation builder.
#
# For the full list of built-in configuration values, see the documentation:
# https://www.sphinx-doc.org/en/master/usage/configuration.html

# -- Project information -----------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#project-information

project = 'Linux Reference'
copyright = '2024, Xiang Wang'
author = 'Xiang Wang'

# -- General configuration ---------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#general-configuration

extensions = [
        "myst_parser",
        "sphinx_design",
        "sphinx.ext.todo",
        "sphinx.ext.autodoc",
        # "sphinxmermaid",
        "sphinxcontrib.mermaid",
        ]

templates_path = ['_templates']
exclude_patterns = [
        '_build',
        '.DS_Store',
        '.git',
        'Thumbs.db',
        "node_modules",
        ".venv",
        # 仓库元信息，不是文档
        "CLAUDE.md",
        "TODO.md",
        "**/AGENTS.md",
        ]

language = 'zh_CN'

# -- Options for HTML output -------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#options-for-html-output

html_theme = 'sphinx_rtd_theme'
html_theme_options = {
    # 目录层级是「首页 → 主题 README → 分类 README → 文章」四层，
    # 默认 4 会把当前文章的页内标题挤掉，放宽到 5
    'navigation_depth': 5,
    # 左侧目录默认折叠，只展开当前所在分支，避免一打开就铺满整屏
    'collapse_navigation': True,
}
html_static_path = ['_static']
html_extra_path = ['e8e67f31d2c9d913227f6df4b430bf6b.txt']  # 微信验证文件，构建时拷贝到输出根目录
source_suffix = {
    ".rst": "restructuredtext",
    ".md": "markdown",
}
myst_heading_anchors = 7
myst_enable_extensions = [
        "attrs_inline",  # 给元素添加属性,比如图片宽度
        "colon_fence",
        "strikethrough",
        "tasklist",
]
html_css_files = [
        "custom.css"
        ]
mermaid_version = "12.0.0"
mermaid_use_local = "/_static/node_modules/mermaid/dist/mermaid.esm.min.mjs"
mermaid_elk_use_local = "/_static/node_modules/@mermaid-js/layout-elk/dist/mermaid-layout-elk.esm.min.mjs"
d3_use_local = "/_static/node_modules/d3/dist/d3.min.js"
mermaid_d3_zoom = True
todo_include_todos = True
latex_use_xindy = True
smartquotes = True
suppress_warnings = [
    "myst.header",
    "myst.xref_missing",
    "myst.not_included",
    "toc.not_included",
]
