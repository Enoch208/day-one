"""Build immutable Python examples from an upstream documentation snapshot."""
import ast
import doctest
import io
import re
import shlex
import zipfile
from dataclasses import dataclass, replace
from urllib.parse import urlsplit
from html.parser import HTMLParser
from markdown_it import MarkdownIt

from app.docs_ingestion.fetch import ReviewError, canonical_url
from app.docs_ingestion.review import Candidate, make_plan

# These two projects publish their tutorials on their own canonical hosts.
OFFICIAL = {"pyyaml.org", "gymnasium.farama.org", "docs.python.org", "github.com", "pypi.org"}
PACKAGE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,90}(?:\[[A-Za-z0-9_,.-]+\])?(?:==[A-Za-z0-9.+!-]+)?")
NO_OUTPUT = "ran without errors, no documented output to compare"


def allowed_url(value, library_docs=()):
    url = canonical_url(value)
    host = urlsplit(url).hostname
    if not (host in OFFICIAL or host.endswith(".readthedocs.io") or
            host.startswith("docs.") and host in library_docs):
        raise ReviewError("Use an allowlisted official library documentation host")
    return url


@dataclass(frozen=True)
class Step:
    source: str
    interactive: bool
    expected: str | None


@dataclass(frozen=True)
class Example:
    steps: tuple[Step, ...]
    packages: tuple[str, ...]
    anchors: tuple[int, ...]
    snapshot: str
    baseline_source: str = ""
    extras: tuple[str, ...] = ()
    source_url: str = ""

    def with_setup(self, setup, source_url):
        return replace(
            self, packages=tuple(dict.fromkeys([*setup["packages"], *self.packages])),
            baseline_source=setup["source"], extras=tuple(setup["extras"]), source_url=source_url,
        )

    def script(self, count=None):
        # Use interactive display semantics only for expressions printed by a >>> prompt.
        parts = []
        for step in self.steps[:count]:
            if step.interactive:
                parts.append(f"exec(compile({step.source!r}, '<quickstart>', 'single'))")
            else:
                parts.append(step.source)
        return "\n".join(parts) + "\n"

    def checks(self):
        # Replaying a prefix preserves the state of a transcript. A separate
        # process lets the supervisor compare each output without trusting markers
        # printed by documentation code or exposing expected values to the guest.
        return [i for i,step in enumerate(self.steps,1) if step.expected is not None or i == len(self.steps)]

    def verdict(self, code, output, changed=False):
        if code != 0:
            return "FAILED"
        expected = [s.expected for s in self.steps if s.expected is not None]
        if not expected:
            return NO_OUTPUT
        if output != "".join(expected):
            return "OUTPUT MISMATCH"
        return "FIXED" if changed else "PASS"


def checked_python(source):
    if len(source) > 16384 or len(source.splitlines()) > 250:
        raise ReviewError("Python block exceeds the example limit")
    try:
        nodes = list(ast.walk(ast.parse(source)))
    except (SyntaxError, RecursionError, ValueError) as error:
        raise ReviewError("This block is not a supported Python 3 example") from error
    if not nodes or len(nodes) > 2000:
        raise ReviewError("Example is too complex")
    credential_markers = {"api_key", "token", "password", "access_token"}
    if any(isinstance(node, ast.keyword) and node.arg in credential_markers or
           isinstance(node, ast.Constant) and isinstance(node.value, str) and
           re.fullmatch(r"(?:[A-Z][A-Z0-9]*_)*(?:API_KEY|ACCESS_TOKEN|PASSWORD)", node.value)
           for node in nodes):
        raise ReviewError("This example requires credentials")
    # Early explanations for common unsupported guides. Isolation is enforced on the Rookie.
    restricted = (
        ({"openai", "anthropic", "boto3"}, "This service client requires external access or credentials"),
        ({"socket", "requests", "httpx", "urllib"}, "This example requests network access to an external service"),
        ({"tkinter", "pygame", "selenium", "webbrowser"}, "This example uses an unsupported GUI or browser library"),
        ({"os", "sys", "subprocess", "ctypes", "multiprocessing"}, "This example requests restricted system or process access"),
    )
    for node in nodes:
        if isinstance(node, ast.While) and isinstance(node.test, ast.Constant) and node.test.value:
            raise ReviewError("This example contains an unbounded loop")
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
            a, b = (getattr(part, "value", None) for part in (node.left, node.right))
            if (isinstance(a, (str, bytes)) and type(b) is int and len(a)*b > 512*1024 or
                    isinstance(b, (str, bytes)) and type(a) is int and len(b)*a > 512*1024):
                raise ReviewError("This example exceeds the output limit")
        imports = ([a.name for a in node.names] if isinstance(node, ast.Import)
                   else [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
        modules = {name.split(".")[0] for name in imports}
        for restricted_modules, reason in restricted:
            if modules & restricted_modules:
                raise ReviewError(reason)
        if isinstance(node, ast.Name) and node.id in {"SystemExit", "exit", "quit"}:
            raise ReviewError("This example can exit before the selected steps finish")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"input", "exec", "eval", "__import__"}:
            raise ReviewError("This example requires interactive input or dynamic code")
    return nodes


@dataclass(frozen=True)
class DocumentBlock:
    text: str
    expected: str | None = None
    reason: str = ""
    shell: bool = False


class BlockContext(HTMLParser):
    """Capture prose between code blocks and language hints from common docs renderers."""
    def __init__(self):
        super().__init__()
        self.stack = []
        self.between = []
        self.contexts = []

    def handle_starttag(self, tag, attrs):
        if len(self.stack) > 128:
            raise ReviewError("Documentation markup is too deeply nested")
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        langs = [m[1] for c in classes if (m := re.fullmatch(r"(?:language|highlight)-([a-z0-9+_-]+)", c))]
        lang = next(iter(langs), self.stack[-1][1] if self.stack else "")
        if tag not in {"br","hr","img","input","meta","link","source","wbr","area","base","embed","param","track","col"}:
            self.stack.append((tag,lang))
        if tag == "pre":
            self.contexts.append((" ".join(self.between)[-500:],lang))
            self.between.clear()
        elif tag == "code" and lang and self.contexts and any(t=="pre" for t,_ in self.stack):
            self.contexts[-1] = (self.contexts[-1][0],lang)

    def handle_endtag(self, tag):
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:
                del self.stack[i:]
                break

    def handle_data(self, text):
        if not any(t in {"pre","script","style","template","head"} for t,_ in self.stack):
            self.between.append(text)


def with_context(snapshot, texts):
    source = snapshot.data.decode("utf-8-sig")
    if snapshot.media in {"text/html","application/xhtml+xml"}:
        parser=BlockContext()
        parser.feed(source)
        contexts=parser.contexts
    else:
        contexts=[]
        gap=[]
        for token in MarkdownIt("commonmark").parse(source):
            if token.type in {"fence","code_block"}:
                contexts.append((" ".join(gap)[-500:],token.info.strip().lower()))
                gap.clear()
            elif token.type=="inline":
                gap.append(token.content)
    if len(contexts)!=len(texts):
        raise ReviewError("Could not identify the source context for every code block")
    blocks=[]
    for i,(gap,lang) in enumerate(contexts):
        block=DocumentBlock(texts[i])
        if i and (lang in {"output","stdout"} or re.search(r"(?:output|prints?|produces?|displays?|gives?)\s*[:.]?\s*$",gap,re.I)):
            previous=blocks[-1]
            if not previous.reason and previous.expected is None:
                blocks[-1]=replace(previous,expected=texts[i].rstrip("\n")+"\n")
            block=replace(block,reason="Documented output for the preceding block")
        elif lang in {"sh", "shell", "bash", "console"}:
            block = replace(block, shell=True)
        elif lang and lang not in {"python","python3","py","pycon","ipython3","default","none","text","plaintext"}:
            block=replace(block,reason="This block is not Python")
        blocks.append(block)
    return blocks


def parse_block(block):
    expected = None
    if isinstance(block, DocumentBlock):
        if block.reason:
            raise ReviewError(block.reason)
        text, expected = block.text, block.expected
    else:
        text = block
    text = text.strip("\n")
    install = re.fullmatch(r"(?:\$ )?(?:python(?:3)? -m )?pip(?:3)? install ([^\n]+)", text.strip())
    if install:
        try:
            names = shlex.split(install[1])
        except ValueError as error:
            raise ReviewError("Invalid quoting in the documented install command") from error
        if not names or len(names) > 8 or not all(PACKAGE.fullmatch(n) for n in names):
            raise ReviewError("Only named PyPI wheel requirements are supported")
        return (), tuple(names)
    if isinstance(block, DocumentBlock) and block.shell:
        raise ReviewError("Only a documented pip install is supported in a shell block")
    if text.lstrip().startswith(">>> "):
        try:
            # Some tutorials separate the last prompt and its printed value by a blank line.
            text = re.sub(r"(?m)^((?:>>> |\.\.\. )[^\n]*)\n\n(?=[^\n> ])", r"\1\n", text)
            parsed = doctest.DocTestParser().parse(text)
        except (ValueError, RecursionError) as error:
            raise ReviewError("Unsupported interactive transcript") from error
        if any(isinstance(item, str) and item.strip() for item in parsed):
            raise ReviewError("The transcript contains unpaired text")
        steps = []
        for item in parsed:
            if isinstance(item, str):
                continue
            if item.options or item.exc_msg or "<BLANKLINE>" in item.want or "# doctest:" in item.source:
                raise ReviewError("This transcript requires non-literal output checking")
            checked_python(item.source)
            steps.append(Step(item.source, True, item.want or None))
        if not steps:
            raise ReviewError("Empty transcript")
        if expected is not None:
            if any(step.expected is not None for step in steps):
                raise ReviewError("This transcript has two sources of documented output")
            steps[-1] = replace(steps[-1], expected=expected)
        return tuple(steps), ()
    nodes = checked_python(text)
    if all(isinstance(n, (ast.Module, ast.Expr, ast.Constant, ast.Load, ast.Name)) for n in nodes):
        raise ReviewError("No executable Python example found")
    if re.search(r"(?im)^\s*#\s*(?:expected )?output\s*:",text):
        raise ReviewError("Inline output annotations need an unambiguous transcript")
    return (Step(text, False, expected),), ()


def inspect(snapshot, docs_hosts=()):
    for url in snapshot.urls:
        allowed_url(url, docs_hosts)
    plan = make_plan(Candidate(url=snapshot.urls[0], goal="Run the selected documented Python example"),
                     "Compare with documented output", snapshot)
    return with_context(snapshot, [block["text"] for block in plan["examples"]]), plan["source_sha256"]


def select(blocks, anchors, digest):
    if (not anchors or len(anchors) > 12 or any(type(i) is not int or not 1 <= i <= len(blocks) for i in anchors)
            or sorted(set(anchors)) != list(anchors)):
        raise ReviewError("Select up to twelve distinct blocks in documentation order")
    steps, packages = [], []
    for i in anchors:
        parsed, requirements = parse_block(blocks[i - 1])
        steps.extend(parsed)
        packages.extend(requirements)
    if not steps or len(steps) > 60 or len(packages) > 12:
        raise ReviewError("Choose a bounded example containing at least one Python step")
    return Example(tuple(steps), tuple(dict.fromkeys(packages)), tuple(anchors), digest)


def patch(example, proposal):
    if not isinstance(proposal, dict):
        raise ReviewError("Invalid repair")
    if set(proposal) == {"action", "package"} and proposal["action"] == "install":
        name = proposal["package"]
        if not isinstance(name, str) or not PACKAGE.fullmatch(name) or name in example.packages:
            raise ReviewError("Invalid wheel requirement")
        return replace(example, packages=(*example.packages, name))
    if set(proposal) != {"action", "step", "line", "text"} or proposal["action"] != "replace_line":
        raise ReviewError("The model abstained or proposed an unsupported change")
    step, line, text = (proposal[k] for k in ("step", "line", "text"))
    if (type(step) is not int or not 1 <= step <= len(example.steps) or type(line) is not int
            or not isinstance(text, str) or len(text) > 1000 or len(text.splitlines()) != 1 or '\n' in text or '\r' in text):
        raise ReviewError("Invalid one-line repair")
    before = example.steps[step - 1]
    lines = before.source.splitlines()
    if not 1 <= line <= len(lines) or text == lines[line - 1]:
        raise ReviewError("Repair did not change a source line")
    lines[line - 1] = text
    source = "\n".join(lines) + "\n"
    nodes = checked_python(source)
    # Preserve inputs, calls and output operations. A replacement may rename a library method.
    def shape(program):
        tree = ast.parse(program)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr.startswith("_"):
                    raise ReviewError("Private method edits are unsupported")
                node.func.attr = "method"
        return ast.dump(tree)
    if not nodes or shape(source) != shape(before.source):
        raise ReviewError("Repair changed the example inputs or its output operation")
    return replace(example, steps=(*example.steps[:step-1], replace(before, source=source), *example.steps[step:]))


def starter(example, requirements, label):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr("example.py", example.script())
        bundle.writestr("requirements.txt", requirements)
        bundle.writestr("README.md", f"# Your quickstart\n\n{label}\n\nSource snapshot SHA-256: {example.snapshot}\n"
                        f"\nSelected documentation blocks: {', '.join(map(str, example.anchors))}\n\n"
                        "Use CPython 3.12 on x86-64 Linux. The hashes pin wheels for this platform. In a new virtual environment run:\n\n"
                        "```sh\npython -m pip install --only-binary :all: --require-hashes -r requirements.txt\n"
                        "python example.py\n```\n")
    return buffer.getvalue()


def suggested_blocks(blocks):
    """Suggest one reviewable example and its documented setup, in page order."""
    imports = {}
    first_install = None
    candidates = []
    import builtins
    for i, block in enumerate(blocks, 1):
        try:
            steps, packages = parse_block(block)
        except ReviewError:
            continue
        if packages:
            if first_install is None:
                first_install = i
            continue
        trees = [ast.parse(step.source) for step in steps]
        statements = [stmt for tree in trees for stmt in tree.body]
        aliases = {alias.asname or alias.name.split(".")[0] for tree in trees for node in ast.walk(tree)
                   if isinstance(node, (ast.Import, ast.ImportFrom)) for alias in node.names}
        if statements and all(isinstance(stmt, (ast.Import, ast.ImportFrom)) for stmt in statements):
            imports.update({name:i for name in aliases})
            continue
        loaded = {n.id for tree in trees for n in ast.walk(tree) if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Load)}
        defined = {n.id for tree in trees for n in ast.walk(tree) if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Store)}
        needed = loaded - defined - aliases - set(vars(builtins))
        setup = {imports[name] for name in needed if name in imports}
        unresolved = needed-imports.keys()
        ids = sorted({i, *setup, *([first_install] if first_install else [])})
        candidates.append((bool(unresolved), not any(s.expected is not None for s in steps), i, ids))
    return min(candidates)[-1] if candidates else []
