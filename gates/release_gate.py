"""Build a release archive - or refuse.

    release_gate.py list     --config release.json
    release_gate.py build    --config release.json OUT.zip
    release_gate.py selftest

The config (JSON). Every path in it is relative to the CONFIG FILE's folder:
    {"root": "release",                     # the folder to package
     "allow": ["docs/*.md", "gates/*.py", "README.md"],   # globs under root
     "deny": ["*.env*", "*secret*", "private"],  # a match on a file OR any folder above it
     "extensions": [".md", ".py", ".txt"],
     "required": ["README.md", "LICENSE"],
     "markers_file": "private/markers.txt",  # must live OUTSIDE root
     "strip_prefix": ""}                      # "" or a folder ending in "/"
allow, deny, extensions and required must be lists of strings.

The markers file holds one regular expression per line, matched case-insensitively. A line
starting with "# " (hash, space) or a lone "#" is a comment; "#handle" (no space) is a pattern.
A byte-order mark is tolerated.

`build` refuses - and leaves no archive - when:
  * the config is unreadable or malformed;
  * the manifest is empty, or a required file is missing;
  * the markers file is missing, has no patterns, has an invalid pattern, or is inside root;
  * any shipped path, or any folder on the way to it inside the root, is a link - a symlink, a
    Windows junction, or a broken link (refused outright, not followed: a link can make a hidden,
    denied or outside file look like an allowed one);
  * a shipped file contains a line identical to one of the markers file's patterns, ignoring case
    and a byte-order mark (a copy of the list, whatever its name - including a hardlink to it).
    A copy rewritten in another form, such as a bulleted list, is not recognised;
  * a file NAME, or its CONTENT, matches a marker. Content is scanned line by line, and again
    after normalising: Unicode NFKC; invisible characters removed (format characters, every
    default-ignorable code point, assigned or not, and blank fillers); HTML entities undone;
    Markdown emphasis, code marks and Obsidian highlights ("==") and comments ("%%...%%")
    undone three ways - marks as spaces with comment text kept; marks, comments, thin
    and hair spaces deleted where they sit inside a word ("J*an*e"); whole comments removed -
    and every view is scanned, so text inside a comment is still scanned; line-wraps joined
    (including hyphenated wraps and lines that start with a quote ">", a comment "#" or a table
    "|"); all whitespace collapsed -
    so "Jane\nDoe" or "**Jane** Doe" still meets a marker "jane doe". HTML tags, link syntax,
    escapes, underscores inside a word, wider spaces (U+00A0 no-break, en) inside a word, a
    name split across table cells in one row, across list items or across joined Python
    strings are NOT undone, and lookalike letters from other scripts or added accents are not
    folded. Because marks become spaces or are deleted, a short marker can also match inside a
    snake_case identifier or across a code operator ("a==b" reads as "ab");
  * a file name or content contains a bidirectional override or isolate (U+202A-202E,
    U+2066-2069): reversed text displays as a name the scan never sees, and in code the same
    characters hide logic ("Trojan Source");
  * a file name contains a control character or a backslash (a backslash is a folder separator
    to Windows extractors);
  * a file is not valid UTF-8, or contains a control character other than tab, line feed, form
    feed or carriage return - C0 or C1 (UTF-16 text, with or without a byte-order mark, would
    otherwise hide from the scan);
  * two files would land at the same archive path, ignoring case (they would overwrite each
    other on Windows and macOS);
  * a shipped .py file does not parse.
Each file is read ONCE: the bytes scanned are the bytes written. Nothing under a hidden name (a
file or folder starting with ".") ships. Every entry gets a fixed timestamp and system byte, and
is STORED uncompressed (deflate output varies with the zlib build), so the same inputs give the
same archive on every machine and it does not record when or on what it was built. The archive
is written to OUT.part, integrity-tested, and only then renamed into place.

Exit codes: 0 built / clean · 2 refused, or the gate could not run · `selftest`: 0 PASS, 1 FAIL.

What this gate cannot do: it proves that listed patterns are ABSENT. It cannot prove a text is
anonymous or harmless - identity and harm live in combinations of details, not strings, and a
determined writer can always spell a name in a way no pattern anticipates. Anything published
needs a human (or independent) read of the final archive as well.
"""
import ast
import contextlib
import fnmatch
import html
import unicodedata
import glob
import io
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile

FIXED_TIME = (1980, 1, 1, 0, 0, 0)   # the earliest time a zip entry can hold
FIXED_SYSTEM = 3                      # Unix; the same on every build machine
CONTROL = re.compile(r"[\x00-\x08\x0b\x0e-\x1f\x7f-\x9f]")   # C0 + C1; tab, LF, FF, CR allowed
BIDI = re.compile(r"[\u202a-\u202e\u2066-\u2069]")              # overrides and isolates
# The whole Default_Ignorable_Code_Point set (Unicode DerivedCoreProperties), INCLUDING its
# unassigned code points - which category checks miss - plus characters that render blank.
# These display as nothing and would split a name in two.
IGNORABLE = re.compile("[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f"
                       "\u200b-\u200f\u202a-\u202e\u2060-\u206f\u2800\u3164\ufe00-\ufe0f"
                       "\ufeff\uffa0\ufff0-\ufff8\U0001bca0-\U0001bca3"
                       "\U0001d173-\U0001d17a\U000e0000-\U000e0fff]")
NARROW_SPACES = re.compile("(?<=[^\\W_])[\u2005-\u200a\u202f\u205f]+(?=[^\\W_])")  # inside a word
COMMENTS = re.compile(r"%%.*?%%", re.S)                         # Obsidian comments
# A comment touching a word on either side ("Ja%%x y%%ne", "Jane%%x%% Doe"); never spans "%%".
INWORD_COMMENTS = re.compile(r"(?<=[^\W_])%%(?:(?!%%).)*%%|%%(?:(?!%%).)*%%(?=[^\W_])", re.S)
INWORD_MARKS = re.compile(r"(?<=[^\W_])(?:[*`~]+|==)(?=[^\W_])")


class GateError(Exception):
    """The gate cannot run as configured. Always exit 2, never a pass."""


def load(config_path):
    try:
        with open(config_path, encoding="utf-8-sig") as fh:
            cfg = json.load(fh)
    except (OSError, ValueError) as e:
        raise GateError(f"config unreadable: {config_path} ({e})")
    cfg.setdefault("deny", [])
    cfg.setdefault("required", [])
    cfg.setdefault("extensions", [".md", ".py", ".txt"])
    cfg.setdefault("strip_prefix", "")
    for key in ("allow", "deny", "extensions", "required"):
        v = cfg.get(key)
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            raise GateError(f"config '{key}' must be a list of strings (got {type(v).__name__})")
    if not cfg["allow"]:
        raise GateError("config needs a non-empty 'allow' list")
    sp = cfg["strip_prefix"]
    if not isinstance(sp, str) or (sp and (not sp.endswith("/") or sp.startswith("/"))):
        raise GateError("'strip_prefix' must be \"\" or a relative folder ending in \"/\"")
    base = os.path.dirname(os.path.abspath(config_path))
    cfg["root"] = os.path.normpath(os.path.join(base, cfg.get("root", ".")))
    if cfg.get("markers_file"):
        cfg["markers_file"] = os.path.normpath(os.path.join(base, cfg["markers_file"]))
    return cfg


def denied(cfg, rel):
    """True if the file, or any folder above it, matches a deny pattern (case-insensitive)."""
    parts = rel.lower().split("/")
    paths = ["/".join(parts[:i]) for i in range(1, len(parts) + 1)]
    for p in (x.lower() for x in cfg["deny"]):
        for q in paths:
            if fnmatch.fnmatch(q, p) or fnmatch.fnmatch(q.split("/")[-1], p):
                return True
    return False


def hidden(rel):
    return any(part.startswith(".") for part in rel.split("/"))


def manifest(cfg):
    ship = set()
    for pat in cfg["allow"]:
        for hit in glob.glob(os.path.join(cfg["root"], pat)):
            rel = os.path.relpath(hit, cfg["root"]).replace(os.sep, "/")
            name = os.path.basename(rel)
            if os.path.islink(hit) and not os.path.exists(hit) and not hidden(rel):
                ship.add(rel)            # a broken link: refused in problems(), never skipped
                continue
            if (os.path.isfile(hit) and not hidden(rel) and not denied(cfg, rel)
                    and (os.path.splitext(name)[1] in cfg["extensions"] or rel in cfg["required"])):
                ship.add(rel)
    return sorted(ship)


def _is_inside(path, root):
    """Is `path` inside the folder `root`? Compared by file identity, not by spelling, so a
    case-insensitive filesystem or a different spelling of the same folder cannot fool it."""
    try:
        cur = os.path.dirname(os.path.abspath(path))
        while True:
            if os.path.samefile(cur, root):
                return True
            up = os.path.dirname(cur)
            if up == cur:
                return False
            cur = up
    except OSError:
        return False


def markers(cfg):
    """Compiled patterns. Raises GateError on any condition that would make the scan hollow."""
    p = cfg.get("markers_file")
    if not p or not os.path.isfile(p):
        raise GateError(f"markers file missing: {p}")
    if _is_inside(p, cfg["root"]):
        raise GateError(f"markers file is inside the release root and could ship: {p}")
    pats = []
    try:
        with open(p, encoding="utf-8-sig") as fh:  # tolerate a byte-order mark
            lines = fh.read().splitlines()
    except UnicodeDecodeError:
        raise GateError(f"markers file is not UTF-8: {p}")
    for n, ln in enumerate(lines, 1):
        ln = ln.strip()
        if not ln or ln == "#" or ln.startswith("# "):
            continue
        try:
            pats.append(re.compile(ln, re.I))
        except re.error as e:
            raise GateError(f"markers file line {n}: invalid pattern ({e})")
    if not pats:
        raise GateError("markers file has no patterns - a detector with nothing to detect "
                        "would pass everything")
    return pats


VIEWS = ("space", "inword", "drop")


def normalise(text, view="space"):
    """A copy of `text` with the usual ways of hiding a name from a pattern undone. Three views,
    and every one is scanned:
      space  - every mark ("*", "_", "`", "~", "==", the "%%" of a comment) becomes a space;
               comment CONTENT is kept;
      inword - marks inside a word, and comments touching a word, are deleted ("J*an*e",
               "Ja%%x%%ne" -> "Jane"), after invisible characters and thin spaces are
               removed, so those cannot shield a mark; other marks become spaces;
      drop   - whole comments become a space ("Jane%%x%%Doe" -> "Jane Doe").
    A view may drop content only because another view keeps it: "drop" alone would hide
    everything between two "%%" (a Python "50%%" included), so "space" and "inword" keep it."""
    t = html.unescape(text)
    t = "".join(c for c in t if unicodedata.category(c) != "Cf")
    t = IGNORABLE.sub("", t)
    if view == "inword":
        t = NARROW_SPACES.sub("", t)          # before NFKC, which turns them into plain spaces
    t = unicodedata.normalize("NFKC", t)
    t = "".join(c for c in t if unicodedata.category(c) != "Cf")
    t = IGNORABLE.sub("", t)
    if view == "inword":
        t = INWORD_COMMENTS.sub("", INWORD_MARKS.sub("", t))
    if view == "drop":
        t = COMMENTS.sub(" ", t)
    # Remaining marks become SPACES, never nothing: deleting them everywhere glued identifiers
    # into new words (one with underscores became a long word that matched a short marker) and
    # the gate refused its own sibling on a false positive.
    t = re.sub(r"[*_`~]+|==|%%", " ", t)
    t = re.sub(r"-[ \t]*\r?\n[ \t>#|]*", "", t)            # hyphenated line-wrap
    t = re.sub(r"[ \t|]*\r?\n[ \t>#|]*", " ", t)            # wrap, incl. quote/comment/table
    return re.sub(r"\s+", " ", t)


def _link_on_path(root, rel):
    """True if anything between root and the file is a link. Compares the resolved path with
    the path as written, which catches symlinks AND Windows junctions (os.path.islink does not
    see junctions before Python 3.12)."""
    real = os.path.normcase(os.path.realpath(os.path.join(root, rel)))
    want = os.path.normcase(os.path.join(os.path.realpath(root), *rel.split("/")))
    return real != want or os.path.islink(os.path.join(root, rel))


def read_all(cfg, ship):
    out = {}
    for rel in ship:
        try:
            with open(os.path.join(cfg["root"], rel), "rb") as fh:
                out[rel] = fh.read()
        except OSError:
            out[rel] = b""               # e.g. a broken link; refused in problems()
    return out


def problems(cfg, files):
    if not files:
        return ["the manifest is EMPTY"]
    out = [f"required file missing: {r}" for r in cfg["required"] if r not in files]
    pats = markers(cfg)
    sources = {pat.pattern.strip().casefold() for pat in pats}
    seen = {}
    for rel in files:
        a = arcname(cfg, rel)
        if CONTROL.search(a) or "\\" in a or BIDI.search(a):
            out.append(f"{rel}: the file NAME contains a control character, a backslash or a "
                       f"bidirectional override")
            continue                    # such a name cannot be safely resolved on disk
        if _link_on_path(cfg["root"], rel):
            out.append(f"{rel}: the path goes through a link (symlink or junction); "
                       f"links are refused")
        key = unicodedata.normalize("NFC", a).casefold()
        if key in seen:
            out.append(f"{rel} and {seen[key]} would both be written as {a} (ignoring case)")
        seen[key] = rel
        for pat in pats:
            if pat.search(a) or any(pat.search(normalise(a, v)) for v in VIEWS):
                out.append(f"{rel}: the file NAME matches private marker /{pat.pattern}/")
                break
    for rel, data in files.items():
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            out.append(f"{rel} is not valid UTF-8; its text cannot be scanned")
            continue
        if CONTROL.search(text):
            out.append(f"{rel} contains NUL or other control characters (UTF-16 text?); "
                       f"its text cannot be scanned reliably")
            continue
        if BIDI.search(text):
            out.append(f"{rel} contains a bidirectional override or isolate; reversed or "
                       f"reordered text displays differently from what is scanned")
            continue
        hit = False
        for n, line in enumerate(text.splitlines(), 1):
            if line.strip().lstrip("\ufeff").strip().casefold() in sources:
                out.append(f"{rel}:{n} is a line of the markers file (a copy of the list)")
                hit = True
                continue
            for pat in pats:
                if pat.search(line):
                    out.append(f"{rel}:{n} matches private marker /{pat.pattern}/")
                    hit = True
                    break
        if not hit:
            flats = [normalise(text, v) for v in VIEWS]
            for pat in pats:
                if any(pat.search(f) for f in flats):
                    out.append(f"{rel}: matches private marker /{pat.pattern}/ once wraps, "
                               f"markup or hidden characters are removed")
                    break
        if rel.endswith(".py"):
            try:
                ast.parse(text)
            except SyntaxError as e:
                out.append(f"{rel}:{e.lineno} does not parse ({e.msg})")
    return out


def arcname(cfg, rel):
    sp = cfg["strip_prefix"]
    return rel[len(sp):] if sp and rel.startswith(sp) else rel


def build(cfg, out):
    files = read_all(cfg, manifest(cfg))
    bad = problems(cfg, files)
    if bad:
        print(f"release_gate: REFUSED - {len(bad)} problem(s). No archive written.")
        for b in bad[:50]:
            print("   ", b)
        return 2
    part = out + ".part"
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_STORED) as z:
            for rel, data in files.items():       # exactly the bytes that were scanned
                zi = zipfile.ZipInfo(arcname(cfg, rel), date_time=FIXED_TIME)
                zi.create_system = FIXED_SYSTEM
                zi.external_attr = 0o100644 << 16       # a regular file, rw-r--r--
                zi.compress_type = zipfile.ZIP_STORED   # deflate output varies by zlib build
                z.writestr(zi, data)
        with zipfile.ZipFile(part) as z:
            if z.testzip() is not None:
                raise GateError("archive failed its integrity test")
    except BaseException:
        if os.path.exists(part):
            os.remove(part)
        raise
    os.replace(part, out)
    print(f"release_gate: PACKAGED {len(files)} file(s) -> {out}")
    return 0


def cmd_list(cfg):
    files = read_all(cfg, manifest(cfg))
    print(f"WOULD SHIP: {len(files)} file(s)")
    for r in files:
        print("   ", r)
    bad = problems(cfg, files)
    print(f"PROBLEMS: {len(bad)}")
    for b in bad:
        print("   ", b)
    return 2 if bad else 0


def selftest():
    """Plant each defect in a fixture and confirm the gate refuses it - each case built so
    that ONLY the check it names can refuse it. Confirm a clean fixture passes."""
    root = tempfile.mkdtemp(prefix="rg_")
    ok = True
    cfgp = os.path.join(root, "release.json")
    base_markers = "# names\nsecret-name\njane doe\n#handle\n"   # "#handle": a pattern, not a comment

    def put(rel, text="ordinary text\n", enc="utf-8"):
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding=enc) as fh:
            fh.write(text)

    def rm(rel):
        p = os.path.join(root, rel)
        if os.path.islink(p) or os.path.isfile(p):
            os.remove(p)
        elif os.path.isdir(p):
            shutil.rmtree(p)

    def config(**over):
        c = {"root": "pkg", "allow": ["README.md", "LICENSE", "docs/*.md", "docs/*/*.md",
                                       "gates/*.py", "private/*.md"],
             "deny": ["*.bak", "private"], "required": ["README.md", "LICENSE"],
             "markers_file": "markers/m.txt"}
        c.update(over)
        with open(cfgp, "w") as fh:
            json.dump(c, fh)

    def check(label, want_refuse):
        nonlocal ok
        out = os.path.join(root, "out.zip")
        for f in (out, out + ".part"):
            if os.path.exists(f):
                os.remove(f)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(["build", "--config", cfgp, out])
        refused = rc != 0
        good = refused == want_refuse and not (refused and (os.path.exists(out) or
                                                            os.path.exists(out + ".part")))
        ok &= good
        print(f"  {'ALIVE' if good else 'DEAD '}  {label}")
        return buf.getvalue()

    def can_symlink():
        try:
            os.symlink(os.path.join(root, "pkg", "LICENSE"), os.path.join(root, "probe-link"))
            os.remove(os.path.join(root, "probe-link"))
            return True
        except (OSError, NotImplementedError):
            return False

    try:
        put("pkg/README.md"); put("pkg/LICENSE", "licence\n"); put("pkg/docs/a.md")
        put("pkg/gates/g.py", "x = 1\n"); put("markers/m.txt", base_markers)
        config()
        check("a clean fixture packages", False)
        with zipfile.ZipFile(os.path.join(root, "out.zip")) as z:
            meta_ok = all(i.date_time == FIXED_TIME and i.create_system == FIXED_SYSTEM
                          for i in z.infolist())
        ok &= meta_ok
        print(f"  {'ALIVE' if meta_ok else 'DEAD '}  entries carry no build-machine time or system")

        for rel, text, label in (
                ("pkg/docs/b.md", "mentions secret-name here\n", "a marker in the content"),
                ("pkg/docs/w.md", "said Jane\nDoe yesterday\n", "a name wrapped across lines"),
                ("pkg/docs/q.md", "> said Jane\n> Doe\n", "a name wrapped inside a quote"),
                ("pkg/docs/e.md", "said **Jane** Doe\n", "a name split by Markdown emphasis"),
                ("pkg/docs/z.md", "said Ja\u200bne Doe\n", "a name split by an invisible character"),
                ("pkg/docs/x.md", "said J&#97;ne Doe\n", "a name written with an HTML entity"),
                ("pkg/docs/h.md", "see #handle\n", "a marker beginning with # (no space after it)"),
                ("pkg/docs/secret-name-notes.md", "ordinary\n", "a marker in a file NAME")):
            put(rel, text)
            check(f"{label} refuses", True)
            rm(rel)

        put("markers/m.txt", "secret-name\n", enc="utf-8-sig")
        put("pkg/docs/b.md", "secret-name\n")
        check("a markers file with a byte-order mark still works", True)
        rm("pkg/docs/b.md")
        put("markers/m.txt", "jane\\s+doe\n")
        put("pkg/docs/list.md", "jane\\s+doe\n")
        check("a copy of the markers list refuses (even when no pattern matches itself)", True)
        rm("pkg/docs/list.md")
        put("pkg/docs/list.md", "jane\\s+doe\n", enc="utf-8-sig")
        check("a copy of the markers list saved with a byte-order mark refuses", True)
        rm("pkg/docs/list.md")
        put("pkg/docs/list.md", "JANE\\S+DOE\n")
        check("an upper-cased copy of the markers list refuses", True)
        rm("pkg/docs/list.md")
        put("markers/m.txt", base_markers)

        put("pkg/docs/u.md", "hello\n", enc="utf-16")
        check("a non-UTF-8 file refuses", True)
        rm("pkg/docs/u.md")
        with open(os.path.join(root, "pkg/docs/n.md"), "wb") as fh:
            fh.write("said hello".encode("utf-16-le"))            # valid UTF-8, full of NULs
        check("UTF-16 without a byte-order mark refuses", True)
        rm("pkg/docs/n.md")
        put("pkg/gates/c.py", "# Jane\n# Doe\nx = 1\n")
        check("a name wrapped across comment lines refuses", True)
        rm("pkg/gates/c.py")
        put("pkg/docs/t.md", "| Jane |\n| Doe |\n")
        check("a name wrapped across table rows refuses", True)
        rm("pkg/docs/t.md")
        put("pkg/docs/e.md", "said J*an*e Doe\n")
        check("emphasis inside a word refuses", True)
        rm("pkg/docs/e.md")
        put("pkg/docs/Ja~n~e doe.md")                # ~ is legal in Windows names; * is not
        check("emphasis inside a word in a file NAME refuses", True)
        rm("pkg/docs/Ja~n~e doe.md")
        put("pkg/docs/v.md", "said Ja\ufe0fne Doe\n")
        check("a variation selector inside a name refuses", True)
        rm("pkg/docs/v.md")
        put("pkg/docs/b.md", "said \u202eeoD enaJ\u202c\n")
        check("a bidirectional override refuses", True)
        rm("pkg/docs/b.md")
        for label, txt in (("an unassigned default-ignorable", "Ja\U000e0080ne Doe"),
                           ("an Obsidian highlight inside a word", "Ja==n==e Doe"),
                           ("an Obsidian highlight around a word", "==Jane== Doe"),
                           ("an Obsidian comment inside a word", "Ja%%x%%ne Doe"),
                           ("an Obsidian comment between two words", "Jane%%x%%Doe"),
                           ("a noncharacter-range default-ignorable", "Ja\ufff0ne Doe"),
                           ("a thin space inside a word", "Ja\u2009ne Doe"),
                           ("a wrapped name inside a comment", "%%private:\nJane\nDoe\n%%"),
                           ("emphasis inside a comment", "%% **Jane** Doe %%"),
                           ("a wrapped name between two %% format marks",
                            "50%% done\nsaid Jane\nDoe\nthen 20%% left"),
                           ("a name partly inside a comment", "%%Jane%% Doe"),
                           ("a comment with a space inside a word", "Ja%%a b%%ne Doe"),
                           ("a multi-line comment inside a word", "Ja%%\n%%ne Doe"),
                           ("a mark and a trailing comment in a name", "Ja*ne%%x%% Doe"),
                           ("a mark joining two words", "Jane*Doe"),
                           ("a mark joining two words inside a comment", "%%Jane*Doe%%"),
                           ("an invisible then a thin space inside a word",
                            "Ja\u200b\u2009ne Doe")):
            put("pkg/docs/h.md", f"said {txt}\n")
            check(f"{label} refuses", True)
            rm("pkg/docs/h.md")
        put("pkg/gates/f.py", 'a = "%d%%"\n# Jane\n# Doe\nb = "%s%%"\n')
        check("a wrapped name in code between two %% format strings refuses", True)
        rm("pkg/gates/f.py")
        put("pkg/docs/c1.md", "a\u009cb\n")
        check("a C1 control character refuses", True)
        rm("pkg/docs/c1.md")

        if can_symlink():
            put("pkg/.env", "TOKEN=abc\n")
            os.symlink(os.path.join(root, "pkg", ".env"), os.path.join(root, "pkg/docs/notes.md"))
            check("a symlink to a hidden file inside the root refuses", True)
            rm("pkg/docs/notes.md"); rm("pkg/.env")
            put("outside/o.md")
            os.symlink(os.path.join(root, "outside"), os.path.join(root, "pkg/docs/sub"))
            check("a symlinked folder refuses", True)
            rm("pkg/docs/sub")
            os.symlink(os.path.join(root, "nowhere.md"), os.path.join(root, "pkg/docs/gone.md"))
            check("a broken link refuses (not silently skipped)", True)
            rm("pkg/docs/gone.md")
        else:
            print("  SKIP   symlink cases (this system cannot create symlinks)")
        if os.name == "nt":                      # junctions need no special right on Windows
            import _winapi
            put("outside/j.md")
            _winapi.CreateJunction(os.path.join(root, "outside"), os.path.join(root, "pkg/docs/jn"))
            check("a junctioned folder refuses", True)
            os.rmdir(os.path.join(root, "pkg/docs/jn"))     # removes the junction, not its target

        put("pkg/docs/readme.md")
        config(strip_prefix="docs/")
        check("two archive paths that differ only in case refuse", True)
        rm("pkg/docs/readme.md")
        config(strip_prefix="docs")
        check("a strip_prefix without a trailing / refuses", True)
        config(deny="secret")
        check("a config value of the wrong type refuses", True)
        config()

        put("pkg/private/n.md"); put("pkg/docs/SECRET.md"); put("pkg/docs/old.bak")
        put("pkg/docs/.hidden.md"); put("pkg/.dot/n.md")
        config(deny=["*.bak", "private", "*secret*"], allow=["README.md", "LICENSE", "docs/*",
               "private/*.md", ".dot/*.md"])
        ship = manifest(load(cfgp))
        bad = [x for x in ship if x.startswith(("private/", ".dot/")) or
               x.endswith(("SECRET.md", ".bak", ".hidden.md"))]
        ok &= not bad
        print(f"  {'ALIVE' if not bad else 'DEAD '}  denied folders, any-case denies, hidden files "
              f"and folders do not ship")
        for r in ("pkg/private", "pkg/docs/SECRET.md", "pkg/docs/old.bak", "pkg/docs/.hidden.md", "pkg/.dot"):
            rm(r)
        config()

        put("pkg/gates/bad.py", "def f(:\n")
        check("an unparseable .py refuses", True)
        rm("pkg/gates/bad.py")
        rm("pkg/LICENSE")
        check("a missing required file refuses", True)
        put("pkg/LICENSE", "licence\n")
        os.replace(os.path.join(root, "markers/m.txt"), os.path.join(root, "markers/hold"))
        check("a missing markers file refuses", True)
        put("markers/m.txt", "# only comments\n#\n\n")
        check("a markers file with no patterns refuses", True)
        put("markers/m.txt", "unclosed(\n")
        check("an invalid marker pattern refuses", True)
        os.replace(os.path.join(root, "markers/hold"), os.path.join(root, "markers/m.txt"))
        put("pkg/notes/m.txt", base_markers)                 # inside root, NOT in the manifest
        config(markers_file="pkg/notes/m.txt")
        check("a markers file inside the release root refuses", True)
        rm("pkg/notes")
        config()
        with open(cfgp, "w") as fh:
            fh.write("{not json")
        check("an unreadable config refuses (exit 2, not a crash)", True)
        for r in ("pkg/README.md", "pkg/LICENSE", "pkg/docs", "pkg/gates"):
            rm(r)
        config(required=[])
        check("an empty manifest refuses", True)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print(f"RELEASE_GATE_SELFTEST: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        if argv[:1] == ["selftest"]:
            return selftest()
        if len(argv) >= 3 and argv[1] == "--config" and argv[0] in ("list", "build"):
            cfg = load(argv[2])
            if argv[0] == "list":
                return cmd_list(cfg)
            if len(argv) == 4:
                return build(cfg, argv[3])
    except GateError as e:
        print(f"release_gate: REFUSED - {e}")
        return 2
    except Exception as e:  # any crash is an instrument failure, never a finding or a pass
        print(f"release_gate: INSTRUMENT FAILURE - {e.__class__.__name__}: {e}")
        return 2
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
