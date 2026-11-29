"""Port the shaders' colour handling to the Mobile renderer, keeping Compatibility identical
(the mobile-renderer branch, 2026-11-30; the rules: shaders/bz_color.gdshaderinc, measured by
tests/colorcal). For every spatial or sky shader (and the includes they use):
  - include shaders/bz_color.gdshaderinc;
  - wrap each read of a source_color vec3/vec4 uniform in BZ_IN3/BZ_IN4, and each sample of a
    source_color texture in BZ_IN4;
  - at the end of fragment(): ALBEDO and EMISSION through BZ_OUT; at the end of sky(): COLOR.
Idempotent: a file it has done carries MARK. On Compatibility the macros are nothing.
    python3 -I tools/port_mobile_colors.py [--dry]
"""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
MARK = "// bz-color-port"
INC = '#include "res://shaders/bz_color.gdshaderinc"'
SKIP = {"bz_color.gdshaderinc"}

UNI_VEC = re.compile(r"uniform\s+(vec3|vec4)\s+(\w+)\s*:\s*[^;=]*\bsource_color\b")
UNI_TEX = re.compile(r"uniform\s+sampler2D\s+(\w+)\s*:[^;]*\bsource_color\b")
INCL = re.compile(r'#include\s+"res://([^"]+)"')


def code_and_comments(line):
    i = line.find("//")
    return (line, "") if i < 0 else (line[:i], line[i:])


def decls(path, seen=None):
    """source_color uniforms declared in path and the files it includes: {name: vec3|vec4|tex}."""
    seen = seen or set()
    if path in seen or not path.exists():
        return {}
    seen.add(path)
    s = path.read_text()
    out = {}
    for m in UNI_VEC.finditer(s):
        out[m.group(2)] = m.group(1)
    for m in UNI_TEX.finditer(s):
        out[m.group(1)] = "tex"
    for m in INCL.finditer(s):
        out.update(decls(ROOT / m.group(1), seen))
    return out


def call_end(s, start):
    """index just past the call whose '(' is at start."""
    depth = 0
    for i in range(start, len(s)):
        if s[i] == "(":
            depth += 1
        elif s[i] == ")":
            depth -= 1
            if depth == 0:
                return i + 1
    return -1


def wrap_reads(code, names):
    for name, kind in names.items():
        if kind == "tex":
            out = ""
            i = 0
            pat = re.compile(r"\b(texture|textureLod|texelFetch)\s*\(\s*" + re.escape(name) + r"\b")
            for m in pat.finditer(code):
                if m.start() < i:
                    continue
                p = code.index("(", m.start())
                e = call_end(code, p)
                if e < 0:
                    continue
                out += code[i:m.start()] + "BZ_IN4(" + code[m.start():e] + ")"
                i = e
            code = out + code[i:]
        else:
            mac = "BZ_IN3" if kind == "vec3" else "BZ_IN4"
            code = re.sub(r"(?<![\w.])" + re.escape(name) + r"\b(?!\s*:)", mac + "(" + name + ")", code)
    return code


def end_of(s, fn):
    """index of the closing brace of `void fn()` in s, or -1."""
    m = re.search(r"void\s+" + fn + r"\s*\(\s*\)\s*\{", s)
    if not m:
        return -1
    depth = 0
    for i in range(m.end() - 1, len(s)):
        if s[i] == "{":
            depth += 1
        elif s[i] == "}":
            depth -= 1
            if depth == 0:
                return i
    return -1


def port(path, names, dry):
    s = path.read_text()
    if MARK in s or path.name in SKIP:
        return False
    is_inc = path.suffix == ".gdshaderinc"
    lines = s.split("\n")
    body = []
    for ln in lines:
        stripped = ln.strip()
        if stripped.startswith("uniform") or stripped.startswith("global uniform") or stripped.startswith("#") \
                or stripped.startswith("//") or stripped.startswith("varying") or stripped.startswith("instance uniform"):
            body.append(ln)
            continue
        code, com = code_and_comments(ln)
        body.append(wrap_reads(code, names) + com)
    s2 = "\n".join(body)
    e = end_of(s2, "fragment")
    if e >= 0:
        s2 = s2[:e] + ("#if CURRENT_RENDERER != RENDERER_COMPATIBILITY\n\tALBEDO = BZ_OUT(ALBEDO);\n\tEMISSION = BZ_OUT(EMISSION);\n#endif\n") + s2[e:]
    e = end_of(s2, "sky")
    if e >= 0:
        s2 = s2[:e] + "\tCOLOR = BZ_OUT(COLOR);\n" + s2[e:]
    # the include: after render_mode (or shader_type), or at the top of an include
    if is_inc:
        s2 = MARK + "\n" + INC + "\n" + s2
    else:
        m = re.search(r"^render_mode[^\n]*\n", s2, re.M) or re.search(r"^shader_type[^\n]*\n", s2, re.M)
        s2 = s2[:m.end()] + MARK + "\n" + INC + "\n" + s2[m.end():]
    if s2 != s and not dry:
        path.write_text(s2)
    return s2 != s


def main():
    dry = "--dry" in sys.argv
    shaders = sorted(ROOT.glob("shaders/**/*.gdshader"))
    incs = sorted(ROOT.glob("shaders/**/*.gdshaderinc"))
    users = {}  # include -> the shaders that include it (their uniforms may be read in it)
    done = []
    for p in shaders:
        t = p.read_text()
        if not re.search(r"^shader_type\s+(spatial|sky)", t, re.M):
            continue
        names = decls(p)
        for m in INCL.finditer(t):
            users.setdefault(ROOT / m.group(1), []).append(p)
        if port(p, names, dry):
            done.append(p.relative_to(ROOT))
    for p in incs:
        if p.name in SKIP or p not in users:
            continue
        names = decls(p)
        for u in users[p]:
            names.update(decls(u))
        if port(p, names, dry):
            done.append(p.relative_to(ROOT))
    print(("would port" if dry else "ported"), len(done), "files")
    for d in done:
        print("  ", d)


if __name__ == "__main__":
    main()
