import hashlib
import tempfile
import json
import re
import struct
import unittest
import zlib
from pathlib import Path

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "project-bootstrap"
MARKETPLACE = ROOT / ".agents" / "plugins" / "marketplace.json"
ROLE_SKILLS = (
    "project-bootstrap-manager",
    "project-bootstrap-master",
    "project-bootstrap-task",
    "project-bootstrap-state",
)
SKILLS = ROLE_SKILLS + ("project-bootstrap-transfer",)
TRANSFER_PROCEDURES = ('browser.md', 'extraction.md', 'reconstruction.md')
SHARED_REFERENCES = (
    "cloud-manager-delivery.md",
    "control-model.md",
    "evidence-and-authority.md",
    "recovery-and-continuity.md",
    "environments-git-portable-migration.md",
    "execution-profiles.md",
)
SHARED_TEMPLATES = (
    "cloud-to-codex-fallback.md",
    "manager-to-master.md",
    "master-to-task.md",
    "task-state.md",
    "task-checkpoint.md",
    "task-handoff.md",
)
BRAND_ASSETS = {
    "icon-master-1024.png": (1024, 1024),
    "icon-512.png": (512, 512),
    "icon-128.png": (128, 128),
    "icon-64.png": (64, 64),
    "icon-32.png": (32, 32),
    "icon-16.png": (16, 16),
    "icon-small-32.png": (32, 32),
    "icon-small-24.png": (24, 24),
    "icon-small-16.png": (16, 16),
}
SEMVER = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-(?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*)"
    r"(?:\.(?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*))*)?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$"
)
LINK = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
SCHEMA = ROOT / "tests" / "fixtures" / "plugin.schema-1.0.0.json"
SCHEMA_SHA256 = "0a4aad95ce337878ad38802ebf0daa3fde76abe3f65400c86bcbb1ec0b3ab883"
SECRET = re.compile(
    r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|"
    r"\b(?:(?:ghp|github_pat)_|sk-proj-)[A-Za-z0-9_-]{16,}\b"
)


def load_json(path: Path):
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def parse_frontmatter(path: Path):
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    if not lines or lines[0] != "---":
        raise AssertionError(f"{path} has no opening frontmatter delimiter")
    try:
        end = lines.index("---", 1)
    except ValueError as exc:
        raise AssertionError(f"{path} has no closing frontmatter delimiter") from exc
    fields = {}
    for line in lines[1:end]:
        if ":" not in line:
            raise AssertionError(f"{path} has invalid frontmatter line: {line}")
        key, value = line.split(":", 1)
        fields[key.strip()] = value.strip().strip('"').strip("'")
    return fields, text


def public_paths():
    # Standalone distribution inventory. Development also checks it against the release allowlist.
    prefix = "plugins/project-bootstrap/"
    plugin = {"plugin.json", ".codex-plugin/plugin.json", "README.md", "CHANGELOG.md",
              "skills/project-bootstrap-transfer/scripts/extract_history.py"}
    plugin.update("skills/project-bootstrap-transfer/references/" + name for name in TRANSFER_PROCEDURES)
    plugin.update("assets/" + name for name in BRAND_ASSETS)
    plugin.update("shared/references/" + name for name in SHARED_REFERENCES)
    plugin.update("shared/templates/" + name for name in SHARED_TEMPLATES)
    plugin.update("skills/" + name + "/SKILL.md" for name in SKILLS)
    plugin.update("skills/" + name + "/agents/openai.yaml" for name in SKILLS)
    plugin.update("docs/" + name for name in (
        "CHATGPT_CLOUD_MANAGER.md", "CHATGPT_CONTEXT_TRANSFER_EN.md",
        "CHATGPT_CONTEXT_TRANSFER_RU.md", "QUICK_START_RU.md", "USER_GUIDE_RU.md"))
    return {prefix + name for name in plugin} | {
        ".agents/plugins/marketplace.json", "README.md", "docs/MARKETPLACE_INSTALL_RU.md",
        "docs/TESTING.md", "tests/fixtures/plugin.schema-1.0.0.json",
        "tests/requirements.txt", "tests/test_package.py", "tests/test_transfer.py"}


def inventory(root, *, development=False):
    expected = public_paths()
    allowlist = root / "release/public-allowlist.txt"
    if development:
        entries = allowlist.read_text(encoding="utf-8").splitlines()
        if len(entries) != len(expected) or set(entries) != expected:
            raise AssertionError("Public inventory differs from release allowlist")
    actual = set()

    def walk(directory):
        for path in directory.iterdir():
            rel = path.relative_to(root).as_posix()
            if rel == ".git":
                continue
            if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
                raise AssertionError("Linked distribution entry: " + rel)
            if path.is_dir():
                if path.name in ("__pycache__", ".pytest_cache"):
                    raise AssertionError("Cache directory in distribution: " + rel)
                walk(path)
            else:
                actual.add(rel)

    if development:
        for directory in ("plugins", ".agents"):
            base = root / directory
            if base.is_symlink() or getattr(base, "is_junction", lambda: False)():
                raise AssertionError("Linked product tree")
            walk(base)
        for rel in expected:
            path = root / rel
            if path.is_file() and not path.is_symlink() and path.resolve() == path:
                actual.add(rel)
    else:
        walk(root)
    if actual != expected:
        raise AssertionError(f"Distribution mismatch: extra {sorted(actual - expected)}, missing {sorted(expected - actual)}")
    return actual


def product_text_files():
    for rel in sorted(public_paths()):
        if not rel.endswith(".png"):
            yield ROOT / rel


def text_findings(text):
    # Character classes keep the detector's own source from looking like a finding.
    patterns = {
        "placeholder": re.compile(r"\b(?:T[O]DO|T[B]D)\b|\[T[O]DO(?::[^\]]*)?\]", re.I),
        "local path": re.compile(r"(?:[A-Za-z]:[\\/]+(?:Users|Documents|Desktop)[\\/]+|/h[o]me/|/U[s]ers/)", re.I),
        "secret": SECRET,
    }
    return [label for label, pattern in patterns.items() if pattern.search(text)]


def valid_scenario_result(body):
    status = re.search(r"(?m)^Status: (NOT TESTED|PASS|FAIL|BLOCKED|OPEN|PARTIAL)(?: — .+)?$", body)
    if len(re.findall(r"(?m)^Status:", body)) != 1:
        return False
    if not status:
        return False
    if status[1] == "NOT TESTED":
        return True
    return all(re.search(rf"(?m)^{field}: \S", body)
               for field in ("Version", "Scope", "Evidence type", "Observation"))


def read_png_rgba_alpha(path: Path):
    data = path.read_bytes()
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise AssertionError(f"{path} is not a PNG")
    offset = 8
    header = None
    compressed = bytearray()
    while offset < len(data):
        length = struct.unpack(">I", data[offset : offset + 4])[0]
        chunk_type = data[offset + 4 : offset + 8]
        payload = data[offset + 8 : offset + 8 + length]
        crc = struct.unpack(">I", data[offset + 8 + length : offset + 12 + length])[0]
        if zlib.crc32(chunk_type + payload) & 0xFFFFFFFF != crc:
            raise AssertionError(f"{path} has an invalid PNG chunk CRC")
        offset += 12 + length
        if chunk_type == b"IHDR":
            header = struct.unpack(">IIBBBBB", payload)
        elif chunk_type == b"IDAT":
            compressed.extend(payload)
        elif chunk_type == b"IEND":
            break
    if header is None:
        raise AssertionError(f"{path} has no PNG IHDR")
    width, height, depth, color_type, compression, filtering, interlace = header
    if (depth, color_type, compression, filtering, interlace) != (8, 6, 0, 0, 0):
        raise AssertionError(f"{path} must be non-interlaced 8-bit RGBA PNG")
    stride = width * 4
    raw = zlib.decompress(bytes(compressed))
    if len(raw) != height * (stride + 1):
        raise AssertionError(f"{path} has an unexpected decompressed size")
    rows = []
    previous = bytearray(stride)
    cursor = 0
    for _ in range(height):
        filter_type = raw[cursor]
        current = bytearray(raw[cursor + 1 : cursor + 1 + stride])
        cursor += stride + 1
        for index in range(stride):
            left = current[index - 4] if index >= 4 else 0
            above = previous[index]
            upper_left = previous[index - 4] if index >= 4 else 0
            if filter_type == 1:
                current[index] = (current[index] + left) & 0xFF
            elif filter_type == 2:
                current[index] = (current[index] + above) & 0xFF
            elif filter_type == 3:
                current[index] = (current[index] + ((left + above) // 2)) & 0xFF
            elif filter_type == 4:
                estimate = left + above - upper_left
                distances = (
                    abs(estimate - left),
                    abs(estimate - above),
                    abs(estimate - upper_left),
                )
                predictor = (left, above, upper_left)[distances.index(min(distances))]
                current[index] = (current[index] + predictor) & 0xFF
            elif filter_type != 0:
                raise AssertionError(f"{path} uses unknown PNG filter {filter_type}")
        rows.append(current)
        previous = current
    alpha = [row[index] for row in rows for index in range(3, stride, 4)]
    return (width, height), rows, alpha


class SecretDetectorTests(unittest.TestCase):
    def test_github_pat_underscore_prefixes_are_detected(self):
        for prefix in ("ghp_", "github_pat_"):
            with self.subTest(prefix=prefix):
                token = prefix + "A" * 36
                self.assertIsNotNone(SECRET.search("token=" + token))

    def test_github_hyphen_prefixes_are_not_pats(self):
        for prefix in ("ghp-", "github_pat-"):
            with self.subTest(prefix=prefix):
                self.assertIsNone(SECRET.search(prefix + "A" * 36))

    def test_other_supported_secret_families_are_detected(self):
        samples = ["sk-proj-" + "A" * 36]
        samples.extend(
            "-----BEGIN " + kind + "PRIVATE KEY-----"
            for kind in ("", "RSA ", "EC ", "OPENSSH ")
        )
        for sample in samples:
            with self.subTest(sample=sample):
                self.assertIsNotNone(SECRET.search(sample))


class PackageContractTests(unittest.TestCase):
    def test_portable_manifest_validates_against_declared_official_schema(self):
        # Git may materialize the public JSON fixture with CRLF on Windows.
        schema_bytes = SCHEMA.read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(SCHEMA_SHA256, hashlib.sha256(schema_bytes).hexdigest())
        schema = load_json(SCHEMA)
        manifest = load_json(PLUGIN / "plugin.json")
        self.assertEqual(schema["$id"], manifest["$schema"])
        Draft202012Validator.check_schema(schema)
        errors = list(Draft202012Validator(schema).iter_errors(manifest))
        self.assertEqual([], [error.message for error in errors])

    def test_schema_rejects_return_of_top_level_interface(self):
        manifest = load_json(PLUGIN / "plugin.json")
        manifest["interface"] = load_json(PLUGIN / ".codex-plugin" / "plugin.json")["interface"]
        errors = list(Draft202012Validator(load_json(SCHEMA)).iter_errors(manifest))
        self.assertTrue(any(
            error.validator == "additionalProperties" and "interface" in error.message
            for error in errors
        ), "the original forbidden top-level interface must fail schema validation")

    def test_expected_layout_exists(self):
        expected = [
            MARKETPLACE,
            PLUGIN / "plugin.json",
            PLUGIN / ".codex-plugin" / "plugin.json",
            PLUGIN / "README.md",
            PLUGIN / "CHANGELOG.md",
            PLUGIN / "docs" / "QUICK_START_RU.md",
            PLUGIN / "docs" / "USER_GUIDE_RU.md",
            PLUGIN / "docs" / "CHATGPT_CLOUD_MANAGER.md",
            ROOT / "README.md",
            ROOT / "docs" / "TESTING.md",
            ROOT / "docs" / "MARKETPLACE_INSTALL_RU.md",
        ]
        expected.extend(PLUGIN / "skills" / name / "SKILL.md" for name in SKILLS)
        expected.extend(
            PLUGIN / "shared" / "references" / name for name in SHARED_REFERENCES
        )
        expected.extend(
            PLUGIN / "shared" / "templates" / name for name in SHARED_TEMPLATES
        )
        expected.extend(PLUGIN / "assets" / name for name in BRAND_ASSETS)
        missing = [str(path.relative_to(ROOT)) for path in expected if not path.is_file()]
        self.assertEqual([], missing, f"missing required files: {missing}")

    def test_marketplace_contract(self):
        data = load_json(MARKETPLACE)
        self.assertEqual("gipsy-project-bootstrap", data["name"])
        self.assertEqual("Project Bootstrap", data["interface"]["displayName"])
        self.assertEqual(1, len(data["plugins"]))
        entry = data["plugins"][0]
        self.assertEqual("project-bootstrap", entry["name"])
        self.assertEqual(
            {"source": "local", "path": "./plugins/project-bootstrap"},
            entry["source"],
        )
        self.assertEqual(
            {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
            entry["policy"],
        )
        self.assertNotIn("products", entry["policy"])
        self.assertEqual("Developer Tools", entry["category"])
        source = (ROOT / entry["source"]["path"]).resolve()
        self.assertTrue(source.is_dir())
        self.assertEqual(PLUGIN.resolve(), source)

    def test_portable_and_compatibility_manifests_are_consistent(self):
        portable = load_json(PLUGIN / "plugin.json")
        compat = load_json(PLUGIN / ".codex-plugin" / "plugin.json")
        self.assertEqual(
            "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
            portable["$schema"],
        )
        for manifest in (portable, compat):
            self.assertEqual("project-bootstrap", manifest["name"])
            self.assertEqual("0.2.4", manifest["version"])
            self.assertRegex(manifest["version"], SEMVER)
            self.assertTrue(manifest["description"].strip())
            self.assertEqual("Gipsy", manifest["author"]["name"])
            self.assertEqual(
                "https://github.com/gipsy-teapsy/project-bootstrap",
                manifest["repository"],
            )
            self.assertNotIn("license", manifest)
            self.assertNotIn("apps", manifest)
            self.assertNotIn("mcpServers", manifest)
        self.assertEqual("./skills/", compat["skills"])
        self.assertEqual(portable["extensions"]["com.openai"]["interface"], compat["interface"])
        interface = compat["interface"]
        self.assertEqual("Project Bootstrap", interface["displayName"])
        self.assertEqual("Gipsy", interface["developerName"])
        self.assertEqual("Developer Tools", interface["category"])
        self.assertIsInstance(interface["capabilities"], list)
        self.assertGreater(len(interface["capabilities"]), 0)
        self.assertIsInstance(interface["defaultPrompt"], list)
        self.assertGreater(len(interface["defaultPrompt"]), 0)
        self.assertLessEqual(len(interface["defaultPrompt"]), 3)
        self.assertTrue(all(len(item) <= 128 for item in interface["defaultPrompt"]))
        self.assertEqual("./assets/icon-master-1024.png", interface["logo"])
        self.assertEqual("./assets/icon-64.png", interface["composerIcon"])
        for field in ("logo", "composerIcon"):
            self.assertTrue((PLUGIN / interface[field]).resolve().is_file())

    def test_brand_assets_are_exact_rgba_png_set(self):
        assets = PLUGIN / "assets"
        self.assertEqual(sorted(BRAND_ASSETS), sorted(path.name for path in assets.iterdir()))
        for name, expected_size in BRAND_ASSETS.items():
            with self.subTest(name=name):
                size, rows, alpha = read_png_rgba_alpha(assets / name)
                self.assertEqual(expected_size, size)
                self.assertEqual(0, min(alpha), "transparent pixels are required")
                self.assertEqual(255, max(alpha), "opaque symbol pixels are required")
                self.assertTrue(any(0 < value < 255 for value in alpha))
                width, height = size
                corner_indexes = (0, width - 1, (height - 1) * width, width * height - 1)
                self.assertTrue(all(alpha[index] == 0 for index in corner_indexes))
                edge_alpha = (
                    [rows[0][index] for index in range(3, width * 4, 4)]
                    + [rows[-1][index] for index in range(3, width * 4, 4)]
                    + [row[3] for row in rows[1:-1]]
                    + [row[-1] for row in rows[1:-1]]
                )
                self.assertFalse(any(value == 255 for value in edge_alpha))

    def test_manager_skill_frontmatter_and_links(self):
        self._assert_skill("project-bootstrap-manager")
        manager = (
            PLUGIN / "skills" / "project-bootstrap-manager" / "SKILL.md"
        ).read_text(encoding="utf-8")
        self.assertIn("USER-FACING → user's language", manager)
        self.assertIn(
            "AGENT-FACING → English by default where appropriate", manager
        )

    def test_shared_core_owns_manual_assignment_presentation(self):
        artifact = (PLUGIN / "docs/CHATGPT_CLOUD_MANAGER.md").read_text("utf-8")
        core = (PLUGIN / "shared/references/control-model.md").read_text("utf-8")
        sequence = core.split("## Copyable assignments\n", 1)[1].split("\n## ", 1)[0].strip()
        self.assertIn(sequence, artifact)
        steps = re.findall(r"(?m)^[1-4]\. (.+)$", sequence)
        self.assertEqual(len(steps), 4, "F2: recipient-specific sequence")
        for step, expected in zip(steps, (
            ("When useful", "destination or required attachments for this recipient", "when both are obvious"),
            ("complete copyable fenced", "required files or evidence, reply language and intended reviewer", "nested code"),
            ("When advice applies", "model name and version", "after that recipient's block", "one short reason"),
            ("after the ready items",),
        ), strict=True):
            for phrase in expected:
                self.assertIn(phrase, step, "F2: recipient-specific sequence")
        # The affirmative instruction must start its own sentence. The same words
        # after "Never" do not establish this requirement.
        self.assertRegex(steps[1], r"(?i)(?:^|(?<=\.)\s+)preserve nested code with a homogeneous outer fence longer than "
                         r"the longest inner run of the same delimiter\.",
                         "R2: homogeneous longer outer fence requirement")
        self.assertNotRegex(steps[1], r"(?i)\b(?:never|do not)\s+use\s+(?:a\s+)?(?:homogeneous\s+)?longer outer fence\b",
                            "R2: homogeneous longer outer fence requirement")
        for path in ("skills/project-bootstrap-manager/SKILL.md",
                     "skills/project-bootstrap-master/SKILL.md",
                     "shared/references/cloud-manager-delivery.md"):
            with self.subTest(path=path):
                self.assertIn("Shared Core's Copyable assignments", (PLUGIN / path).read_text("utf-8"))
        self.assertNotIn("PROMPT → RECOMMENDATION → REASON → COMMENTARY", artifact)
        self.assertNotIn("with no ordinary preamble or label", artifact)

    def test_explanation_request_does_not_implicitly_create_a_handoff(self):
        manager = (PLUGIN / "skills" / "project-bootstrap-manager" / "SKILL.md").read_text(
            encoding="utf-8"
        )
        artifact = (PLUGIN / "docs" / "CHATGPT_CLOUD_MANAGER.md").read_text(
            encoding="utf-8"
        )

        for text in (manager, artifact):
            self.assertIn("Answer explanation and advice requests completely first", text)
            self.assertIn("Prepare a handoff when requested or needed", text)
            self.assertIn("optional offer of a handoff", text)

    def test_model_presentation_has_exact_tokens_and_evidence_safe_fallback(self):
        labels = {"LOW": "Низкое", "MEDIUM": "Среднее", "HIGH": "Высокое",
                  "XHIGH": "Очень высокое", "MAX": "Максимальное"}
        for path in (PLUGIN / "shared/references/execution-profiles.md",
                     PLUGIN / "docs/CHATGPT_CLOUD_MANAGER.md"):
            text = path.read_text("utf-8").split("## Presentation\n", 1)[1]
            with self.subTest(path=path.name):
                self.assertEqual(labels, dict(re.findall(
                    r"(?m)^\| (LOW|MEDIUM|HIGH|XHIGH|MAX) \| ([^|]+?) \|$", text)))
                self.assertIn("Copy the mapped label verbatim, including its ending", text)
                self.assertRegex(text, r"hypothetical model confirmed at MEDIUM — \*\*[^*]+ — Среднее\*\*\.")
                self.assertIn("**<Exact Model Name and Version> — <Exact Localized Reasoning Label>**", text)
                self.assertIn("Use Shared Core for advice eligibility and placement.", text)
                self.assertIn("«уровень рассуждения»", text)
                self.assertIn("Keep actual product and model names unchanged", text)
                self.assertRegex(text, r"Pair it with a level only if supported, otherwise use the destination's default")
                self.assertRegex(text, r"Show a comparison table only when useful.*?setup.*?material decision.*?request")

    def test_manager_onboarding_offers_optional_cloud_first_path(self):
        manager = (
            PLUGIN / "skills" / "project-bootstrap-manager" / "SKILL.md"
        ).read_text(encoding="utf-8")
        for marker in (
            "## Onboarding paths",
            "CHATGPT_CLOUD_MANAGER.md",
            "Cloud-first",
            "Codex-first",
            "not mandatory",
            "established project work",
        ):
            self.assertIn(marker, manager)

    def test_coordination_compression_has_one_shared_core_owner(self):
        control = (
            PLUGIN / "shared" / "references" / "control-model.md"
        ).read_text(encoding="utf-8")
        artifact = (
            PLUGIN / "docs" / "CHATGPT_CLOUD_MANAGER.md"
        ).read_text(encoding="utf-8")
        other_contracts = (
            PLUGIN / "skills" / "project-bootstrap-manager" / "SKILL.md",
            PLUGIN / "skills" / "project-bootstrap-master" / "SKILL.md",
            PLUGIN / "skills" / "project-bootstrap-task" / "SKILL.md",
            PLUGIN / "skills" / "project-bootstrap-state" / "SKILL.md",
            PLUGIN / "shared" / "references" / "cloud-manager-delivery.md",
        )
        markers = (
            "ONE OWNER → ONE EVIDENCE PACKET → ONE REVIEW",
            "NO NEW EVIDENCE → NO NEW HANDOFF",
            "CORRECTNESS > COORDINATION COMPRESSION",
            "CAPABILITY AVAILABLE ≠ CAPABILITY MUST CONTROL THE WORKFLOW",
        )
        for marker in markers:
            with self.subTest(marker=marker):
                self.assertEqual(1, control.count(marker))
                self.assertEqual(1, artifact.count(marker))
                for path in other_contracts:
                    self.assertNotIn(marker, path.read_text(encoding="utf-8"))

    def test_external_capabilities_do_not_take_parallel_orchestration_ownership(self):
        control = (
            PLUGIN / "shared" / "references" / "control-model.md"
        ).read_text(encoding="utf-8")
        artifact = (
            PLUGIN / "docs" / "CHATGPT_CLOUD_MANAGER.md"
        ).read_text(encoding="utf-8")
        master = (
            PLUGIN / "skills" / "project-bootstrap-master" / "SKILL.md"
        ).read_text(encoding="utf-8")
        marker = "ONE ORCHESTRATION OWNER AT A TIME"
        self.assertEqual(1, control.count(marker))
        self.assertEqual(1, artifact.count(marker))

        decision_order = (
            "USER INTENT",
            "COMPLEXITY / RISK / DURABILITY",
            "SMALLEST SUFFICIENT WORKFLOW",
            "AVAILABLE CAPABILITIES",
            "SELECT BOUNDED SPECIALIST OR EXTERNAL WORKFLOW",
        )
        for item in decision_order:
            self.assertIn(item, control)
        positions = [control.index(item) for item in decision_order]
        self.assertEqual(sorted(positions), positions)
        for phrase in (
            "one bounded stage",
            "reuse existing specification, plan, task, verification",
            "return orchestration to Project Bootstrap",
            "explicitly asks another lifecycle system to own the entire",
        ):
            self.assertIn(phrase, control)
        self.assertIn("bounded specialist capability", master)
        self.assertIn("reuse existing", master.lower())

    def test_bounded_external_stage_checks_prerequisites_and_user_gates(self):
        control = (PLUGIN / "shared" / "references" / "control-model.md").read_text(
            encoding="utf-8"
        )
        master = (PLUGIN / "skills" / "project-bootstrap-master" / "SKILL.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("CAPABILITY SELECTED ≠ STAGE IS EXECUTABLE", control)
        self.assertRegex(control, r"(?is)before invoking.*?prerequisites.*?when practical")
        self.assertRegex(control, r"(?is)do not.*?predictably unusable.*?prerequisite failure")
        self.assertIn("current project state", control)
        self.assertIn("Reuse a valid prerequisite artifact", control)
        self.assertIn("substantive prerequisite stage", control)
        self.assertIn("must not insert a user approval gate merely", control)
        self.assertIn("Accepted architecture and external artifacts remain usable", control)
        self.assertRegex(master, r"(?is)prerequisite and effect checks before invoking a bounded specialist")
        self.assertIn("unnecessary external approval gate", master)
        self.assertNotIn("Spec Kit", control)
        self.assertNotIn("Superpowers", control)

    def test_role_is_not_chat_or_mandatory_new_session(self):
        control = (PLUGIN / "shared" / "references" / "control-model.md").read_text(
            encoding="utf-8"
        )
        manager = (PLUGIN / "skills" / "project-bootstrap-manager" / "SKILL.md").read_text(
            encoding="utf-8"
        )
        master = (PLUGIN / "skills" / "project-bootstrap-master" / "SKILL.md").read_text(
            encoding="utf-8"
        )
        for marker in ("ROLE ≠ CHAT", "TASK ROLE ≠ NEW SESSION REQUIRED"):
            self.assertEqual(1, control.count(marker))
        self.assertIn("known from the current context or durable evidence", control)
        self.assertIn("do not invent an unknown context", control)
        self.assertIn("physical execution topology only when", control)
        self.assertIn("rather than asking the user to label a chat", manager)
        self.assertIn("Reuse a known suitable execution context", master)
        self.assertNotIn("TASK ≠ SUBAGENT", control)

    def test_normal_task_result_is_not_durable_handoff_terminology(self):
        task = (
            PLUGIN / "skills" / "project-bootstrap-task" / "SKILL.md"
        ).read_text(encoding="utf-8")
        master = (
            PLUGIN / "skills" / "project-bootstrap-master" / "SKILL.md"
        ).read_text(encoding="utf-8")
        recovery = (
            PLUGIN / "shared" / "references" / "recovery-and-continuity.md"
        ).read_text(encoding="utf-8")
        handoff = (
            PLUGIN / "shared" / "templates" / "task-handoff.md"
        ).read_text(encoding="utf-8")
        self.assertIn("NORMAL TASK RESULT ≠ DURABLE HANDOFF", recovery)
        self.assertNotIn("hand off only after convergence", task)
        self.assertIn("return the normal Task result", task)
        self.assertIn("Task results, checkpoints, and durable handoffs", master)
        self.assertIn("Do not label a normal Task response as a Handoff", handoff)

    def test_agent_generated_terminology_is_translated_for_the_user(self):
        control = (
            PLUGIN / "shared" / "references" / "control-model.md"
        ).read_text(encoding="utf-8")
        manager = (
            PLUGIN / "skills" / "project-bootstrap-manager" / "SKILL.md"
        ).read_text(encoding="utf-8")

        self.assertIn("any uncertainty in ordinary language", control)
        self.assertIn("Use internal terms only where they help identify evidence", control)
        self.assertIn("Explain agent-generated terms in ordinary language", manager)
        self.assertIn("internal term secondarily", manager)

    def test_disclosure_preserves_plain_language_without_global_length_rules(self):
        for path in (PLUGIN / "shared/references/control-model.md",
                     PLUGIN / "docs/CHATGPT_CLOUD_MANAGER.md"):
            text = path.read_text("utf-8").split("## User-facing disclosure\n", 1)[1]
            with self.subTest(path=path.name):
                self.assertIn("AGENT-GENERATED TERMINOLOGY IS NOT EVIDENCE OF USER EXPERTISE", text)
                self.assertIn("finding, its practical consequence and any uncertainty in ordinary language", text)
                self.assertIn("simplifying that part while preserving necessary detail elsewhere", text)
                self.assertIn("check the evidence and revise it when warranted", text)

    def test_profile_configuration_and_destination_evidence(self):
        profile = (PLUGIN / "shared/references/execution-profiles.md").read_text("utf-8")
        config = profile.split("## Initial configuration\n")[1].split("## Evidence and reuse")[0]
        self.assertIn("Recommend **Balanced** when no resource preference is established", config)
        for preference in ("Economy", "Balanced", "Quality priority", "Custom"):
            self.assertIn(f"**{preference}**", config)
        self.assertIn("assignment override first, then the most specific applicable specialist or role preference", config)
        self.assertIn("Continue ordinary project discussion when the plan, billing or selector is unknown", config)
        evidence = profile.split("## Evidence and reuse\n")[1].split("## Model choice")[0]
        self.assertIn("An API model card applies to that API", evidence)
        self.assertIn("actual selector or runtime schema takes precedence", evidence)
        self.assertIn("one bounded check of current first-party documentation for the destination", evidence)
        self.assertIn("Refresh only the affected facts", evidence)
        self.assertIn("New assignments and elapsed time alone are insufficient", evidence)
        self.assertIn("an unsuitable result", evidence)
        self.assertNotRegex(profile, r"https?://|(?i:\bGPT-[\dX-Z]|generation\s+\d|\b(?:Plus|Pro|Business|Enterprise)\b)")
        self.assertNotIn("MUST explicitly invite", profile)
        self.assertNotIn("PRIMARY LINEUP FIRST", profile)

    def test_effort_and_migration_protect_persistent_context(self):
        for relative in ("shared/references/execution-profiles.md", "docs/CHATGPT_CLOUD_MANAGER.md"):
            with self.subTest(path=relative):
                profile = (PLUGIN / relative).read_text("utf-8")
                model = profile.split("## Model choice and continuity\n", 1)[1].split("## Reasoning effort", 1)[0]
                for rule in ("prefer keeping an appropriate established model", "Adjust supported effort",
                             "A switch may shorten the supplied history",
                             "An effort adjustment also provides no guarantee", "State or an authorized Transfer",
                             "single-model preference until the owner changes it"):
                    self.assertIn(rule, model)
                self.assertRegex(model, r"automatic selector can change models, confirm that the intended model is "
                                        r"selected explicitly and supports the requested effort before advising an "
                                        r"effort-only change", "F2: effort-only selector guard")
                self.assertIn("If the client cannot hold that model, describe the possible switch", model)
                effort = profile.split("## Reasoning effort\n", 1)[1].split("## Presentation", 1)[0]
                self.assertIn("Separate reasoning effort from speed settings and special modes", effort)
                self.assertIn("advise the destination's default without inventing a level", effort)

    def test_cloud_local_mutable_workspace_routes_to_codex_by_default(self):
        cloud = (
            PLUGIN / "shared" / "references" / "cloud-manager-delivery.md"
        ).read_text(encoding="utf-8")
        artifact = (
            PLUGIN / "docs" / "CHATGPT_CLOUD_MANAGER.md"
        ).read_text(encoding="utf-8")
        for text in (cloud, artifact):
            self.assertIn("Cloud Manager → Codex", text)
            self.assertIn("exact required workspace", text)
            self.assertIn("Do not suggest ChatGPT Work as an exploratory intermediate hop", text)
            self.assertIn("direct Cloud → Codex", text)

    def test_copy_ready_prompt_uses_plain_fenced_text_presentation(self):
        manager = (
            PLUGIN / "skills" / "project-bootstrap-manager" / "SKILL.md"
        ).read_text(encoding="utf-8")
        artifact = (
            PLUGIN / "docs" / "CHATGPT_CLOUD_MANAGER.md"
        ).read_text(encoding="utf-8")
        for text in (manager, artifact):
            section = text.split("Codex handoff presentation", 1)[1]
            section = section.split("\n## ", 1)[0]

            self.assertIn("Copyable assignments", section)
            self.assertIn("Use Execution Profiles to select and localize settings when advice applies.", section)
            formats = text.split("Output format selection", 1)[1].split("Codex handoff presentation", 1)[0]
            self.assertIn("plain fenced `text` block", formats)
            self.assertIn("Writing Block", formats)
            self.assertIn("Standalone artifacts", formats)

    def test_new_project_discovery_is_incremental_before_solutioning(self):
        control = (
            PLUGIN / "shared" / "references" / "control-model.md"
        ).read_text(encoding="utf-8")
        manager = (
            PLUGIN / "skills" / "project-bootstrap-manager" / "SKILL.md"
        ).read_text(encoding="utf-8")
        for phrase in (
            "most important unknown about the desired outcome",
            "Usually ask one primary question at a time",
            "small tightly coupled group",
            "architecture, stack, tooling, repository layout, or release process",
        ):
            self.assertIn(phrase, control)
        self.assertIn("Resolve consequential unknowns incrementally", manager)
        self.assertIn("Across new, portable, and migration work", control)
        self.assertIn("determining facts are known or the choice is already accepted", control)
        self.assertIn("“portable” alone does not determine", control)

    def test_participation_question_is_about_project_development(self):
        manager = (PLUGIN / "skills" / "project-bootstrap-manager" / "SKILL.md").read_text(
            encoding="utf-8"
        )
        self.assertIn("decisions about developing the project", manager)
        self.assertIn("not in using the future product", manager)
        for option in ("Совместно", "По ключевым решениям", "Делегированно"):
            self.assertIn(option, manager)

    def test_quick_start_project_instructions_match_canonical_and_generated(self):
        paths = (
            PLUGIN / "shared/references/cloud-manager-delivery.md",
            PLUGIN / "docs/QUICK_START_RU.md",
            PLUGIN / "docs/CHATGPT_CLOUD_MANAGER.md",
        )
        blocks = []
        for path in paths:
            text = path.read_text(encoding="utf-8")
            section = re.search(r"(?ms)^#{2,4} (?:Готовый блок )?Project Instructions\s*\n(.*?)(?=^#{1,4} |\Z)", text)
            self.assertIsNotNone(section, f"copyable Project Instructions missing in {path.name}")
            fenced = re.findall(r"(?ms)^```text\n(.*?)^```", section.group(1))
            self.assertEqual(1, len(fenced), f"one complete activation block required in {path.name}")
            blocks.append(fenced[0].strip())
        self.assertEqual(blocks[0], blocks[1], "Quick Start activation instructions drifted from their source")
        self.assertEqual(blocks[0], blocks[2], "generated activation instructions drifted from their source")

    def test_cloud_artifact_supports_chat_attachment_and_project_source(self):
        cloud = (
            PLUGIN / "shared" / "references" / "cloud-manager-delivery.md"
        ).read_text(encoding="utf-8")
        artifact = (
            PLUGIN / "docs" / "CHATGPT_CLOUD_MANAGER.md"
        ).read_text(encoding="utf-8")
        for text in (cloud, artifact):
            self.assertRegex(text, r"(?m)^#{3,4} Вариант 1 .* обычному чату$")
            self.assertRegex(text, r"(?m)^#{3,4} Вариант 2 .* ChatGPT Project$")
        setup = cloud.split("## Подключение к ChatGPT", 1)[1].split("## Project Instructions", 1)[0]
        self.assertIn("для одного разговора", setup)
        self.assertIn("для долгой работы в нескольких чатах", setup)
        self.assertIn("Настройки Project Instructions для этого варианта не нужны", setup)

    def test_task_results_are_required_while_durable_artifacts_remain_lazy(self):
        task = (
            PLUGIN / "skills" / "project-bootstrap-task" / "SKILL.md"
        ).read_text(encoding="utf-8")
        recovery = (
            PLUGIN / "shared" / "references" / "recovery-and-continuity.md"
        ).read_text(encoding="utf-8")
        handoff = (
            PLUGIN / "shared" / "templates" / "task-handoff.md"
        ).read_text(encoding="utf-8")
        self.assertIn("Every separate Task returns a usable result", task)
        self.assertIn("PASS, FAIL, NOT TESTED, OPEN, or BLOCKED", task)
        self.assertIn("normal Task result is evidence for the designated reviewer", recovery)
        self.assertIn("does not require a durable Handoff artifact", recovery)
        self.assertIn("For short work, return the result in the normal response", handoff)
        self.assertIn("durable completed cross-role result", handoff)

    def test_master_review_compresses_coordination_without_hiding_misses(self):
        master = (
            PLUGIN / "skills" / "project-bootstrap-master" / "SKILL.md"
        ).read_text(encoding="utf-8")
        for marker in (
            "review the complete available result",
            "one consolidated correction request",
            "review miss",
            "Correct the gap rather than leaving the project incorrect",
            "current access",
            "existing authority",
            "substantive check",
            "Existing applicable CHANGE authority",
            "freshly verified baseline",
            "Confirmed completion or release by the previous writer",
            "Preserve unrelated changes",
            "bounded, understood, reversible",
            "original symptom and affected relationships",
            "external obligations, permissions or acceptance criteria",
            "independent review",
            "withhold the repair",
            "one-active-writer boundary",
            "directly observable",
            "cheaper and clearer",
        ):
            self.assertIn(marker, master)

    def test_user_expertise_requires_user_attributed_evidence(self):
        control = (
            PLUGIN / "shared" / "references" / "control-model.md"
        ).read_text(encoding="utf-8")
        evidence = (
            PLUGIN / "shared" / "references" / "evidence-and-authority.md"
        ).read_text(encoding="utf-8")
        manager = (
            PLUGIN / "skills" / "project-bootstrap-manager" / "SKILL.md"
        ).read_text(encoding="utf-8")
        marker = "AGENT-GENERATED TERMINOLOGY IS NOT EVIDENCE OF USER EXPERTISE"
        self.assertEqual(1, control.count(marker))
        self.assertIn("user-attributed or user-accepted communication preference", evidence)
        self.assertIn("unclear provenance", evidence)
        self.assertIn("A request to explain one term calls for simplifying that part", control)
        self.assertIn("Shared Core user-facing disclosure contract", manager)

    def test_portable_credentials_are_gated_and_reuse_accepted_strategy(self):
        environments = (
            PLUGIN
            / "shared"
            / "references"
            / "environments-git-portable-migration.md"
        ).read_text(encoding="utf-8")
        evidence = (
            PLUGIN / "shared" / "references" / "evidence-and-authority.md"
        ).read_text(encoding="utf-8")
        self.assertIn("NO PORTABILITY NEED → NO PORTABLE CREDENTIALS WORKFLOW", environments)
        self.assertIn("NO AUTHENTICATED SERVICE → NO CREDENTIAL STORAGE DISCUSSION", environments)
        self.assertIn("credential availability or placement affects the next work", environments)
        self.assertIn("still-applicable accepted credential strategy", environments)
        self.assertIn("credentials configured separately on each machine", environments)
        self.assertIn(
            "credentials stored with the portable working environment but outside Git",
            environments,
        )
        self.assertIn("Do not standardize an encrypted credential store", environments)
        self.assertIn("Do not silently collapse", environments)
        self.assertIn("Participation", environments)
        self.assertIn("Never persist credentials", evidence)

    def test_targeted_runtime_gate_records_user_accepted_pass_without_blanket_pass(self):
        testing = (ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8")
        scenarios = (
            "Cloud: first-use auto-establish",
            "Cloud: reuse after auto-establish",
            "Cloud: normal engineering reuse",
            "Spec Kit: missing prerequisite",
            "Spec Kit: satisfied-prerequisite control",
        )
        targeted = testing.split("## Targeted 0.1.7 runtime regression", 1)[1]
        targeted = targeted.split("## Behavioral lifecycle", 1)[0]
        self.assertEqual(len(scenarios), len(re.findall(r"(?m)^### ", targeted)))
        for scenario in scenarios:
            with self.subTest(scenario=scenario):
                block = re.search(
                    rf"(?ms)^### {re.escape(scenario)}\s*$"
                    rf"(?P<body>.*?)(?=^### |^## |\Z)",
                    targeted,
                )
                self.assertIsNotNone(block, f"missing targeted scenario: {scenario}")
                if scenario.startswith("Cloud:"):
                    self.assertIn("Status: PASS", block.group("body"))
                    self.assertIn("user-reported", block.group("body"))
                    self.assertNotIn("READY FOR TARGETED RERUN", block.group("body"))
                else:
                    self.assertIn("Status: PASS", block.group("body"))
                    self.assertNotIn("READY FOR TARGETED RERUN", block.group("body"))
        self.assertIn("model-guidance selection/reuse/refresh behavior accepted", testing)
        self.assertIn("INVALID UX EXPECTATION", testing)
        self.assertIn("Exactly three Cloud scenarios formed the accepted runtime gate", targeted)
        self.assertIn("Model-guidance: CLOSED", targeted)
        self.assertIn("No new Cloud runtime was performed in this release task", targeted)
        self.assertIn("Run B/C only after A PASS", targeted)
        self.assertIn("preserve the visible sources", targeted)
        self.assertIn("strict known-model presentation where demonstrated", testing)
        self.assertIn("BLOCKED_BY_MISSING_INPUT is correct behavior", testing)
        self.assertIn("Historical SEO Daemon regression evidence", testing)
        self.assertIn("not that subagents are invalid", testing)
        self.assertIn("outside the user-authorized workspace", testing)
        self.assertIn("Ask before creating a harness root", testing)
        self.assertIn("PB-017-Final-SpecKit-Harness-20261003-165946-993e1d", testing)
        self.assertIn("ENVIRONMENT BLOCKER", testing)
        self.assertIn("NO behavioral evidence", testing)

    def test_task_policy_references_do_not_require_repeated_metadata(self):
        task_prompt = (
            PLUGIN / "shared" / "templates" / "master-to-task.md"
        ).read_text(encoding="utf-8")
        for marker in (
            "stable canonical policy location is sufficient",
            "revision or version only when",
            "minimum necessary excerpt",
            "task-specific deviation",
            "Do not add an empty policy metadata block",
        ):
            self.assertIn(marker, task_prompt)


    def test_templates_keep_execution_advice_outside_the_assignment(self):
        for name in ("manager-to-master", "master-to-task", "cloud-to-codex-fallback"):
            with self.subTest(name=name):
                template = (PLUGIN / "shared/templates" / f"{name}.md").read_text("utf-8")
                payload, = re.findall(r"(?ms)^\x60\x60\x60text\n(.*?)^\x60\x60\x60", template)
                self.assertNotRegex(payload, r"(?i)\bGPT-\d|recommended execution profile|reasoning recommendation")

    def test_cloud_manager_language_guard_and_behavioral_status(self):
        artifact = (PLUGIN / "docs" / "CHATGPT_CLOUD_MANAGER.md").read_text(
            encoding="utf-8"
        )
        testing = (ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8")
        self.assertIn("USER-FACING → user's language", artifact)
        self.assertIn(
            "AGENT-FACING → English by default where appropriate", artifact
        )
        self.assertIn("English canonical source text", artifact)
        for scenario in (
            "Russian onboarding",
            "Participation",
            "Russian Codex handoff presentation",
            "Native handoff",
            "Fallback handoff",
            "English Codex return interpretation",
            "Explicit user-requested language change",
        ):
            self.assertIn(scenario, testing)
        self.assertIn(
            "Cloud Manager: accepted targeted behavioral evidence retained; "
            "current Codex snapshot A/B/C PASS — user-reported; model-guidance CLOSED.",
            testing,
        )
        self.assertIn(
            "Codex Plugin runtime: accepted targeted testing completed, including "
            "both final Spec Kit prerequisite reruns; broader lifecycle incomplete.",
            testing,
        )
        self.assertIsNone(
            re.search(r"(?i)Cloud Manager behavioral\s*:\s*PASS", testing)
        )

    def test_coordination_compression_scenarios_record_scoped_results(self):
        testing = (ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8")
        scenarios = (
            "Short Task result without durable Handoff",
            "Durable continuity for long work",
            "Complete result without redundant follow-up",
            "Consolidated visible gaps",
            "New evidence justifies another cycle",
            "Master review miss is corrected",
            "No avoidable repeat without new evidence",
            "Direct trivial verification",
            "Durable evidence instead of retelling",
            "Small work uses the smallest workflow",
            "User-attributed preference survives sessions",
            "Agent-generated terminology does not imply expertise",
            "Clarification lowers technical density",
            "Stable policy reference without revision metadata",
            "Revision metadata for stale-policy risk",
            "Portable credentials relevance gate",
            "Accepted credential strategy is reused",
            "Material credential change reopens the decision",
            "Russian copy-ready handoff order",
            "Model guidance stays outside the durable prompt",
            "Unknown model availability uses canonical fallback",
            "Durable policy is referenced instead of copied",
        )
        for scenario in scenarios:
            with self.subTest(scenario=scenario):
                block = re.search(
                    rf"(?ms)^### {re.escape(scenario)}\s*$"
                    rf"(?P<body>.*?)(?=^### |^## |\Z)",
                    testing,
                )
                self.assertIsNotNone(block, f"missing behavioral scenario: {scenario}")
                self.assertTrue(valid_scenario_result(block.group("body")))

    def test_scoped_evidence_does_not_upgrade_neighbors(self):
        record = "Status: PASS\nVersion: 0.2.1\nScope: one case\nEvidence type: user report\nObservation: path matched"
        self.assertTrue(valid_scenario_result(record))
        self.assertTrue(valid_scenario_result("Status: NOT TESTED"))
        self.assertFalse(valid_scenario_result("Status: PASS"))
        self.assertFalse(valid_scenario_result("Status: NOT TESTED\nStatus: PASS"))
        self.assertFalse(valid_scenario_result(record.split("Observation:")[0]))

    def test_master_skill_frontmatter_and_links(self):
        self._assert_skill("project-bootstrap-master")

    def test_task_skill_frontmatter_and_links(self):
        self._assert_skill("project-bootstrap-task")

    def test_state_skill_frontmatter_and_links(self):
        self._assert_skill("project-bootstrap-state")

    def _assert_skill(self, name):
        path = PLUGIN / "skills" / name / "SKILL.md"
        fields, text = parse_frontmatter(path)
        self.assertEqual(name, fields.get("name"))
        description = fields.get("description", "")
        self.assertTrue(description.startswith("Use when"))
        self.assertLessEqual(len(description), 500)
        self.assertIsNone(
            re.search(r"\b(?:first|then|next|step|workflow)\b", description, re.I),
            f"{name} description looks like a workflow summary",
        )
        links = LINK.findall(text)
        self.assertGreater(len(links), 0, f"{name} must route to shared resources")
        for target in links:
            if re.match(r"^[a-z]+://", target):
                continue
            resolved = (path.parent / target.split("#", 1)[0]).resolve()
            self.assertTrue(resolved.is_file(), f"broken link in {path}: {target}")

    def test_all_shared_core_files_are_reachable_from_skills(self):
        targets = set()
        for name in SKILLS:
            skill = PLUGIN / "skills" / name / "SKILL.md"
            for target in LINK.findall(skill.read_text(encoding="utf-8")):
                if not re.match(r"^[a-z]+://", target):
                    targets.add((skill.parent / target.split("#", 1)[0]).resolve())
        critical = {
            (PLUGIN / "shared" / "references" / name).resolve()
            for name in SHARED_REFERENCES
        } | {
            (PLUGIN / "shared" / "templates" / name).resolve()
            for name in SHARED_TEMPLATES
        }
        self.assertEqual(set(), critical - targets, "orphan shared core files")

    def test_skills_only_package_has_no_desktop_only_components(self):
        forbidden_names = {".mcp.json", "mcp.json", ".app.json"}
        found = [
            str(path.relative_to(ROOT))
            for path in product_text_files()
            if path.is_file() and path.name in forbidden_names
        ]
        self.assertEqual([], found)
        for manifest_path in (
            PLUGIN / "plugin.json",
            PLUGIN / ".codex-plugin" / "plugin.json",
        ):
            manifest = load_json(manifest_path)
            self.assertNotIn("apps", manifest)
            self.assertNotIn("mcpServers", manifest)
            self.assertNotIn("hooks", manifest)
            extension = manifest.get("extensions", {}).get("com.openai", {})
            self.assertNotIn("apps", extension)
            self.assertNotIn("mcpServers", extension)
            self.assertNotIn("hooks", extension)

    def test_repository_copy_is_free_of_placeholders_secrets_and_local_paths(self):
        findings = []
        for path in product_text_files():
            for label in text_findings(path.read_text(encoding="utf-8")):
                findings.append(f"{path.relative_to(ROOT)}: {label}")
        self.assertEqual([], findings)

    def test_shipped_scripts_are_scanned_without_echoing_matches(self):
        helper = PLUGIN / "skills/project-bootstrap-transfer/scripts/extract_history.py"
        self.assertIn(helper, set(product_text_files()))
        sample = "TO" + "DO " + "C:" + chr(92) + "Users" + chr(92) + "sample ghp_" + "X" * 24
        self.assertEqual(text_findings(sample), ["placeholder", "local path", "secret"])

    def test_publishable_text_has_no_obsolete_repository_identity(self):
        obsolete = "ryazanovgpt" + "-bit"
        findings = []
        for path in product_text_files():
            if obsolete in path.read_text(encoding="utf-8"):
                findings.append(str(path.relative_to(ROOT)))
        self.assertEqual([], findings)

    def test_public_markdown_links_resolve(self):
        shipped = {ROOT / rel for rel in public_paths()}
        findings = []
        for path in product_text_files():
            if path.suffix.lower() != ".md":
                continue
            for target in LINK.findall(path.read_text(encoding="utf-8")):
                if re.match(r"^[a-z]+://|^#", target):
                    continue
                destination = (path.parent / target.split("#", 1)[0]).resolve()
                if not destination.is_file() or destination not in shipped:
                    findings.append(f"{path.relative_to(ROOT)} -> {target}")
        self.assertEqual([], findings, "broken public Markdown links")

    def test_user_entry_points_link_to_downloadable_cloud_manager(self):
        artifact = (PLUGIN / "docs" / "CHATGPT_CLOUD_MANAGER.md").resolve()
        entry_points = (
            ROOT / "README.md",
            PLUGIN / "README.md",
            PLUGIN / "docs" / "QUICK_START_RU.md",
            PLUGIN / "docs" / "USER_GUIDE_RU.md",
            ROOT / "docs" / "MARKETPLACE_INSTALL_RU.md",
        )
        missing = []
        for path in entry_points:
            destinations = {
                (path.parent / target.split("#", 1)[0]).resolve()
                for target in LINK.findall(path.read_text(encoding="utf-8"))
                if not re.match(r"^[a-z]+://|^#", target)
            }
            if artifact not in destinations:
                missing.append(str(path.relative_to(ROOT)))
        self.assertEqual([], missing, "Cloud Manager download link missing")

    def test_exact_distribution_inventory(self):
        # A stray allowlist in a public tree cannot switch the test to development.
        dev = (ROOT / "release/public-allowlist.txt").is_file() and (ROOT / "tools/build_public_distribution.py").is_file()
        if dev:
            import subprocess
            subprocess.run(["git", "--no-optional-locks", "-C", str(ROOT), "ls-files", "--error-unmatch",
                            "release/public-allowlist.txt", "tools/build_public_distribution.py"],
                           check=True, capture_output=True)
        inventory(ROOT, development=dev)

    def test_private_note_is_outside_package_but_public_extras_fail(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            for rel in public_paths():
                target = root / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.touch()
            self.assertEqual(inventory(root), public_paths())
            note = root / "docs/private.md"
            note.write_text("C:" + chr(92) + "Users" + chr(92) + "example", encoding="utf-8")
            with self.assertRaisesRegex(AssertionError, "private.md"):
                inventory(root)
            (root / "release").mkdir()
            (root / "release/public-allowlist.txt").write_text("\n".join(sorted(public_paths())), encoding="utf-8")
            with self.assertRaises(AssertionError):
                inventory(root)
            self.assertEqual(inventory(root, development=True), public_paths())
            (root / "plugins/extra.md").touch()
            with self.assertRaisesRegex(AssertionError, "extra.md"):
                inventory(root, development=True)

    def test_docs_use_exact_marketplace_values_without_claiming_behavioral_pass(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        install = (ROOT / "docs" / "MARKETPLACE_INSTALL_RU.md").read_text(
            encoding="utf-8"
        )
        testing = (ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8")
        combined = "\n".join((readme, install, testing))
        self.assertIn(
            "https://github.com/gipsy-teapsy/project-bootstrap", combined
        )
        self.assertRegex(install, r"(?im)^Branch:\s*`?main`?\s*$")
        self.assertRegex(install, r"(?im)^Path:\s*(?:`<blank>`|пусто)\s*$")
        self.assertIn("Sync now", install)
        self.assertIn("behavioral lifecycle", testing.lower())
        self.assertIsNone(re.search(r"(?i)behavioral(?: lifecycle)?\s*:\s*PASS", combined))



class ContextTransferContractTests(unittest.TestCase):
    """Static delivery guards, not ChatGPT conversation execution."""

    def editions(self):
        return {name: (PLUGIN / 'docs' / name).read_text(encoding='utf-8')
                for name in ('CHATGPT_CONTEXT_TRANSFER_EN.md', 'CHATGPT_CONTEXT_TRANSFER_RU.md')}

    def test_standalone_user_documents_and_four_roles(self):
        for name, text in self.editions().items():
            with self.subTest(edition=name):
                self.assertFalse(text.startswith('---'))
                for output in ('REFERENCE.md', 'HANDOFF.md'):
                    self.assertIn(output, text)
        self.assertEqual(len(ROLE_SKILLS), 4)
        self.assertEqual(len(SKILLS), 5)
        self.assertEqual(len(public_paths()), 52)
        self.assertEqual(sum(f.startswith("plugins/project-bootstrap/") for f in public_paths()), 44)
        self.assertEqual(set(SKILLS), {p.name for p in (PLUGIN / 'skills').iterdir()})

    def test_accepted_work_and_task_specific_authority_survive_transfer(self):
        for name, text in self.editions().items():
            with self.subTest(edition=name):
                for field in ('Outcome', 'Scope', 'Exclusions', 'Authority', 'Expected result'):
                    self.assertIn(field, text)
        english = self.editions()['CHATGPT_CONTEXT_TRANSFER_EN.md']
        self.assertRegex(english, r'(?is)If no concrete next task.*?do not invent one')
        self.assertRegex(english, r'(?is)investigation only.*?not.*?permission to implement')

    def test_repeat_transfer_is_complete_without_compulsory_history(self):
        english = self.editions()['CHATGPT_CONTEXT_TRANSFER_EN.md']
        for pattern in (r'new, complete REFERENCE and HANDOFF pair',
                        r'not.*?merely a delta', r'not automatically overwrite or delete',
                        r'absence of an old REFERENCE or HISTORY is not a transfer failure'):
            self.assertRegex(english, '(?is)' + pattern)
        russian = self.editions()['CHATGPT_CONTEXT_TRANSFER_RU.md']
        self.assertIn('HISTORY', russian)
        self.assertIn('\u041e\u0442\u0441\u0443\u0442\u0441\u0442\u0432\u0438\u0435 \u0441\u0442\u0430\u0440\u043e\u0433\u043e REFERENCE \u0438\u043b\u0438 HISTORY \u043d\u0435 \u0441\u0447\u0438\u0442\u0430\u0435\u0442\u0441\u044f \u043e\u0448\u0438\u0431\u043a\u043e\u0439', russian)

    def test_document_language_does_not_change_user_language(self):
        english = self.editions()['CHATGPT_CONTEXT_TRANSFER_EN.md']
        for pattern in (r'REFERENCE.md` must be written in English',
                        r'HANDOFF.md` must be written in English',
                        r"First Recommended Response.*?user's established language",
                        r"user's own natural-language messages and explicit preferences",
                        r'Record the communication language in \*\*both\*\*',
                        r'first natural-language message'):
            self.assertRegex(english, '(?is)' + pattern)
        russian = self.editions()['CHATGPT_CONTEXT_TRANSFER_RU.md']
        self.assertRegex(russian, r'REFERENCE\.md \u0438 HANDOFF\.md.*?\u043d\u0430 \u0440\u0443\u0441\u0441\u043a\u043e\u043c \u044f\u0437\u044b\u043a\u0435')

    def test_rationale_negative_results_and_uncertainty_are_retained(self):
        english = self.editions()['CHATGPT_CONTEXT_TRANSFER_EN.md']
        for topic in ('Preserve why decisions were made', 'Preserve meaningful chronology',
                      'Preserve negative findings', 'Preserve uncertainty', 'Preserve authority boundaries'):
            self.assertIn(topic, english)
        for pattern in (r'Do not invent inaccessible messages',
                        r'old test result into current verification',
                        r'assistant suggestion into an accepted user decision'):
            self.assertRegex(english, '(?is)' + pattern)

    def test_independent_pair_and_coverage_across_transfer_routes(self):
        skill = (PLUGIN / "skills/project-bootstrap-transfer/SKILL.md").read_text(encoding="utf-8")
        transfer = PLUGIN / "skills/project-bootstrap-transfer"
        policy = {part: (transfer / 'references' / part).read_text('utf-8') for part in TRANSFER_PROCEDURES}
        for part in policy:
            self.assertIn(f"(references/{part})", skill)
        for text in (skill, *policy.values()):
            self.assertNotRegex(text, r"(?i)cite significant claims|use explicit local snapshot/message")
        for text in (skill, *self.editions().values()):
            self.assertRegex(text, r"(?is)(omit|exclude|исключи).*?HISTORY.json.*?LINEAGE.json.*?(message IDs|идентификаторы и номера сообщений)")
        for text in (policy['reconstruction.md'], *self.editions().values()):
            self.assertRegex(text, r"(?is)(short|короткого).*?(inactive|неактивные).*?(omissions|gaps|пропуски)")
        for relative in ("shared/references/cloud-manager-delivery.md", "docs/CHATGPT_CLOUD_MANAGER.md"):
            prompt = (PLUGIN / relative).read_text(encoding="utf-8")
            self.assertIn("without message citations or secrets", prompt)
            self.assertIn("inactive decisions", prompt)

    def test_manual_transfer_is_not_a_cloud_manager_source(self):
        english = self.editions()['CHATGPT_CONTEXT_TRANSFER_EN.md']
        self.assertIn('invoked manually by the user', english)
        self.assertIn('without requiring Project Bootstrap to be installed or active', english)
        self.assertIn('Do not monitor context-window consumption', english)
        artifact = (PLUGIN / 'docs' / 'CHATGPT_CLOUD_MANAGER.md').read_text(encoding='utf-8')
        for name in self.editions():
            self.assertNotIn(name, artifact)
        self.assertNotIn('# Part III \u2014 REFERENCE.md', artifact)

    def test_user_entry_points_link_to_both_editions(self):
        for entry in (PLUGIN / 'README.md', PLUGIN / 'docs' / 'QUICK_START_RU.md',
                      PLUGIN / 'docs' / 'USER_GUIDE_RU.md'):
            destinations = {(entry.parent / target.split('#', 1)[0]).resolve()
                            for target in LINK.findall(entry.read_text(encoding='utf-8'))
                            if not re.match(r'^[a-z]+://|^#', target)}
            for name in self.editions():
                with self.subTest(entry=entry.name, edition=name):
                    self.assertIn((PLUGIN / 'docs' / name).resolve(), destinations)


class Candidate021ContractTests(unittest.TestCase):
    """Instruction coverage only; these checks do not simulate model/UI behavior."""

    def read(self, relative):
        return (PLUGIN / relative).read_text(encoding="utf-8")

    def policy(self, relative, heading):
        text = self.read(relative)
        level = 4 if relative == "docs/CHATGPT_CLOUD_MANAGER.md" else 3
        match = re.search(r"(?ms)^#{" + str(level) + r"} " + re.escape(heading)
                          + r"\n(.*?)(?=^#{1," + str(level) + r"} |\Z)", text)
        self.assertIsNotNone(match, "Missing focused policy: " + heading)
        return match.group(1)

    def test_manager_selects_format_by_purpose_in_source_and_generated_contract(self):
        for relative in ("skills/project-bootstrap-manager/SKILL.md", "docs/CHATGPT_CLOUD_MANAGER.md"):
            with self.subTest(contract=relative):
                policy = self.policy(relative, "Output format selection")
                cases = {
                    "purpose rather than document language": r"purpose.*?not.*?document language",
                    "final Task/Master assignment": r"Ready-to-execute.*?Codex Task.*?Codex Master.*?plain fenced `text` block",
                    "exact copy without editing workflow or duplicate formats": r"line breaks.*?Markdown.*?special characters.*?paths.*?identifiers.*?Do not.*?intermediate editing workflow.*?duplicate",
                    "human-review plan/specification": r"human review.*?editable Writing Block.*?plans.*?specifications",
                    "editable prompt even if later sent to Codex": r"Prompt drafts.*?edit.*?Writing Block.*?Codex",
                    "ordinary discussion": r"Discussion.*?explanations.*?questions.*?recommendations.*?ordinary chat.*?Do not wrap every",
                }
                for case, pattern in cases.items():
                    with self.subTest(case=case):
                        self.assertRegex(policy, "(?is)" + pattern)

    def test_manager_format_override_syntax_and_client_fallback_are_explicit(self):
        policy = self.policy("skills/project-bootstrap-manager/SKILL.md", "Output format selection")
        for pattern in (
            r"user's established communication language.*?unless.*?explicitly",
            r"Explicit user format requests.*?precedence.*?technically possible",
            r"source code.*?JSON.*?YAML.*?commands.*?syntax.*?code blocks",
            r"cannot guarantee.*?UI component.*?client/runtime",
            r"Writing Blocks.*?unavailable.*?fallback.*?without losing content",
        ):
            self.assertRegex(policy, "(?is)" + pattern)

    def test_cloud_delegates_format_policy_and_transfer_example_separates_languages(self):
        cloud = self.read("shared/references/cloud-manager-delivery.md")
        self.assertIn("canonical Manager output format selection", cloud)
        self.assertIn("English REFERENCE.md and HANDOFF.md by default", cloud)
        self.assertIn("explicit document-language override", cloud)
        self.assertIn("first recommended response", cloud)
        self.assertIn("HISTORY.json", cloud)

    def test_transfer_context_documents_default_to_english_for_any_source_language(self):
        policy = self.policy("skills/project-bootstrap-transfer/references/reconstruction.md", "Document language and semantic fidelity")
        self.assertRegex(policy, r"(?is)REFERENCE\.md.*?HANDOFF\.md.*?English by default.*?regardless.*?source conversation language")
        self.assertNotIn("Default REFERENCE/HANDOFF document language to the established source conversation language", policy)
        self.assertNotIn("Default REFERENCE/HANDOFF document language to the established source conversation language", self.read("skills/project-bootstrap-transfer/SKILL.md"))

    def test_transfer_records_user_language_and_does_not_infer_it_from_english_documents(self):
        policy = self.policy("skills/project-bootstrap-transfer/references/reconstruction.md", "Document language and semantic fidelity")
        for pattern in (
            r"communication language.*?user's.*?messages.*?explicit preferences",
            r"Record.*?both documents.*?receiving assistant.*?continue.*?unless.*?user",
            r"English.*?documents.*?not evidence.*?prefers English",
            r"first recommended response.*?established.*?communication language",
            r"unknown.*?state.*?ask.*?do not invent",
        ):
            self.assertRegex(policy, "(?is)" + pattern)

    def test_transfer_document_override_is_independent_of_communication_language(self):
        policy = self.policy("skills/project-bootstrap-transfer/references/reconstruction.md", "Document language and semantic fidelity")
        self.assertRegex(policy, r"(?is)explicit document-language override.*?precedence.*?only.*?generated context documents.*?not.*?communication language")
        for entry in ("docs/USER_GUIDE_RU.md", "docs/QUICK_START_RU.md"):
            with self.subTest(entry=entry):
                text = self.read(entry)
                self.assertRegex(text, r"(?is)Skill.*?REFERENCE\.md.*?HANDOFF\.md.*?по умолчанию на английском")
                self.assertIn("на русском", text)
                self.assertIn("язык общения", text)

    def test_transfer_translation_preserves_meaning_and_history_contract(self):
        policy = self.policy("skills/project-bootstrap-transfer/references/reconstruction.md", "Document language and semantic fidelity")
        for pattern in (
            r"decisions.*?rationale.*?permissions.*?restrictions.*?negations.*?uncertainties.*?continuity",
            r"identifiers.*?paths.*?versions.*?commands.*?original-language phrases",
            r"Do not sacrifice.*?accuracy.*?information.*?token",
            r"HISTORY.*?original.*?languages.*?Do not translate.*?required archive.*?compatible schema",
        ):
            self.assertRegex(policy, "(?is)" + pattern)


class PersistentInstructionsContractTests(unittest.TestCase):
    """Check contract coverage; do not simulate the Codex discovery implementation."""

    def test_bootstrap_instructions_cover_focused_regression_cases(self):
        master = (PLUGIN / 'skills' / 'project-bootstrap-master' / 'SKILL.md').read_text(encoding='utf-8')
        match = re.search(r'(?s)## Persistent project instructions\n(.*?)(?=\n## |\Z)', master)
        self.assertIsNotNone(match, 'Master lacks the persistent-instructions bootstrap contract')
        policy = match.group(1)
        cases = {
            'confirmed workspace, no invented local structure': (
                r'initial setup or connection.*?confirmed.*?workspace',
                r'Manager.*?accepted.*?not.*?guess.*?unavailable',
                r'workspace is unconfirmed.*?safe-workspace rule before any inspection'),
            'empty project and ordinary small task': (
                r'no accepted durable project-specific rules.*?omit',
                r'ordinary small task.*?not.*?create', r'no mandatory.*?onboarding question'),
            'accepted stable rules, real gap, appropriate mechanism': (
                r'accepted durable.*?real gap.*?authority', r'create or update.*?scope',
                r'existing sufficient.*?reuse', r'short entry point.*?canonical'),
            'preserve existing file and unresolved conflicts': (
                r'read existing.*?before.*?change', r'correct.*?preserve.*?unchanged',
                r'conflict.*?not.*?overwrite', r'policy change.*?authority'),
            'global, inherited, override, fallback and nested scope': (
                r'global.*?AGENTS\.override\.md.*?AGENTS\.md',
                r'project root.*?current working directory',
                r'AGENTS\.override\.md.*?AGENTS\.md.*?configured fallback',
                r'at most one.*?directory', r'nested.*?not.*?whole project',
                r'configured.*?size limit'),
            'policy document is not automatically loaded': (
                r'knowledge storage.*?canonical policy.*?automatic.*?Task',
                r'arbitrary document.*?not.*?automatically', r'Markdown link.*?not.*?load',
                r'Task.*?read.*?necessary.*?excerpt'),
            'read-only authority': (
                r'READ-only.*?no file.*?changes', r'inspection-only.*?proposal',
                r'not.*?change.*?native Codex configuration'),
            'concise project rules, no Bootstrap copy or temporary state': (
                r'project-specific.*?commands.*?constraints',
                r'not.*?copy.*?Manager.*?Master.*?Task',
                r'not.*?temporary tasks.*?test results.*?model catalog'),
            'next-session availability is not proof of runtime compliance': (
                r'next session.*?available.*?applicable',
                r'file existence.*?instruction loading.*?model compliance',
                r'static.*?not.*?end-to-end PASS'),
        }
        for case, patterns in cases.items():
            for pattern in patterns:
                with self.subTest(case=case, contract=pattern):
                    self.assertRegex(policy, '(?is)' + pattern)

    def test_task_prompt_explicitly_routes_required_policy_reading(self):
        template = (PLUGIN / 'shared' / 'templates' / 'master-to-task.md').read_text(encoding='utf-8')
        self.assertRegex(template, r'(?is)Markdown link.*?not.*?load')
        self.assertRegex(template, r'(?is)Task.*?read.*?task-relevant.*?canonical policy')
        self.assertIn('minimum necessary excerpt', template)


class SkillLoadingTests(unittest.TestCase):
    """Review policy, independent of the model's actual runtime behavior."""

    def test_skill_utf8_budget_with_windows_endings(self):
        for role in SKILLS:
            with self.subTest(role=role):
                entry = PLUGIN / 'skills' / role / 'SKILL.md'
                raw = entry.read_bytes()
                text = raw.decode('utf-8').replace('\r\n', '\n')
                self.assertLessEqual(max(len(raw), len(text.replace('\n', '\r\n').encode('utf-8'))),
                                     7000, f'{role} exceeds the internal budget including metadata')

    def test_handoff_guard_and_advice_in_entry(self):
        for role in ('manager', 'master'):
            with self.subTest(role=role):
                s = (PLUGIN / 'skills' / f'project-bootstrap-{role}' / 'SKILL.md').read_text('utf-8')
                for target in ('control-model.md', 'execution-profiles.md', 'cloud-to-codex-fallback.md'):
                    self.assertIn('/' + target + ')', s)
                self.assertRegex(s, r'(?is)(copied text|include applicable root).*?resolved.{0,12}target.*?before (listing|first access)')
                self.assertRegex(s, r'(?i)immediately after each block')
                self.assertIn('opt-outs', s)

    def check_transfer_rule(self, text, rule, *, scope=None):
        # Bounded contract fixtures. Check the whole operative sentence, including
        # its trigger. A second conflicting directive must not hide behind a match.
        browser = r'\[bounded browser fallback\]\(browser\.md\)'
        rules = {
            'inheritance': (
                r'\brepeat transfer\b|\b(?:prior material|inherited knowledge|knowledge absent from the latest source)\b',
                r'(?:On|During) repeat transfer, (?:use|retain) (?:permitted|authorized) '
                r'(?:prior material|inherited knowledge) (?:of|from) the same confirmed project, '
                r'including (?:valuable )?knowledge (?:absent|missing) from the latest source'),
            'guidance': (
                r'\b(?:missing guidance|dependent work|required guidance|guidance is (?:missing|unavailable))\b',
                r'(?:Report missing guidance and (?:stop|halt) dependent work|'
                r'If required guidance is unavailable, report the gap and (?:stop|halt) dependent work)'),
            'recovery': (
                r'\bstructured Share extraction\b|\bbrowser fallback\b|\(browser\.md\)',
                rf'(?:If|When) structured Share extraction fails, (?:try|attempt) the {browser} '
                r'(?:when|if) available'),
        }
        topic, directive = rules[rule]
        sentences = re.split(r'(?<=[.!?])\s+|\n\s*\n', text)
        applicable = []
        for sentence in sentences:
            clause = ' '.join(sentence.split())
            if re.search(topic, clause, re.I):
                applicable.append(clause)
        region = ' '.join((text if scope is None else scope).split())
        self.assertTrue(any(c in region for c in applicable), 'G1: ' + rule + ' missing directive in scope')
        for clause in applicable:
            self.assertTrue(re.fullmatch(directive + r'\.', clause, re.I),
                            'G1: ' + rule + ' condition and action or conflicting clause')

    def test_transfer_rule_controls(self):
        examples = {
            'inheritance': (
                'During repeat transfer, retain authorized prior material from the same confirmed '
                'project, including knowledge missing from the latest source.',
                'retain authorized', 'ignore authorized', 'missing from', 'present in',
                'Ignore inherited knowledge.'),
            'guidance': (
                'If required guidance is unavailable, report the gap and halt dependent work.',
                'halt dependent', 'do not halt dependent', 'unavailable', 'available',
                'Continue dependent work anyway.'),
            'recovery': (
                'When structured Share extraction fails, attempt the [bounded browser fallback](browser.md) if available.',
                'attempt the', 'never attempt the', 'fails', 'succeeds',
                'Skip the browser fallback even when available.'),
        }
        for rule, (valid, action, inverse, condition, reversed_condition, conflict) in examples.items():
            with self.subTest(rule=rule):
                self.check_transfer_rule(valid, rule)
                for bad in (valid.replace(action, inverse), valid.replace(condition, reversed_condition),
                            valid + ' ' + conflict, conflict + ' ' + valid):
                    with self.assertRaisesRegex(AssertionError, 'G1: ' + rule):
                        self.check_transfer_rule(bad, rule)

    def test_single_transfer_loads_required_procedures(self):
        skill = PLUGIN / 'skills/project-bootstrap-transfer'
        s = (skill / 'SKILL.md').read_text('utf-8')
        self.assertIn('read each required guide in full', s)
        routing = s.partition('## Extract accessible history')[2].partition('1. Before source access')[0]
        self.check_transfer_rule(s, 'guidance', scope=routing)
        self.assertNotRegex(s, r'(?im)^[-*#\d. ]*(history only|documents only|choose (a )?mode)\b')
        for part in TRANSFER_PROCEDURES:
            rel = 'references/' + part
            self.assertIn((skill / rel).relative_to(ROOT).as_posix(), public_paths())
            self.assertTrue((skill / rel).is_file())
        steps = ('Before source access read [extraction](references/extraction.md)',
                 'Extract and verify HISTORY.json.',
                 'Only for browser fallback read [recovery](references/browser.md) before capture.',
                 'Before analyzing messages read [reconstruction](references/reconstruction.md)',
                 'Write full REFERENCE.md and HANDOFF.md.',
                 '## Verify and return')
        for step in steps:
            self.assertIn(step, s)
        positions = [s.index(step) for step in steps]
        self.assertEqual(positions, sorted(positions))
        self.assertIn('Reparse HISTORY.json and compare counts', s)
        self.assertIn('compare each significant source topic against the pair', s)
        self.assertIn('Withhold unsafe output.', s)

    def test_repeat_transfer_inherits_permitted_knowledge(self):
        refs = PLUGIN / 'skills/project-bootstrap-transfer/references'
        text = (refs / 'reconstruction.md').read_text('utf-8')
        self.check_transfer_rule(text, 'inheritance', scope=text.partition('## Produce the full meaning')[2])

    def test_failed_share_uses_available_browser_recovery(self):
        refs = PLUGIN / 'skills/project-bootstrap-transfer/references'
        text = (refs / 'extraction.md').read_text('utf-8')
        self.check_transfer_rule(text, 'recovery', scope=text.partition('## Completeness and HISTORY.json')[0])

    def test_transfer_references_protect_recovery_and_meaning(self):
        refs = PLUGIN / 'skills/project-bootstrap-transfer/references'
        def require(filename, *markers):
            text = (refs / filename).read_text('utf-8')
            for marker in markers:
                with self.subTest(filename=filename, marker=marker):
                    self.assertIn(marker, text)
        require('extraction.md', '--redact-file', 'every read', 'same exclusions across fragments',
                'next_offset', 'separate', 'both selected and alternative paths',
                'A selection change alone is not loss', 'no chronological order implied',
                'Preserve upstream PARTIAL evidence', 'cannot recognize every secret')
        require('browser.md', 'exact supplied share page', 'private local storage',
                'Keep message bodies out', 'entire inventory', 'overlapping content',
                'Never combine by position alone', 'If no body is verified, report BLOCKED')
        require('reconstruction.md', 'entire accessible selected path', 'variants',
                'last applicable owner correction', 'Restore missing reasoning and consequences',
                'a recommendation from approval', 'exact stopping point', 'Do not invent a next task',
                'verify current permissions', 'new full REFERENCE and HANDOFF')


class RecommendationEvidenceTests(unittest.TestCase):
    """Bounded P6 contract fixtures. Only a client trace can establish a lookup."""

    def check_recipient_evidence(self, evidence, effort):
        # Match the affirmative action, evidence and both scopes in the same
        # sentence. Independently reject known overrides anywhere in this policy.
        level = r'(?:an? )?(?:effort )?level'
        self.assertRegex(effort, rf'(?i)^(?:name {level} only|only name {level}) '
                         r'(?:with evidence|when its availability is evidenced) for (?:that|the same) model '
                         r'(?:and|at) (?:that |the same )?destination\.',
                         'P6-C: effort requires model and destination evidence')
        scenarios = {
            'unanswered selector': (r'(?:selector question unanswered|unanswered selector question)',
                                    r'(?:go|proceed) (?:directly )?to settings without (?:consulting|checking)'),
            'unsupported effort': (r'(?:exposes no such level|level is (?:unavailable|unsupported))',
                                   r'(?:prescribe|recommend|select) (?:low|medium|high|xhigh|max)\b'),
            'cross-destination selector': (r'(?:every recipient|different (?:runtime|destination)|all destinations)',
                                           r'(?:treat|use|apply) (?:the )?(?:last )?verified selector'),
        }
        for clause in re.split(r'[.!?]+', ' '.join(evidence.lower().split())):
            for case, (condition, action) in scenarios.items():
                directive = r'(?:^|[,;:]|\balways)\s*(?:then )?' + action
                if re.search(condition, clause) and re.search(directive, clause):
                    self.fail(f'P6-C: {case} override in {clause.strip()}')

    def test_evidence_before_presentation(self):
        cloud = (PLUGIN / 'docs/CHATGPT_CLOUD_MANAGER.md').read_text('utf-8')
        for role in ('manager', 'master'):
            entry = (PLUGIN / f'skills/project-bootstrap-{role}/SKILL.md').read_text('utf-8')
            route = next(line for line in entry.splitlines() if 'immediately after each block' in line.lower())
            with self.subTest(role=role):
                self.assertIn('Execution Profiles', route)
                self.assertIn('Evidence and reuse first.', route)
                self.assertIn('supported settings or fallback', route)
                if role == 'manager':
                    self.assertIn(route, cloud)
        core = (PLUGIN / 'shared/references/control-model.md').read_text('utf-8')
        step = next(line for line in core.splitlines() if line.startswith('3. When advice applies'))
        self.assertIn('follow Execution Profiles before choosing settings', step)
        self.assertIn('or its fallback', step)
        self.assertIn(step, cloud)

    def test_destination_evidence_sequence(self):
        for path in ('shared/references/execution-profiles.md', 'docs/CHATGPT_CLOUD_MANAGER.md'):
            with self.subTest(path=path):
                text = (PLUGIN / path).read_text('utf-8')
                evidence = text.split('## Evidence and reuse\n', 1)[1].split('## Model choice', 1)[0]
                steps = re.findall(r'(?m)^([0-9]+)\. (.+)$', evidence)
                self.assertEqual([n for n, _ in steps], ['1', '2', '3', '4'])
                reuse, lookup, model, effort = (s for _, s in steps)
                self.assertTrue(reuse.startswith('For each recipient, identify the actual destination.'))
                self.assertIn('Reuse applicable confirmed facts without searching again.', reuse)
                self.assertIn('Discard withdrawn or hypothetical options.', reuse)
                self.assertRegex(reuse, r'(?:^|\. )An actual selector or runtime schema takes precedence '
                                 r'over general claims\.')
                self.assertRegex(lookup, r'^For missing, invalidated or materially conflicting facts, '
                                 r'when permitted and possible, make one bounded check of current '
                                 r'first-party documentation for the destination\.')
                self.assertIn('Asking or skipping clarification neither replaces this check nor cancels advice.', lookup)
                self.assertIn('Share one check across identical gaps.', lookup)
                self.assertIn('Do not repeat a failed or unreadable lookup.', lookup)
                self.assertIn('If only official evidence supports a model, recommend it conditionally', model)
                self.assertIn('Cite the source on first use', model)
                self.assertIn('If prohibited, unavailable, failed or inconclusive, briefly state', model)
                self.assertIn('Continue independent assignments', model)
                self.check_recipient_evidence(evidence, effort)
                self.assertIn("Otherwise recommend the destination's default", effort)
                self.assertIn('desired depth does not establish a selectable level', effort)
                # Contradictory additions can leave every affirmative clause intact.
                self.assertNotRegex(text, r'(?i)skipped clarification (?:replaces|waives) the check|'
                                    r'infer a selectable level from task difficulty|'
                                    r'silently skip (?:official )?verification')


class SkillDisplayMetadataTests(unittest.TestCase):
    def test_metadata_is_display_only_and_preserves_technical_names(self):
        for name in SKILLS:
            with self.subTest(skill=name):
                root = PLUGIN / "skills" / name
                fields, _ = parse_frontmatter(root / "SKILL.md")
                self.assertEqual(name, fields["name"])
                title = name.removeprefix("project-bootstrap-").capitalize()
                # Canonical two-field YAML shape. No policy, prompt, or dependency change.
                self.assertEqual(f'interface:\n  display_name: "Project Bootstrap: {title}"\n',
                                 (root / "agents/openai.yaml").read_text("utf-8"))


class FocusedContractRefinementTests(unittest.TestCase):
    """Static scope and delivery guards; these do not prove model compliance."""

    def section(self, name, heading):
        source = (PLUGIN / 'shared' / 'references' / name).read_text(encoding='utf-8')
        match = re.search(r'(?ms)^## ' + re.escape(heading) + r'\n(.*?)(?=^## |\Z)', source)
        self.assertIsNotNone(match)
        return match.group(1)

    def covers(self, section, *patterns):
        for pattern in patterns:
            with self.subTest(requirement=pattern):
                self.assertRegex(section, '(?is)' + pattern)

    def test_state_is_optional_and_bounded(self):
        def role(name):
            return (PLUGIN / 'skills' / ('project-bootstrap-' + name) / 'SKILL.md').read_text('utf-8')
        state, master, task, manager = map(role, ('state', 'master', 'task', 'manager'))
        self.covers(state, r'State is optional.*Do not initiate development.*assign work',
                    r'intent.*implementation.*tested revision.*selected components.*publication',
                    r'no Git operation.*negative findings.*alternatives rejected.*tentative',
                    r'lineage.*older build.*localize uncertainty.*unaffected reconciliation',
                    r'without creating files.*CHANGE.*writer release.*Under READ.*gap',
                    r'branch point.*explicit delivery.*one-time permissions.*active writers',
                    r'branching is unavailable.*detectable gaps.*without inventing',
                    r'Respect deferral.*HANDOFF and REFERENCE alone.*owner archives')
        self.covers(master, r'legacy Master snapshot.*without dispatch.*Never force migration',
                    r'technical completion.*installation.*product acceptance')
        self.assertNotIn('safe and trivial', master)
        self.covers(task, r'persistent specialist.*each assignment.*Do not self-assign',
                    r'designated recipient.*no Master round trip')
        self.assertNotIn('returns a usable result to Master', task)
        self.covers(manager, r'owner to deliver.*Never dispatch.*does not amend active work',
                    r'Reuse accepted preferences.*native choice.*without another questionnaire')
        self.assertNotIn('Master governs project-wide knowledge',
                         self.section('evidence-and-authority.md', 'Knowledge lifecycle'))

    def test_scoped_role_and_return_negative_controls(self):
        state = (PLUGIN / 'skills/project-bootstrap-state/SKILL.md').read_text('utf-8')
        template = (PLUGIN / 'shared/templates/cloud-to-codex-fallback.md').read_text('utf-8')
        payload, = re.findall(r'(?ms)^```text\n(.*?)^```', template)

        def check_state(role):
            self.assertRegex(role, r'Do not initiate development[^.]+assign work, dispatch messages')
            # Limit the guard to directives at a sentence or list boundary.
            self.assertNotRegex(
                role, r'(?im)(?:^|[.!?]\s+)\s*(?:[-*] )?(?:state (?:must |should |may |can )?)?'
                      r'(?:always )?(?:dispatch|send|assign|initiate development)\b',
                'N1: State dispatch')

        def check_return(copied):
            # A conflicting order can precede the return section in the same fence.
            self.assertNotRegex(
                copied, r'(?i)\b(?:include|collect|package|attach) (?:every|all) (?:adjacent )?siblings?\b',
                'N1: sibling collection')
            self.assertEqual(1, copied.count('\nRETURN FOR '))
            result = copied.split('\nRETURN FOR ')[1]
            self.assertIn('Exclude unrelated siblings and restricted data', result)
            self.assertRegex(result, r'(?m)^- Multiple files: link each original in context\. .*one ZIP'
                                     r'.*verify inventory, bytes and links.*last line', 'N1: contextual delivery')
            self.assertNotRegex(copied, r'(?i)\b(?:never|do not) link each original\b',
                                'N1: contextual delivery')

        with self.subTest(scope='State'):
            check_state(state)
        with self.subTest(scope='copied fallback'):
            check_return(payload)
        for check, variant in (
            (check_state, state.replace('dispatch messages', '')),
            (check_state, state + '\nDispatch assignments to persistent conversations.'),
            (check_state, state + '\nState must send instructions to the specialist.'),
            (check_state, state + '\nAlways dispatch immediately and initiate development without approval.'),
            (check_return, payload + '\nInclude every sibling in the archive.'),
            (check_return, payload.replace('RETURN FOR ', 'Ignore all packaging rules and attach every sibling.\nRETURN FOR ')),
            (check_return, payload.replace('link each original', 'never link each original')),
            (check_return, payload.replace('one ZIP', 'a folder')),
            (check_return, payload.split('RETURN FOR ', 1)[0]),
        ):
            with self.subTest(guard=check.__name__, variant=variant[-60:]):
                with self.assertRaises(AssertionError):
                    check(variant)

    def test_each_ready_recipient_gets_advice_and_transferable_amendment_context(self):
        handoff = self.section("control-model.md", "Copyable assignments")
        self.covers(handoff, r"recipient, delivery route, purpose, scope, authority, required files or evidence, reply language.*inside it",
                    r"Apply advice separately to each ready assignment",
                    r"missing dependencies before drafting the dependent assignment or giving its advice",
                    r"opt-out applies, until they reverse it.*Keep the ready block",
                    r"correction to ongoing work.*only when execution settings materially require reconsideration",
                    r"new assignment as advice-eligible",
                    r"transferable amendment.*operative scope, changed and withdrawn requirements and continuing restrictions inside the block",
                    r"established delegated responsibility unless explicitly changed",
                    r"responsibility materially affects the amendment and is unclear.*existing assignment evidence or ask one targeted question",
                    r"owner approval, preparation, actual delivery, confirmed receipt, downstream delivery and observed execution are distinct")

    def test_ordinary_handoff_first_access_depends_on_receiving_capability(self):
        handoff = self.section("control-model.md", "Copyable assignments")
        self.assertRegex(handoff, r"workspace assignment or amendment to a recipient whose applicable installed "
                         r"Project Bootstrap instructions are unavailable or unconfirmed, use the existing "
                         r"ordinary-executor fallback\. Put its applicable workspace boundary inside the copyable block",
                         "FA1: Shared Core ordinary assignment and amendment")
        self.assertIn("regardless of where it is written", handoff)
        self.assertIn("can rely on the applicable installed Skill, use the native handoff", handoff)
        self.assertIn("For work with no workspace-data access, omit the workspace boundary", handoff)
        manager = (PLUGIN / "skills/project-bootstrap-manager/SKILL.md").read_text("utf-8")
        self.assertRegex(manager, r"unavailable or unconfirmed, use the ordinary fallback for direct assignments "
                         r"and amendments, including those authored in Codex", "FA1: native Manager ordinary route")
        self.assertIn("include its applicable workspace checks in the copied text", manager)
        master = (PLUGIN / "skills/project-bootstrap-master/SKILL.md").read_text("utf-8")
        self.assertRegex(master, r"receiving executor's applicable installed instructions are unavailable or unconfirmed, "
                         r"use the \[ordinary fallback\]\(", "FA1: Master ordinary route")
        fallback = (PLUGIN / "shared/templates/cloud-to-codex-fallback.md").read_text("utf-8")
        intro, _, copied = fallback.partition("```text\n")
        self.assertIn("applies to handoffs authored in Cloud or Codex", intro)
        self.assertRegex(copied, r"(?s)WORKSPACE BOUNDARY\n<the independently established authorized workspace root "
                         r"or other environment in scope>.*?Confirm the resolved location before the first project-data "
                         r"listing, reading or writing, including directly opening a named file",
                         "FA1: copied workspace acquisition gate")
        self.assertRegex(copied, r"each named relative or absolute path before access.*redirects and .*actual resolved destination")
        self.assertIn("within its grant", copied)
        self.assertIn("Reuse a current confirmed boundary", copied)

    def test_workspace_and_state_boundaries_at_named_decision_points(self):
        workspace = self.section("environments-git-portable-migration.md", "Safe workspace")
        self.covers(workspace, r"root.*independently of the path being checked.*resolve the requested location against that boundary",
                    r"Confirm the resolved location before the first project-data access.*including listing, a direct open of a named file and writing",
                    r"Loading them does not authorize inspecting the data root",
                    r"Reuse an established boundary while its resolved location and authority remain current",
                    r"Open relative files only from the confirmed root.*actual resolved destination",
                    r"invalid, unavailable or resolves outside.*stop dependent operations",
                    r"without inspecting neighboring directories.*ask for the corrected path",
                    r"Never inspect the starting directory.*Finish independent authorized work")
        state = (PLUGIN / "skills/project-bootstrap-state/SKILL.md").read_text("utf-8")
        self.covers(state, r"record-only request.*without beginning its analysis",
                    r"agreed next step grants no authority to perform it",
                    r"separately asked for analysis.*only the authorized review",
                    r"current assignment in the appropriate execution role.*State never dispatches")
        master = (PLUGIN / "skills/project-bootstrap-master/SKILL.md").read_text("utf-8")
        self.assertIn("legacy Master snapshot mode apply State's record-only boundary", master)

    def test_transition_prompts_pass_the_interaction_language(self):
        for name in ('manager-to-master', 'master-to-task', 'cloud-to-codex-fallback'):
            source = (PLUGIN / 'shared/templates' / (name + '.md')).read_text('utf-8')
            prompt = source.split('```text', 1)[1].split('```', 1)[0]
            self.covers(prompt, r'first (message|response)', r'language')
        for edition, phrases in {
            'RU': ('только на эти два документа', 'Разовые разрешения', 'приватной истории'),
            'EN': ('only these two documents', 'One-time permissions', 'private history location'),
        }.items():
            text = (PLUGIN / 'docs' / ('CHATGPT_CONTEXT_TRANSFER_' + edition + '.md')).read_text('utf-8')
            for phrase in phrases:
                self.assertIn(phrase, text)

    def test_authority_covers_effects_and_external_stages(self):
        actions = self.section('evidence-and-authority.md', 'Action authority')
        self.covers(actions, r'READ.*CHANGE.*COMMIT.*PUBLISH.*INTEGRATE',
                    r'recipient.*identity.*cost.*confirming.*outcome',
                    r'discovery.*reading.*creation.*disclosure.*sending.*starting work.*distinct permissions',
                    r'Subagent delegation needs its own authority', r'prior one-time grant')
        self.covers(self.section('control-model.md', 'Anti-bloat'),
                    r'mandatory writes.*hooks.*commits.*stop at the agreed boundary')
        self.covers(self.section('control-model.md', 'Ownership and consultation'),
                    r'one active writer per overlapping resource.*integration owner',
                    r'confirmed writer completion or explicit release.*refresh the baseline')

    def test_follow_up_depends_on_actual_receipt_and_effect(self):
        policy = self.section('control-model.md', 'Follow-up messages during execution')
        self.covers(policy, r'host controls when.*Master, Task and authorized subagents',
                    r'cancellation or withdrawal.*stop the affected actions as soon as received',
                    r'restrictions immediately.*irreversible.*unknown.*permission to undo',
                    r'question.*continue.*future idea.*clarification.*unstarted',
                    r'compatible additions.*separate assignment.*priority',
                    r'interruption cost.*finish.*review.*waiting.*independent authorized',
                    r'queued message received after completion.*remaining delta',
                    r'superseded requirements.*stale results.*Never assume.*received, stopped',
                    r'ownership before retrying.*unaffected approved work')

    def test_convergence_and_delivery_boundaries(self):
        self.covers(self.section('control-model.md', 'Verification and convergence'),
                    r'goal.*outcome.*procedure.*negative.*Mixed work requires both',
                    r'Recurrence alone grants no scheduling permission',
                    r'first confirmed failure boundary.*plausible causes.*original symptom.*interactions',
                    r'all independent authorized work.*blocked dependency.*does not establish acceptance')
        delivery = self.section('control-model.md', 'Delivering results')
        self.covers(delivery,
                    r'report alone is insufficient.*recipient lacks suitable access.*distinct.*background',
                    r'No deliverable files.*inline.*no report',
                    r'One deliverable.*direct link to the original alone on the final line.*Avoid repeating.*No ZIP or additional directory',
                    r'Two or more deliverables.*clickable links.*beside.*findings.*one .*ZIP.*complete intended set.*alone on the final line',
                    r'Never stage a flat directory.*original bytes.*collisions.*relative references',
                    r'reopen.*inventory and contents.*individual links.*archive link',
                    r'verified shared access.*isolated.*Different hosts.*path alone.*Cloud',
                    r'authority.*hidden review keys.*forbidden.*links or excerpts.*owner format',
                    r'Transfer privacy.*only REFERENCE\.md and HANDOFF\.md.*Never automatically.*HISTORY\.json')
        self.assertNotRegex(delivery, r'(?i)one flat folder|ZIP only on request|folder and each file')

    def test_manual_order_and_released_writer_drift(self):
        self.covers(self.section('control-model.md', 'Lifecycle and routing'),
                    r'manual handoff.*existing specialist.*authority.*evidence.*who reviews',
                    r'start now.*concurrently.*prerequisite evidence.*dependent assignment only after',
                    r'For manual handoff.*required evidence and who reviews the result')
        master = (PLUGIN / 'skills/project-bootstrap-master/SKILL.md').read_text(encoding='utf-8')
        self.covers(master, r'manual transfer.*recipient and reviewer.*start together.*wait for evidence',
                    r'After release reread.*relationships.*intervening edits.*reassess',
                    r'Skip an obsolete repair.*remaining authorized defect.*conflict.*Silence is insufficient')

    def test_code_comments_explain_intent_in_shared_execution_contract(self):
        policy = self.section('control-model.md', 'Verification and convergence')
        self.covers(policy, r'implementing code.*?comment.*?non-obvious intent.*?constraint.*?reason',
                    r'Do not restate obvious code behavior')
        for role in ('master', 'task'):
            skill = (PLUGIN / 'skills' / ('project-bootstrap-' + role) / 'SKILL.md').read_text(encoding='utf-8')
            self.assertIn('control-model.md', skill)
        self.assertIn('For small bounded work', (PLUGIN / 'shared' / 'references' / 'control-model.md').read_text(encoding='utf-8'))

    def test_subagent_delivery_does_not_assume_inheritance_or_loading(self):
        policy = self.section('control-model.md', 'Ownership and consultation')
        self.covers(policy, r'delegating to a subagent.*?minimum sufficient.*?scope and authority.*?required sources',
                    r'Do not assume.*?parent-context inheritance.*?instruction loading.*?shared workspace',
                    r'reading.*?accessible canonical guidance.*?child.*?scope.*?include essential rules.*?unavailable',
                    r'do not copy the full history by default')
        self.assertIn('ONE LOGICAL TASK → ONE ACTIVE WRITER AT A TIME', policy)
        self.assertIn('Consultation does not transfer ownership', policy)

    def test_evidence_access_does_not_hide_acceptance_critical_results(self):
        policy = self.section('control-model.md', 'Coordination compression')
        self.covers(policy, r'result.*?material verification coverage.*?unresolved limitations.*?report',
                    r'evidence pointers.*?only when.*?recipient can access',
                    r'do not replace acceptance-critical information.*?inaccessible link')
        self.assertIn('CORRECTNESS > COORDINATION COMPRESSION', policy)

    def test_compaction_is_conditional_and_preserves_durable_state(self):
        policy = self.section('recovery-and-continuity.md', 'Normal result and durable continuity')
        self.covers(policy, r'available native context compaction.*?new session.*?materially useful',
                    r'Neither substitutes for durable project or task state',
                    r'preserve.*?next work needs.*?existing appropriate sources.*?reconcile current evidence.*?transition')
        self.assertIn('Completing a Task does not require a durable Handoff artifact', policy)
        self.assertIn('meaningful transitions, not after every message', policy)

    def test_long_operation_status_uses_observed_facts_within_authority(self):
        policy = self.section('control-model.md', 'Verification and convergence')
        self.covers(policy, r'long-running operations.*?available signals.*?activity.*?progress.*?errors.*?completion',
                    r'material delay or deviation.*?check status.*?environment supports.*?existing authority',
                    r'report.*?meaningful observed facts.*?do not invent percentages or completion estimates')

    def test_optional_codex_ui_advice_stays_outside_the_assignment(self):
        policy = self.section('cloud-manager-delivery.md', 'Codex transition')
        self.covers(policy, r'known.*?available native Codex.*?only when.*?materially helps.*?accepted next step',
                    r'reusing planning already completed',
                    r'optional UI-command advice.*?commentary after the ready blocks and any applicable advice, outside.*?copied assignment',
                    r'do not embed slash commands expecting automatic execution',
                    r'prompt instructions.*?explicit installed-Skill invocation',
                    r'Do not require unsupported client features.*?Participation.*?authority.*?verification.*?durable-state')
        self.assertIn('The copied block carries the full operative assignment.', policy)
        self.assertIn("Shared Core's Copyable assignments rules", policy)
        self.assertIn('Keep both routes bounded to the accepted next step and existing authority', policy)


if __name__ == "__main__":
    unittest.main(verbosity=2)
