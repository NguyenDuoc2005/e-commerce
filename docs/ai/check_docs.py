"""Read-only AI documentation checks. Python 3.10+, no third-party packages."""

from dataclasses import dataclass
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[2]
REQUIRED = (
    "AGENTS.md", "CLAUDE.md", "docs/ai/README.md", "docs/ai/workflow.md",
    "docs/ai/task-record.md", "docs/ai/commands.md", "docs/ai/review.md",
    "docs/ai/repository-map.md", "docs/ai/examples.md",
    "docs/ai/check_docs.py", "docs/ai/tests/test_check_docs.py",
)
MODULES = {
    "common-lib", "discovery-server", "api-gateway", "auth-service", "user-service",
    "catalog-service", "promotion-service", "cart-service", "order-service",
    "notification-service", "seller-service", "payout-service",
}


@dataclass
class Result:
    errors: list[str]
    files: int
    links: int
    skills: int
    test_references: int = 0


def prose_lines(content, label, errors):
    """Ignore fenced examples for links, but diagnose an unclosed fence."""
    lines = []
    fence = None
    for line in content.splitlines():
        match = re.match(r"^\s{0,3}(`{3,}|~{3,})(.*)$", line)
        if fence is None and match:
            fence = match[1]
            lines.append("")
        elif fence is not None:
            if match and match[1][0] == fence[0] and len(match[1]) >= len(fence) and not match[2].strip():
                fence = None
            lines.append("")
        else:
            lines.append(line)
    if fence:
        errors.append(f"{label}: unclosed code fence")
    return lines


def anchors(content):
    found = set()
    counts = {}
    for line in prose_lines(content, "target", []):
        match = re.match(r"^#{1,6}\s+(.+?)(?:\s+#+)?$", line)
        if match:
            slug = re.sub(r"[^\w\- ]", "", match[1].lower()).replace(" ", "-")
            count = counts.get(slug, 0)
            counts[slug] = count + 1
            found.add(slug if count == 0 else f"{slug}-{count}")
    return found


def skill_fields(content, path, errors):
    """Validate the deliberately small YAML subset used by these skills."""
    label = path.as_posix()
    match = re.match(r"\A---\n(.*?)\n---\n", content, re.S)
    if not match:
        errors.append(f"{label}: missing skill frontmatter")
        return None
    rows = match[1].splitlines()
    if len(rows) != 2 or not rows[0].startswith("name: ") or not rows[1].startswith("description: "):
        errors.append(f"{label}: expected name and JSON-quoted description scalars")
        return None
    name = rows[0][6:]
    try:
        description = json.loads(rows[1][13:])
    except (ValueError, TypeError):
        description = None
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name) or len(name) > 64 or name != path.parent.name:
        errors.append(f"{label}: invalid skill name or folder mismatch")
    if not isinstance(description, str) or not description.strip() or len(description) > 1024:
        errors.append(f"{label}: invalid description scalar")
    if not content[match.end():].strip():
        errors.append(f"{label}: empty skill body")
    return name, description


def verify_commands(root, content, scripts, errors):
    """Check the PowerShell invocation forms used in the two command references."""
    for name in re.findall(r"\bnpm(?:\.cmd)? run ([\w:-]+)", content):
        if name not in scripts:
            errors.append(f"unknown npm script: {name}")
    for args in re.findall(r"gradlew\.bat\s+([^\n\x60]+)", content):
        for module, task in re.findall(r"(?:^|\s):([\w-]+):([\w-]+)", args):
            if module not in MODULES:
                errors.append(f"unknown Gradle module: {module}")
            if task == "bootRun" and module == "common-lib":
                errors.append("common-lib cannot run bootRun")
        for module, fqcn in re.findall(r":([\w-]+):test\s+--tests\s+([\w.]+)", args):
            folder = root / "backend-microservice" / module / "src/test/java"
            if not (folder / (fqcn.replace(".", "/") + ".java")).is_file():
                errors.append(f"missing Gradle test selector: {module}:{fqcn}")


def verify_repository(root, texts, errors):
    """Check assertions documented by this repo; never execute build tools."""
    def read(relative):
        try:
            return (root / relative).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            errors.append(f"{relative}: missing or unreadable evidence source")
            return ""

    backend = "backend-microservice/"
    settings = read(backend + "settings.gradle")
    modules = set(re.findall(r"include\s+'([^']+)'", settings))
    if modules != MODULES:
        errors.append("settings.gradle: module inventory changed; review AI documentation")
    build = read(backend + "build.gradle")
    for expected in ("JavaLanguageVersion.of(17)", "'3.4.4'", "'2024.0.1'", "useJUnitPlatform()"):
        if expected not in build:
            errors.append(f"build.gradle: documented assertion missing: {expected}")
    for module in sorted(MODULES):
        module_build = read(backend + module + "/build.gradle")
        if module != "common-lib" and "id 'org.springframework.boot'" not in module_build:
            errors.append(f"{module}: documented Boot application plugin missing")
        if module == "common-lib" and "id 'org.springframework.boot'" in module_build:
            errors.append("common-lib: library/bootRun assertion needs review")
    if "gradle-9.3.0-bin.zip" not in read(backend + "gradle/wrapper/gradle-wrapper.properties"):
        errors.append("wrapper: documented Gradle version changed")
    try:
        scripts = json.loads(read("FE/package.json"))["scripts"]
        if not isinstance(scripts, dict):
            raise ValueError("invalid scripts")
        for reference in ("AGENTS.md", "docs/ai/commands.md"):
            verify_commands(root, texts.get(root / reference, ""), scripts, errors)
        for key, expected in {"build": "vite build", "build:stage": "tsc -b && vite build --mode stage",
                              "dev": "vite", "preview": "vite preview"}.items():
            if scripts.get(key) != expected:
                errors.append(f"FE/package.json: documented script changed: {key}")
        if "test" in scripts or "lint" in scripts:
            errors.append("FE/package.json: test/lint scripts now exist; review AI documentation")
    except (ValueError, KeyError, TypeError):
        errors.append("FE/package.json: cannot verify script definitions")
    refs = set()
    for path, content in texts.items():
        relative = path.relative_to(root).as_posix()
        maintained_reference = relative in {
            "docs/ai/repository-map.md", "docs/ai/commands.md", "docs/ai/examples.md",
        } or relative.startswith("docs/ai/skills/")
        if path.suffix == ".md" and maintained_reference:
            refs.update(re.findall(r"\b[A-Z][A-Za-z0-9]*Test\b", content))
    actual = {p.stem for module in MODULES for p in
              (root / backend / module / "src/test").rglob("*.java")}
    for name in sorted(refs - actual):
        errors.append(f"referenced test class missing: {name}")
    return len(refs)


def check(root=ROOT, verify_source=True):
    root = Path(root).resolve()
    errors = []
    paths = {root / relative for relative in REQUIRED}
    paths.update(p for p in (root / "docs/ai").rglob("*") if p.suffix in {".md", ".py"} and p.is_file())
    canonical = sorted((root / "docs/ai/skills").glob("*/SKILL.md"))
    if not canonical:
        errors.append("docs/ai/skills: no canonical skills found")
    pending_readme = root / "ai-docs-pending/README.md"
    if pending_readme.exists():
        paths.add(pending_readme)
    adapters = {}
    for adapter in (root / "ai-docs-pending/.agents/skills").glob("*/SKILL.md"):
        if root / "docs/ai/skills" / adapter.parent.name / "SKILL.md" not in canonical:
            errors.append(f"{adapter.relative_to(root)}: orphan pending adapter")
    for skill in canonical:
        for base in ("ai-docs-pending/.agents/skills", ".agents/skills"):
            adapter = root / base / skill.parent.name / "SKILL.md"
            if adapter.exists():
                paths.add(adapter)
                adapters[adapter] = skill
    texts = {}
    for path in sorted(paths):
        label = path.relative_to(root).as_posix()
        if not path.resolve().is_relative_to(root):
            errors.append(f"{label}: file escapes repository")
            continue
        try:
            raw = path.read_bytes()
            content = raw.decode("utf-8").replace("\r\n", "\n")
        except (OSError, UnicodeError):
            errors.append(f"{label}: missing file or invalid UTF-8")
            continue
        texts[path] = content
        if not content.strip():
            errors.append(f"{label}: empty file")
        if "\r" in content:
            errors.append(f"{label}: unsupported bare carriage return")
        if not raw.endswith(b"\n"):
            errors.append(f"{label}: missing final newline")
        for number, line in enumerate(content.splitlines(), 1):
            if line.rstrip(" \t") != line:
                errors.append(f"{label}:{number}: trailing whitespace")
        if path.suffix == ".md" and re.search(r"\b(?:TODO|TBD|FIXME)\b|\[insert .*?\]", content, re.I):
            errors.append(f"{label}: unfinished scaffold")
    links = 0
    for path, content in texts.items():
        if path.suffix != ".md":
            continue
        label = path.relative_to(root).as_posix()
        prose = "\n".join(prose_lines(content, label, errors))
        for raw in re.findall(r"\[[^\]\n]+\]\((<[^>\n]+>|[^)\n]+)\)", prose):
            destination = raw.strip().strip("<>")
            parsed = urlsplit(destination)
            if parsed.scheme or parsed.netloc:
                continue
            target = (path.parent / unquote(parsed.path)).resolve() if parsed.path else path
            links += 1
            if not target.is_relative_to(root):
                errors.append(f"{label}: link escapes repository: {raw}")
            elif (not path.is_relative_to(root / "ai-docs-pending")
                  and target.is_relative_to(root / "ai-docs-pending")):
                errors.append(f"{label}: shared documentation depends on pending files: {raw}")
            elif not target.exists():
                errors.append(f"{label}: broken link: {raw}")
            elif parsed.fragment:
                try:
                    valid_anchor = target.suffix == ".md" and unquote(parsed.fragment) in anchors(target.read_text(encoding="utf-8"))
                except (OSError, UnicodeError):
                    valid_anchor = False
                if not valid_anchor:
                    errors.append(f"{label}: missing local heading: {raw}")
    fields = {}
    for path in canonical + list(adapters):
        if path in texts:
            fields[path] = skill_fields(texts[path], path.relative_to(root), errors)
    for adapter, canonical_path in adapters.items():
        if fields.get(adapter) != fields.get(canonical_path):
            errors.append(f"{adapter.relative_to(root)}: adapter metadata differs from canonical skill")
        reference = canonical_path.relative_to(root).as_posix()
        if reference not in texts.get(adapter, ""):
            errors.append(f"{adapter.relative_to(root)}: missing canonical skill reference")
    refs = verify_repository(root, texts, errors) if verify_source else 0
    return Result(errors, len(texts), links, len(canonical), refs)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    result = check()
    for error in result.errors:
        print(error)
    if result.errors:
        print(f"FAIL: {len(result.errors)} error(s)")
        return 1
    print(f"PASS: {result.files} files, {result.links} local links, "
          f"{result.skills} canonical skills, {result.test_references} test references")
    print("Includes untracked AI files. Excludes backups, app execution, external URLs and native discovery.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
