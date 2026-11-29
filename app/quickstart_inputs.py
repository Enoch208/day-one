"""Run a bounded input through one pinned SDK and export the same operation."""
import io
import zipfile

import yaml
from markdown_it import MarkdownIt


def run(sdk, value):
    if sdk == "pyyaml":
        source = yaml.safe_dump(value.splitlines(), allow_unicode=True)
        return repr(yaml.safe_load(source)), (
            "import yaml\n\n"
            f"document = {source!r}\n"
            "print(repr(yaml.safe_load(document)))\n"
        )
    return MarkdownIt().render(value), (
        "import sys\nfrom pathlib import Path\n\n"
        "root = Path(__file__).resolve().parent\n"
        'sys.path[:0] = [str(path) for path in sorted(root.glob("*.whl"))]\n'
        "from markdown_it import MarkdownIt\n\n"
        f"document = {value!r}\n"
        "print(MarkdownIt().render(document), end='')\n"
    )


def export(starter, program):
    stream = io.BytesIO(starter)
    with zipfile.ZipFile(stream, "a") as bundle:
        bundle.writestr(zipfile.ZipInfo("my_example.py"), program.encode(), compress_type=zipfile.ZIP_DEFLATED)
    return stream.getvalue()
