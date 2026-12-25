"""Behavioral checks using disposable fixtures, never application build or data."""

import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest


SPEC = importlib.util.spec_from_file_location("ai_docs_checker", Path(__file__).resolve().parents[1] / "check_docs.py")
CHECKER = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = CHECKER
SPEC.loader.exec_module(CHECKER)


class DocumentationChecks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ai-docs-check-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for name in CHECKER.REQUIRED:
            self.write(name, "# Guide\n")
        self.canonical = "docs/ai/skills/example/SKILL.md"
        self.write(self.canonical, self.skill("example"))
        self.write("backend-microservice/settings.gradle", "\n".join(
            f"include '{name}'" for name in sorted(CHECKER.MODULES)) + "\n")
        self.write("backend-microservice/build.gradle",
                   "JavaLanguageVersion.of(17)\n'3.4.4'\n'2024.0.1'\nuseJUnitPlatform()\n")
        self.write("backend-microservice/gradle/wrapper/gradle-wrapper.properties",
                   "distributionUrl=gradle-9.3.0-bin.zip\n")
        for name in CHECKER.MODULES:
            self.write(f"backend-microservice/{name}/build.gradle",
                       "// library\n" if name == "common-lib" else "id 'org.springframework.boot'\n")
        self.package = {"scripts": {"build": "vite build", "build:stage": "tsc -b && vite build --mode stage",
                                    "dev": "vite", "preview": "vite preview"}}
        self.write("FE/package.json", json.dumps(self.package) + "\n")

    def write(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode("utf-8"))
        return path

    def skill(self, name, body="Skill instructions.\n", description="Use for a specific task."):
        return f"---\nname: {name}\ndescription: {json.dumps(description)}\n---\n\n{body}"

    def errors(self):
        return "\n".join(CHECKER.check(self.root).errors)

    def test_valid_repository_without_git_or_pending(self):
        self.assertFalse((self.root / ".git").exists())
        self.assertFalse((self.root / "ai-docs-pending").exists())
        self.assertEqual([], CHECKER.check(self.root).errors)

    def test_untracked_markdown_and_python_whitespace(self):
        for name in ("docs/ai/new.md", "docs/ai/helper.py"):
            with self.subTest(name=name):
                path = self.write(name, "New content \n")
                self.assertIn("trailing whitespace", self.errors())
                path.write_text("New content\n", encoding="utf-8", newline="\n")
        self.assertEqual([], CHECKER.check(self.root).errors)

    def test_crlf_checkout_and_adapter_are_supported(self):
        self.write("ai-docs-pending/.agents/skills/example/SKILL.md",
                   self.skill("example", self.canonical + "\n"))
        for path in self.root.rglob("*"):
            if path.suffix in {".md", ".py"} and path.is_file():
                path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
        self.assertEqual([], CHECKER.check(self.root).errors)

    def test_bare_carriage_return_and_missing_final_newline(self):
        self.write("docs/ai/new.md", "First\rLast")
        errors = self.errors()
        self.assertIn("bare carriage return", errors)
        self.assertIn("missing final newline", errors)

    def test_missing_required_file(self):
        (self.root / "docs/ai/workflow.md").unlink()
        self.assertIn("docs/ai/workflow.md: missing file", self.errors())

    def test_broken_link_and_repository_escape(self):
        self.write("AGENTS.md", "[missing](missing.md)\n[outside](../outside.md)\n")
        errors = self.errors()
        self.assertIn("broken link", errors)
        self.assertIn("link escapes repository", errors)

    def test_external_url_and_fenced_example_are_not_local_links(self):
        self.write("AGENTS.md", "[web](https://example.invalid/missing)\n```text\n[example](missing.md)\n```\n")
        result = CHECKER.check(self.root)
        self.assertEqual([], result.errors)
        self.assertEqual(0, result.links)

    def test_unclosed_fence(self):
        self.write("AGENTS.md", "```text\nExample\n")
        self.assertIn("unclosed code fence", self.errors())

    def test_local_heading_and_duplicate_heading(self):
        self.write("docs/ai/workflow.md", "# Flow\n## Start here\n## Start here\n")
        self.write("AGENTS.md", "[step](docs/ai/workflow.md#start-here-1)\n")
        self.assertEqual([], CHECKER.check(self.root).errors)
        self.write("AGENTS.md", "[step](docs/ai/workflow.md#missing)\n")
        self.assertIn("missing local heading", self.errors())

    def test_skill_name_and_description_validation(self):
        self.write(self.canonical, self.skill("wrong-name"))
        self.assertIn("folder mismatch", self.errors())
        self.write(self.canonical, self.skill("example", description=""))
        self.assertIn("invalid description", self.errors())

    def test_unquoted_yaml_and_empty_skill_body_are_rejected(self):
        self.write(self.canonical, '---\nname: example\ndescription: invalid: scalar\n---\nBody\n')
        self.assertIn("invalid description", self.errors())
        self.write(self.canonical, self.skill("example", body=""))
        self.assertIn("empty skill body", self.errors())

    def test_pending_and_native_adapters(self):
        for base in ("ai-docs-pending/.agents/skills", ".agents/skills"):
            path = self.write(f"{base}/example/SKILL.md", self.skill("example", self.canonical + "\n"))
            self.assertEqual([], CHECKER.check(self.root).errors)
            path.write_text(self.skill("example", "Wrong reference.\n", "Different metadata."), encoding="utf-8", newline="\n")
            errors = self.errors()
            self.assertIn("adapter metadata differs", errors)
            self.assertIn("missing canonical skill reference", errors)
            path.unlink()
        self.assertEqual([], CHECKER.check(self.root).errors)

    def test_skill_count_is_not_fixed_at_two(self):
        self.write("docs/ai/skills/second/SKILL.md", self.skill("second"))
        self.write("docs/ai/skills/third/SKILL.md", self.skill("third"))
        result = CHECKER.check(self.root)
        self.assertEqual([], result.errors)
        self.assertEqual(3, result.skills)

    def test_backups_are_not_active_instructions(self):
        self.write("ai-docs-pending/backups/old/AGENTS.md", "[old](missing.md) \n")
        self.assertEqual([], CHECKER.check(self.root).errors)

    def test_valid_local_backup_is_not_a_portable_reference(self):
        self.write("ai-docs-pending/backups/old/AGENTS.md", "Old.\n")
        self.write("docs/ai/README.md", "[backup](../../ai-docs-pending/backups/old/AGENTS.md)\n")
        self.assertIn("depends on pending files", self.errors())

    def test_pending_adapter_must_have_a_canonical_source(self):
        self.write("ai-docs-pending/.agents/skills/retired/SKILL.md", self.skill("retired"))
        self.assertIn("orphan pending adapter", self.errors())

    def test_unknown_scripts_and_modules(self):
        self.write("AGENTS.md", "npm run missing-script\n")
        self.write("docs/ai/commands.md",
                   "~~~powershell\n.\\gradlew.bat :missing-service:test :common-lib:bootRun\n~~~\n")
        errors = self.errors()
        self.assertIn("unknown npm script", errors)
        self.assertIn("unknown Gradle module", errors)
        self.assertIn("common-lib cannot run bootRun", errors)

    def test_fully_qualified_selector_belongs_to_the_selected_module(self):
        self.write("docs/ai/commands.md", ".\\gradlew.bat :cart-service:test --tests example.CartTest\n")
        self.write("backend-microservice/order-service/src/test/java/example/CartTest.java", "class CartTest {}\n")
        self.assertIn("missing Gradle test selector", self.errors())
        self.write("backend-microservice/cart-service/src/test/java/example/CartTest.java", "class CartTest {}\n")
        self.assertEqual([], CHECKER.check(self.root).errors)

    def test_source_drift_and_missing_test_reference(self):
        self.package["scripts"]["lint"] = "eslint ."
        self.write("FE/package.json", json.dumps(self.package) + "\n")
        self.write("docs/ai/repository-map.md", "A reference to MissingContractTest.\n")
        errors = self.errors()
        self.assertIn("test/lint scripts now exist", errors)
        self.assertIn("referenced test class missing: MissingContractTest", errors)

    def test_task_records_keep_old_test_names(self):
        self.write("docs/ai/work/previous-task/work.md", "# Previous task\nPreviouslyNamedTest was renamed.\n")
        self.assertEqual([], CHECKER.check(self.root).errors)
        self.write("docs/ai/repository-map.md", "Current guidance refers to MissingCurrentTest.\n")
        self.assertIn("referenced test class missing: MissingCurrentTest", self.errors())

    def test_changed_module_and_java_version(self):
        self.write("backend-microservice/settings.gradle", "include 'other-service'\n")
        self.write("backend-microservice/build.gradle", "JavaLanguageVersion.of(21)\n")
        errors = self.errors()
        self.assertIn("module inventory changed", errors)
        self.assertIn("JavaLanguageVersion.of(17)", errors)


if __name__ == "__main__":
    unittest.main()
