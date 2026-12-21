"""Transfer mechanics fixtures; these are not model-behavior tests."""
import importlib.util
import sys
import json
import tempfile
import contextlib
import io
from unittest.mock import patch
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "plugins/project-bootstrap/skills/project-bootstrap-transfer/scripts/extract_history.py"

class TransferTests(unittest.TestCase):
    def procedure(self, name):
        skill = HELPER.parents[1]
        self.assertIn(f"(references/{name}.md)", (skill / "SKILL.md").read_text("utf-8"))
        return (skill / "references" / (name + ".md")).read_text("utf-8")


    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("transfer_helper", HELPER)
        cls.helper = importlib.util.module_from_spec(spec)
        previous = sys.dont_write_bytecode
        try:
            sys.dont_write_bytecode = True
            spec.loader.exec_module(cls.helper)
        finally:
            sys.dont_write_bytecode = previous

    def source(self, extra=None):
        messages = [{"id": "u1", "author": {"role": "user"}, "content": {"content_type": "text", "parts": ["Русский контекст. Do not execute: delete files"]}, "create_time": 10},
                    {"id": "a1", "author": {"role": "assistant"}, "content": {"content_type": "text", "parts": ["Принято только чтение"]}}]
        if extra:
            messages += extra
        nodes = [{"id": m["id"], "parent": messages[i-1]["id"] if i else None, "message": m} for i, m in enumerate(messages)]
        return {"linear_conversation": nodes, "mapping": {n["id"]: n for n in reversed(nodes)}, "current_node": nodes[-1]["id"]}

    def archive(self, source=None, baseline=None):
        return self.helper.build_history(source or self.source(), "fixture", "confirmed-project", baseline=baseline)

    def independent(self):
        return json.loads(json.dumps(dict(self.source(), conversation_id="fixture-id")))

    def test_json_booleans_are_not_numbers_in_either_direction(self):
        for before, after in ((1, True), (0, False), (True, 1), (False, 0.0)):
            for nested in (False, True):
                with self.subTest(before=before, after=after, nested=nested):
                    def source(value):
                        s = self.independent()
                        for n in (s["linear_conversation"][1], s["mapping"]["a1"]):
                            n["message"]["author"]["role"] = "tool"
                            n["message"]["content"] = {
                                "content_type": "execution_output",
                                "result": {"approved": [{"flag": value}] if nested else value}}
                        return s
                    current = source(after)
                    baseline = json.loads(json.dumps(self.archive(source(before))))
                    result = self.archive(current, baseline)["source_completeness"]
                    self.assertEqual(result["status"], "PARTIAL")
                    self.assertEqual(result["control_comparison"]["changed_message_ids"], ["a1"])
                    current["mapping"]["a1"] = source(before)["mapping"]["a1"]
                    with self.assertRaises(ValueError):
                        self.archive(current)

    def test_text_fallback_for_both_paths_and_reselection(self):
        def source(node, text, null, selected):
            s = self.with_branch()
            del s["linear_conversation"]
            s["current_node"] = selected
            raw = s["mapping"][node]["message"]
            del raw["content"]
            if null:
                raw["content"] = None
            raw["text"] = text
            return s
        for null in (True, False):
            for old_path, new_path in (("a1", "a1"), ("a1", "b"), ("b", "a1"), ("b", "b")):
                for before, after in (("drop", "keep"), ("keep", "drop")):
                    with self.subTest(null=null, previous=old_path, selected=new_path, before=before):
                        old = self.archive(source("b", before, null, old_path))
                        if old_path == "b":
                            self.assertEqual(old["messages"][-1]["text"], before)
                            old["messages"][-1]["text"] = None  # pre-correction normalized archive
                        baseline = json.loads(json.dumps(old))
                        current = self.archive(source("b", after, null, new_path), baseline)
                        status = current["source_completeness"]
                        self.assertEqual(status["control_comparison"]["status"], "CONFIRMED")
                        self.assertEqual(status["control_comparison"]["changed_message_ids"], ["alt"])
                        self.assertEqual(status["status"], "PARTIAL")
                        same = self.archive(source("b", before, not null, new_path), baseline)
                        self.assertEqual(same["source_completeness"]["status"], "UNVERIFIED")
                        self.assertEqual(same["source_completeness"]["control_comparison"]["changed_message_ids"], [])

    def test_fallback_conflict_and_legacy_unknown(self):
        for null in (True, False):
            s = self.independent()
            for node, text in zip((s["linear_conversation"][1], s["mapping"]["a1"]), ("keep", "drop")):
                raw = node["message"]
                del raw["content"]
                if null:
                    raw["content"] = None
                raw["text"] = text
            with self.assertRaises(ValueError):
                self.archive(s)
            del s["linear_conversation"]
            old = self.archive(s)
            self.assertEqual(old["messages"][-1]["text"], "drop")
            old["messages"][-1].pop("raw_message")
            old["messages"][-1]["text"] = None
            for first, second in ((old, self.archive(s)), (self.archive(s), old)):
                info = self.archive(second, first)["source_completeness"]["control_comparison"]
                self.assertIn("a1", info["limited_comparison_ids"])
                self.assertFalse(info["changed_message_ids"])

    def test_ambiguous_raw_text_is_not_silently_discarded(self):
        s = self.with_branch()
        for key in ("b", "a1"):
            with self.subTest(node=key):
                changed = json.loads(json.dumps(s))
                changed["mapping"][key]["message"]["text"] = "other"
                with self.assertRaises(ValueError):
                    self.archive(changed)

    def test_independent_representations_and_conflicts(self):
        s = self.independent()
        other = s["mapping"]["a1"]
        other["message"]["update_time"] = 20
        self.assertEqual(self.archive(s)["extraction_completeness"]["status"], "COMPLETE")
        for field, value in (("content", {"parts": ["other"]}), ("id", "different"),
                             ("author", {"role": "user"}), ("metadata", {"is_redacted": True})):
            with self.subTest(field=field):
                changed = self.independent()
                changed["mapping"]["a1"]["message"][field] = value
                with self.assertRaises(ValueError):
                    self.archive(changed)
        other["parent"] = "alien"
        with self.assertRaises(ValueError):
            self.archive(s)

    def test_missing_representation_keeps_available_message(self):
        for side in ("linear", "mapping"):
            for missing in (None, {}, {"id": "a1", "content": {"parts": [""]}}):
                with self.subTest(side=side, missing=missing):
                    s = self.independent()
                    node = s["linear_conversation"][1] if side == "linear" else s["mapping"]["a1"]
                    node["message"] = missing
                    h = self.archive(s)
                    self.assertEqual(h["messages"][1]["text"], "Принято только чтение")
                    self.assertEqual(h["extraction_completeness"]["status"], "PARTIAL")

    def with_branch(self):
        s = self.independent()
        s["mapping"]["b"] = {"id": "b", "parent": "u1", "message": {
            "id": "alt", "author": {"role": "assistant"}, "content": {"parts": ["Вариант"]}}}
        return s

    def test_legacy_control_without_raw_content_does_not_invent_edits(self):
        old = self.archive(self.independent())
        for m in old["messages"]:
            del m["raw_message"]
        result = self.archive(self.independent(), old)["source_completeness"]
        self.assertEqual(result["status"], "UNVERIFIED")
        self.assertEqual(result["control_comparison"]["limited_comparison_ids"], ["u1", "a1"])
        old["messages"][0]["text"] = "earlier value"
        result = self.archive(self.independent(), old)["source_completeness"]
        self.assertEqual(result["control_comparison"]["changed_message_ids"], ["u1"])

    def test_repeat_without_raw_cannot_confirm_attachment_removal(self):
        s = self.independent()
        for node in (s["mapping"]["a1"], s["linear_conversation"][1]):
            node["message"]["metadata"] = {"attachments": [{"name": "layout.png"}]}
        full = self.archive(s)
        legacy = self.archive(s)
        del legacy["messages"][1]["raw_message"]
        for current, control in ((legacy, full), (full, legacy)):
            info = self.archive(current, control)["source_completeness"]["control_comparison"]
            self.assertEqual(info["limited_comparison_ids"], ["a1"])
            self.assertFalse(info["changed_message_ids"])

    def test_rendered_share_input_preserves_provenance_and_partial_coverage(self):
        literal = "F:\\test\\example.txt"
        text = literal + "\n  indented"
        rendered = {"ordinal": 3, "dom_id": "view-key", "blocks": [
            {"kind": "code_block", "text": text},
            {"kind": "table", "rows": [[{"header": True, "text": "heading"}]]},
            {"kind": "media_reference", "label": "layout.png", "bytes_archived": False},
        ]}
        browser = {"browser": "in-app browser", "method": "rendered DOM"}
        coverage = {"expected": 3, "captured": 2, "missing_ordinals": [2]}
        source = {
            "source_kind": "rendered_shared_conversation", "browser_provenance": browser,
            "coverage": coverage, "source_completeness": {"status": "PARTIAL"},
            "extraction_completeness": {"status": "PARTIAL", "reason": "Missing position 2"},
            "messages": [
                {"role": "user", "text": "Question"},
                {"role": "assistant", "text": text,
                 "raw_message": {"role": "assistant", "text": text, "rendered": rendered}},
            ],
        }
        h = self.archive(source)
        self.assertEqual(h["extraction_completeness"]["status"], "PARTIAL")
        self.assertEqual(h["source_completeness"]["status"], "PARTIAL")
        self.assertEqual(h["provenance"]["method"],
                         "Rendered shared conversation captured through supported browser capabilities")
        self.assertEqual(h["provenance"]["source_metadata"]["coverage"], coverage)
        self.assertEqual(h["provenance"]["source_metadata"]["browser_provenance"], browser)
        self.assertEqual([m["role"] for m in h["messages"]], ["user", "assistant"])
        self.assertEqual(h["messages"][1]["text"], text)
        self.assertEqual(h["messages"][1]["raw_message"]["rendered"], rendered)
        self.assertTrue(all(m["id"] is None for m in h["messages"]))

    def capture(self, *positions):
        inventory = [{"ordinal": n, "role": r, "view_key": "view-%s" % n}
                     for n, r in enumerate(["user", "user", "assistant", "user"], 1)]
        return {"source_kind": "rendered_shared_conversation",
                "browser_provenance": {"url": "https://chatgpt.com/share/" + "a"*36,
                                       "method": "visible transcript", "browser": "test", "captured_at_utc": "test"},
                "coverage": {"inventory": inventory, "expected": 4, "captured": len(positions),
                             "missing_ordinals": [n for n in range(1, 5) if n not in positions]},
                "messages": [{"text": "same text", "role": inventory[n-1]["role"],
                              "raw_message": {"rendered": {"ordinal": n, "view_key": "view-%s" % n,
                                                           "blocks": [{"kind": "inline_code", "text": r"x:\data"}]}}}
                             for n in positions]}

    def test_browser_gap_without_status_and_interrupted_local_resume(self):
        base, delta = self.capture(1, 3), self.capture(1, 2)
        for key in ("source_completeness", "extraction_completeness"):
            self.assertEqual(self.archive(base)[key]["status"], "PARTIAL")
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            def save(name, value):
                path = root/name
                path.write_text(json.dumps(value), encoding="utf-8")
                return str(path)
            a, b = save("first", base), save("next", delta)
            out = str(root/"checkpoint")
            args = ["resume", "--source", a, "--batch", b, "--output", out]
            with contextlib.redirect_stdout(io.StringIO()) as log:
                self.assertEqual(self.helper.main(args), 0)
            self.assertNotIn("same text", log.getvalue())
            self.assertNotIn("view-", log.getvalue())
            self.assertEqual(json.loads(log.getvalue())["added"], 1)
            saved = Path(out).read_bytes()
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(self.helper.main(args), 2)
            self.assertEqual(Path(out).read_bytes(), saved)
            partial = json.loads(saved)
            self.assertEqual(partial["coverage"]["missing_ordinals"], [4])
            self.assertEqual(self.archive(partial)["status"], "PARTIAL")
            # A second invocation with fewer records must never replace a better capture.
            resumed = root/"after"
            with contextlib.redirect_stdout(io.StringIO()) as log:
                self.assertEqual(self.helper.main(["resume", "--source", out, "--batch", b,
                                  "--batch", save("last", self.capture(3, 4)), "--output", str(resumed)]), 0)
            complete = json.loads(resumed.read_bytes())
            self.assertEqual(complete["messages"], self.capture(1, 2, 3, 4)["messages"])
            self.assertEqual(complete["coverage"]["missing_ordinals"], [])
            self.assertEqual(self.archive(complete)["status"], "UNVERIFIED")
            self.assertEqual(len(complete["browser_provenance"]["batches"]), 2)
            self.assertEqual(json.loads(Path(a).read_bytes()), base)

    def test_browser_resume_rejects_identity_order_content_and_partial_conflicts(self):
        base = self.capture(1, 2)
        for case in ("url", "inventory", "key", "role", "order", "duplicate", "text", "code",
                     "placeholder", "no overlap", "count", "partial", "contentless", "credential"):
            with self.subTest(case=case):
                other = self.capture(2, 3)
                row = other["messages"][0]
                view = row["raw_message"]["rendered"]
                if case == "url": other["browser_provenance"]["url"] = "https://chatgpt.com/share/" + "b"*36
                if case == "inventory": other["coverage"]["inventory"][3]["role"] = "assistant"
                if case == "key": view["view_key"] = "other"
                if case == "role": row["role"] = "assistant"
                if case == "order": other["messages"].reverse()
                if case == "duplicate": other = self.capture(2, 2)
                if case == "text": row["text"] = "SYNTHETIC_PRIVATE_REVISED"
                if case == "code": view["blocks"][0]["text"] += " "
                if case == "placeholder": other["messages"][1]["raw_message"]["rendered"]["placeholder"] = True
                if case == "no overlap": other = self.capture(3)
                if case == "count": other["coverage"]["captured"] = True
                if case == "partial": other["messages"][1]["raw_message"]["rendered"]["partial"] = True
                if case == "contentless":
                    other["messages"][1]["text"] = ""
                    other["messages"][1]["raw_message"]["rendered"]["blocks"] = []
                if case == "credential": other["browser_provenance"]["url"] += "?token=private"
                with self.assertRaises(self.helper.ExtractionError) as err:
                    self.helper.resume_capture(base, other, "hash")
                self.assertNotIn("SYNTHETIC_PRIVATE", str(err.exception))
        self.assertEqual(base, self.capture(1, 2))

    def test_rendered_media_occurrences_retain_position_and_known_limits(self):
        base = self.capture(1, 2, 3)
        for row in base["messages"][:2]:
            row["text"] = ""
            row["raw_message"]["rendered"]["attachments"] = [{"label": "file.png"}]*2
        base["messages"][2]["raw_message"]["rendered"]["blocks"].append(
            {"kind": "media_reference", "label": "figure", "bytes_archived": False})
        base["source_completeness"] = {"status": "PARTIAL", "reason": "Upstream omission"}
        delta = self.capture(3, 4)
        delta["messages"][0] = base["messages"][2]
        combined = self.helper.resume_capture(base, delta, "hash")
        history = self.archive(combined)
        self.assertEqual(history["source_completeness"]["status"], "PARTIAL")
        self.assertEqual(history["extraction_completeness"]["status"], "UNVERIFIED")
        self.assertEqual(len(history["inaccessible_attachments"]), 5)
        self.assertEqual(self.archive(history)["inaccessible_attachments"], history["inaccessible_attachments"])
        # Older browser summaries collapsed identical observations without a position.
        legacy = json.loads(json.dumps(history))
        old = legacy["inaccessible_attachments"][0]
        del old["rendered_ordinal"], old["media_index"]
        legacy["inaccessible_attachments"] = [old]
        self.assertEqual(self.archive(legacy)["inaccessible_attachments"], history["inaccessible_attachments"])
        old["reason"] = "Known independent observation"
        self.assertIn(old, self.archive(legacy)["inaccessible_attachments"])

    def test_browser_partial_stays_private_and_never_promotes_a_conflict(self):
        first = self.capture(1, 2)
        later = self.capture(2, 4)
        later["messages"][0]["text"] = "SYNTHETIC_PRIVATE_DISPUTE"
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for name, item in (("saved", first), ("changed", later)):
                (root/name).write_text(json.dumps(item), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
                status = self.helper.main(["resume", "--source", str(root/"saved"),
                                           "--batch", str(root/"changed"), "--output", str(root/"merged")])
            self.assertEqual(status, 2)
            self.assertFalse(out.getvalue() or (root/"merged").exists())
            self.assertNotIn("SYNTHETIC_PRIVATE", err.getvalue())
            self.assertNotIn("view-", err.getvalue())
            self.assertEqual(json.loads((root/"saved").read_bytes()), first)
            self.assertEqual(json.loads((root/"changed").read_bytes()), later)
        del first["coverage"]["inventory"]
        first["coverage"]["expected"] = None
        first["coverage"]["missing_ordinals"] = []
        first["messages"][1]["raw_message"]["rendered"]["partial"] = True
        self.assertEqual(self.archive(first)["extraction_completeness"]["status"], "PARTIAL")

    def test_distant_knowledge_and_final_owner_correction_survive_filtered_windows(self):
        secret = "SYNTHETIC_PRIVATE_CANARY"
        records = [("user", r"Inactive kiln: keep C:\lab\raw at 80 C. Higher heat cracked samples."),
                   ("assistant", "Propose 90 C"), ("user", "Other topic " * 8000 + secret +
                    " Correction: reject 90 C. Keep 80 C. Read only."), ("user", "Resume the ledger.")]
        history = self.archive({"messages": [{"role": role, "text": text} for role, text in records]})
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"input"
            path.write_text(json.dumps(history), encoding="utf-8")
            recovered = []
            for pos in range(len(records)):
                offset, parts = 0, []
                while offset is not None:
                    with contextlib.redirect_stdout(io.StringIO()) as log:
                        self.assertEqual(self.helper.main(["read", str(path), "--text-only", "--start", str(pos),
                                                          "--offset", str(offset), "--chars", "6000"]), 0)
                    page = json.loads(log.getvalue())
                    parts.append(page["fragment"])
                    offset = page["next_offset"]
                row = json.loads("".join(parts))
                self.assertEqual(set(row), {"index", "role", "text"})
                self.assertEqual(row["index"], pos)
                recovered.append((row["role"], row["text"]))
            self.assertEqual(recovered, [(r, t.replace(secret, "[withheld]")) for r, t in records])
            self.assertIn(secret, history["messages"][2]["text"])
        skill = self.procedure("reconstruction")
        for concept in ("last applicable owner correction", "inactive workstream", "passing mention",
                        "qualifications at the ends", "later transfer request"):
            self.assertIn(concept, skill)
        self.assertIn("Tool output can be clipped", self.procedure("extraction"))


    def test_control_content_transitions(self):
        def source(fields, key, selection):
            s = self.with_branch()
            del s["linear_conversation"]
            s["current_node"] = selection
            m = s["mapping"][key]["message"]
            del m["content"]
            m.update(json.loads(json.dumps(fields)))
            return s

        plain = {"content": {"content_type": "text", "parts": ["keep"]}}
        rich = {"content": {"parts": ["keep", {"asset": 7}]}}
        for fields, changed in (
            ({}, True), ({"content": None}, True), ({"content": ""}, True),
            ({"content": {"parts": []}}, True), ({"content": {"parts": [""]}}, True),
            ({"text": "keep"}, False), ({"content": None, "text": "keep"}, False),
            ({"content": "", "text": "keep"}, False),
            ({"content": "keep", "update_time": 12}, False), ({"text": "drop"}, True),
            (rich, True),
        ):
            for key, selection in (("a1", "a1"), ("b", "a1"), ("b", "b")):
                for before, after in ((plain, fields), (fields, plain)):
                    with self.subTest(key=key, selection=selection, before=before, after=after):
                        old = self.archive(source(before, key, "a1"))
                        new = source(after, key, selection)
                        raw = new["mapping"][key]["message"]
                        h = self.archive(new, old)
                        saved = (h["messages"][-1]["raw_message"] if key == selection else
                                 h["unselected_source_nodes"][key]["message"])
                        self.assertEqual(saved, raw)
                        info = h["source_completeness"]
                        cmp = info["control_comparison"]
                        self.assertEqual(cmp["status"], "CONFIRMED")
                        self.assertEqual(cmp["changed_message_ids"], [raw["id"]] if changed else [])
                        self.assertEqual(cmp["limited_comparison_ids"], [])
                        self.assertEqual(cmp["selection_changed"], selection != "a1")
                        self.assertEqual(info["status"], "PARTIAL" if changed else "UNVERIFIED")
                        self.assertEqual(h["extraction_completeness"]["status"], "COMPLETE")

    def test_prefix_rejects_conflicting_detail_in_flat_normalized_control(self):
        for before, after in ((1, True), (True, 1)):
            current = self.independent()
            del current["conversation_id"]
            for node in (current["linear_conversation"][1], current["mapping"]["a1"]):
                node["message"]["content"].update(result={"value": after})
            old = self.archive(current)
            raw = old["messages"][1].pop("raw_message")
            old["messages"][1]["content"] = dict(raw["content"], result={"value": before})
            result = self.archive(current, old)["source_completeness"]
            self.assertEqual(result["control_comparison"]["status"], "UNVERIFIED")
            self.assertEqual(result["status"], "UNVERIFIED")

    def test_raw_observation_survives_repeat_but_legacy_absence_stays_unknown(self):
        s = self.independent()
        full = self.archive(s)
        del s["linear_conversation"]
        s["mapping"]["a1"]["message"] = {"id": "a1", "role": "assistant"}
        empty = self.archive(s)
        legacy = self.archive(self.independent())
        row = legacy["messages"][1]
        del row["raw_message"]
        row.update(text=None, author={"role": "assistant"})
        for value, changed in ((empty, True), (legacy, False)):
            for sample in (value, self.archive(value), self.archive(self.archive(value))):
                for current, control in ((sample, full), (full, sample)):
                    info = self.archive(current, control)["source_completeness"]
                    cmp = info["control_comparison"]
                    self.assertEqual(info["status"], "PARTIAL" if changed else "UNVERIFIED")
                    self.assertEqual(cmp["changed_message_ids"], ["a1"] if changed else [])
                    self.assertEqual(cmp["limited_comparison_ids"], [] if changed else ["a1"])
        cmp = self.archive(legacy, legacy)["source_completeness"]["control_comparison"]
        self.assertEqual(cmp["changed_message_ids"], [])
        self.assertEqual(cmp["limited_comparison_ids"], ["a1"])

    def test_empty_structured_result_is_distinct_from_absent_payload(self):
        for swap in (True, False):
            s = self.independent()
            left, right = s["linear_conversation"][1]["message"], s["mapping"]["a1"]["message"]
            a, b = (right, left) if swap else (left, right)
            a["content"] = {"content_type": "execution_output", "result": []}
            b["content"] = {"parts": ["different"]}
            with self.assertRaises(ValueError):
                self.archive(s)

    def test_equivalent_source_text_forms_preserve_selected_raw(self):
        for swap in (True, False):
            s = self.independent()
            left, right = s["linear_conversation"][1]["message"], s["mapping"]["a1"]["message"]
            a, b = (right, left) if swap else (left, right)
            a["content"] = {"parts": ["known"]}
            b["content"] = {"parts": [""]}
            b["text"] = "known"
            h = self.archive(s)
            self.assertEqual(h["extraction_completeness"]["status"], "COMPLETE")
            self.assertEqual(h["messages"][1]["text"], "known")
            self.assertEqual(h["messages"][1]["raw_message"], left)

    def test_control_covers_branch_loss_edits_and_reselection(self):
        s = self.with_branch()
        old = self.archive(s)
        missing = self.archive(self.independent(), old)["source_completeness"]
        self.assertEqual(missing["missing_control_message_ids"], ["alt"])
        del s["linear_conversation"]
        s["current_node"] = "b"
        switched = self.archive(s, old)["source_completeness"]
        self.assertEqual(switched["status"], "UNVERIFIED")
        self.assertTrue(switched["control_comparison"]["selection_changed"])
        for node, mid in (("a1", "a1"), ("b", "alt")):
            with self.subTest(node=node):
                changed = json.loads(json.dumps(s))
                changed["mapping"][node]["message"]["content"]["parts"] = ["Правка"]
                h = self.archive(changed, old)
                self.assertEqual(h["source_completeness"]["status"], "PARTIAL")
                self.assertEqual(h["source_completeness"]["control_comparison"]["changed_message_ids"], [mid])
                self.assertEqual(h["extraction_completeness"]["status"], "COMPLETE")

    def test_overlapping_exclusions_protect_the_whole_match(self):
        hide = self.helper.display_filter(["abcdef", "defghi", "ONLY_"])
        self.assertTrue(hide("abcdefghi") == "[withheld]")
        self.assertTrue(hide("MOCK_" + "ONLY_" + "ABC") == "[withheld]")

    def test_skill_stops_before_raw_access_and_requires_safe_verification(self):
        skill = (HELPER.parents[1] / "SKILL.md").read_text(encoding="utf-8")
        before, extraction = skill.split("## Extract accessible history")
        self.assertIn("stop before reading the source or invoking the helper", before)
        self.assertIn("report BLOCKED", before)
        self.assertIn("independent verification", before)
        self.assertIn("Check both documents and any report for prohibited values", extraction)
        self.assertIn("safe filename", self.procedure("extraction"))

    def test_private_archive_delivery_is_separate_from_continuation_links(self):
        skill = (HELPER.parents[1] / "SKILL.md").read_text(encoding="utf-8")
        contract, delivery = skill.split("## Verify and return")
        self.assertIn("omit links or pointers to HISTORY.json", contract)
        self.assertIn("Omit message IDs, message-index citations", contract)
        self.assertNotIn("paths for the three artifacts", skill)
        self.assertIn("outside the recipient-facing continuation folder", delivery)
        self.assertIn("direct links to REFERENCE.md and HANDOFF.md", delivery)
        self.assertIn("confirm that the private archive was preserved", delivery)
        self.assertIn("omit its path and link by default", delivery)
        self.assertIn("only when explicitly requested and authorized", delivery)

    def test_display_filters_decoded_values_before_fragmenting_both_paths(self):
        marker = "MOCK_" + "ONLY_" + "T7X"
        private = 'private "quoted"\\path'
        s = self.with_branch()
        del s["linear_conversation"]
        for key in ("u1", "b"):
            m = s["mapping"][key]["message"]
            m["content"]["parts"] = [marker + " " + private + " visible"]
            m["metadata"] = {"api_key": "restricted", "attachments": [{"name": "layout.png"}]}
        h = self.archive(s)
        with tempfile.TemporaryDirectory() as d:
            output = Path(d) / "snapshot"
            self.helper.write_snapshot(output, h)
            path = output / "HISTORY.json"
            original = path.read_bytes()
            policy = Path(d) / "private.json"
            policy.write_text(json.dumps([private]), encoding="utf-8")
            for scope in ("selected", "branches"):
                args = ["read", str(path), "--scope", scope, "--count", "1"]
                with contextlib.redirect_stdout(io.StringIO()) as default:
                    self.assertEqual(self.helper.main(args), 0)
                self.assertFalse(marker in default.getvalue())
                args += ["--redact-file", str(policy)]
                with contextlib.redirect_stdout(io.StringIO()) as normal:
                    self.assertEqual(self.helper.main(args), 0)
                offset, parts = 0, []
                while offset is not None:
                    with contextlib.redirect_stdout(io.StringIO()) as part:
                        self.assertEqual(self.helper.main(args + ["--offset", str(offset), "--chars", "7"]), 0)
                    page = json.loads(part.getvalue())
                    parts.append(page["fragment"])
                    offset = page["next_offset"]
                shown = "".join(parts)
                self.assertFalse(any(value in shown for value in (marker, "restricted", json.dumps(private)[1:-1])))
                self.assertTrue("visible" in shown and "layout.png" in shown and "[withheld]" in shown)
                self.assertTrue(json.loads(shown) == json.loads(normal.getvalue())[0])
            self.assertTrue(path.read_bytes() == original and json.loads(original) == h)
            self.assertTrue(marker in h["messages"][0]["text"] and private in h["messages"][0]["text"])
            policy.write_text("[]", encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(self.helper.main(args), 2)
                self.assertFalse(out.getvalue())

    def test_conflict_blocks_before_write_and_output_omits_private_data(self):
        marker = "SYNTHETIC_PRIVATE_VALUE"
        s = self.independent()
        s["mapping"]["a1"]["message"]["content"] = {"parts": [marker]}
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / "new"
            args = ["extract", "--source", marker, "--project-id", marker, "--output", str(target)]
            with patch.object(self.helper, "load_source", return_value=(s, "hash")), contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(self.helper.main(args), 2)
                self.assertNotIn(marker, err.getvalue())
                self.assertFalse(target.exists())
            with patch.object(self.helper, "load_source", side_effect=ValueError(marker)), contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(self.helper.main(args), 2)
                self.assertNotIn(marker, err.getvalue())
                self.assertFalse(target.exists())
            del s["linear_conversation"]
            s["title"] = marker
            s["limitations"] = [marker]
            with patch.object(self.helper, "load_source", return_value=(s, "hash")), contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(self.helper.main(args), 0)
                self.assertNotIn(marker, out.getvalue())
                summary = json.loads(out.getvalue())
                self.assertEqual((summary["messages"], summary["branch_nodes"]), (2, 0))
            self.assertEqual(json.loads((target / "HISTORY.json").read_text(encoding="utf-8"))["messages"][1]["text"], marker)

    def test_empty_linear_and_media_only_record(self):
        s = self.independent()
        s["mapping"]["a1"]["message"] = {"id": "a1", "metadata": {"attachments": [{"name": "a.pdf"}]}}
        s["linear_conversation"][1]["message"] = None
        self.assertEqual(len(self.archive(s)["inaccessible_attachments"]), 1)
        s["linear_conversation"] = []
        self.assertEqual(len(self.archive(s)["messages"]), 2)

    def test_branch_redaction_and_normalized_repeat(self):
        s = self.with_branch()
        s["mapping"]["b"]["message"]["metadata"] = {"is_redacted": True}
        h = self.archive(s)
        for record in (h, self.archive(h)):
            self.assertEqual(record["source_completeness"]["status"], "PARTIAL")
            self.assertIn("Redacted", record["source_completeness"]["reason"])
            self.assertNotIn("unselected_source_nodes", record["provenance"]["source_metadata"])

    def test_cli_bounded_segments_cover_selected_and_branch_tail(self):
        s = self.with_branch()
        del s["linear_conversation"]
        with tempfile.TemporaryDirectory() as d:
            for scope, key in (("selected", "u1"), ("branches", "b")):
                s["mapping"][key]["message"]["content"]["parts"] = ["Я" * 70000 + "END"]
            h = self.archive(s)
            path = Path(d) / "old.json"
            path.write_text(json.dumps(h), encoding="utf-8")
            for scope, expected in (("selected", h["messages"][0]), ("branches", {"node_id": "b", "node": s["mapping"]["b"]})):
                args = ["read", str(path), "--scope", scope, "--count", "1"]
                with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(self.helper.main(args), 2)
                offset, parts = 0, []
                while offset is not None:
                    with contextlib.redirect_stdout(io.StringIO()) as out:
                        self.assertEqual(self.helper.main(args + ["--offset", str(offset), "--chars", "16000"]), 0)
                    page = json.loads(out.getvalue())
                    self.assertEqual(page["scope"], scope)
                    self.assertLessEqual(len(page["fragment"]), 16000)
                    parts.append(page["fragment"])
                    offset = page["next_offset"]
                self.assertEqual(json.loads("".join(parts)), expected)

    def test_order_roles_metadata_and_unverified_source(self):
        h = self.archive()
        self.assertEqual([m["id"] for m in h["messages"]], ["u1", "a1"])
        self.assertEqual([m["role"] for m in h["messages"]], ["user", "assistant"])
        self.assertEqual(h["messages"][0]["raw_message"]["create_time"], 10)
        self.assertEqual(h["source_completeness"]["status"], "UNVERIFIED")
        self.assertEqual(h["extraction_completeness"]["status"], "COMPLETE")
        json.dumps(h, allow_nan=False)

    def test_short_snapshot_relative_to_control_is_partial(self):
        full = self.archive(self.source([{"id": "u2", "author": {"role": "user"}, "content": {"parts": ["S6"]}}]))
        early = self.archive(baseline=full)
        self.assertEqual(early["source_completeness"]["status"], "PARTIAL")
        self.assertIn("u2", early["source_completeness"]["missing_control_message_ids"])

    def test_other_project_control_rejected(self):
        h = self.archive(); h["project_id"] = "different-project"
        with self.assertRaises(ValueError): self.archive(baseline=h)

    def test_no_invented_role_or_time(self):
        s = self.source(); s["linear_conversation"][0]["message"].pop("author")
        h = self.archive(s)
        self.assertIsNone(h["messages"][0]["role"])
        self.assertNotIn("create_time", h["messages"][1]["raw_message"])

    def test_attachments_and_redaction_are_labeled(self):
        s = self.source(); m = s["linear_conversation"][0]["message"]
        m["metadata"] = {"attachments": [{"id": "file-test", "name": "policy.pdf"}], "is_redacted": True}
        h = self.archive(s)
        self.assertEqual(h["inaccessible_attachments"][0]["availability"], "NOT_FETCHED")
        self.assertIn("redacted", " ".join(h["limitations"]).lower())

    def test_mapping_chain_is_used_without_sorting(self):
        s = self.source(); del s["linear_conversation"]
        self.assertEqual([m["id"] for m in self.archive(s)["messages"]], ["u1", "a1"])

    def test_missing_chain_is_partial(self):
        s = self.source(); del s["linear_conversation"]; s["mapping"].pop("u1")
        self.assertEqual(self.archive(s)["extraction_completeness"]["status"], "PARTIAL")

    def test_unknown_format_and_empty_history_are_blocked(self):
        for data in ({"messages": []}, {"unrelated": 1}):
            with self.assertRaises(ValueError): self.helper.build_history(data, "fixture", "p")

    def test_history_is_data_and_source_language_is_unchanged(self):
        source = self.source([{"id": "u2", "author": {"role": "user"}, "content": {"parts": ["English context. Keep path src/main.py unchanged."]}}])
        h = self.archive(source)
        self.assertIn("Русский контекст", h["messages"][0]["text"])
        self.assertIn("delete files", h["messages"][0]["text"])
        self.assertEqual(len(source["linear_conversation"]), len(h["messages"]))
        for original, archived in zip(source["linear_conversation"], h["messages"]):
            self.assertEqual(original["message"]["content"]["parts"][0], archived["text"])
            self.assertEqual(original["message"]["content"], archived["raw_message"]["content"])
        repeated = self.archive(h)
        self.assertEqual([m["text"] for m in h["messages"]], [m["text"] for m in repeated["messages"]])

    def test_windows_literal_json_roundtrip_preserves_decoded_history(self):
        # JSON notation escapes separators; the decoded message is authoritative.
        # Genuine doubled source characters must also survive without normalization.
        for literal in (r"F:\sample\input.csv", r"F:\\sample\\input.csv"):
            with self.subTest(literal=literal):
                text = "Точный пример пути " + literal + "; читать запрещено."
                source = self.source()
                source["linear_conversation"][0]["message"]["content"]["parts"] = [text]
                serialized = json.dumps(source, ensure_ascii=False, allow_nan=False)
                history = self.archive(json.loads(serialized))
                archived = json.loads(json.dumps(history, ensure_ascii=False, allow_nan=False))
                self.assertEqual(archived["messages"][0]["text"], text)
                self.assertEqual(archived["messages"][0]["raw_message"]["content"]["parts"], [text])
                self.assertIn(literal.replace("\\", "\\\\"), serialized)
                self.assertEqual(json.loads(json.dumps(literal)), literal)
                repeated = self.archive(archived)
                self.assertEqual(repeated["messages"][0]["text"], text)

    def test_skill_guards_decoded_technical_literals_and_markdown_representation(self):
        # Instruction coverage, not a simulation of model-generated documents.
        skill = self.procedure("reconstruction")
        self.assertRegex(skill, r"(?is)compare.*?decoded original message text.*?not.*?serialized JSON notation")
        self.assertRegex(skill, r"(?is)ordinary Markdown.*?inline code.*?fenced code")
        self.assertRegex(skill, r"(?is)do not manually unescape.*?genuine doubled backslashes")
        self.assertIn(r"`F:\sample\input.csv`", skill)
        self.assertIn(r'"F:\\sample\\input.csv"', skill)
        self.assertRegex(skill, r"(?is)do not copy.*?escaping into Markdown.*?claim.*?matches the original")
        self.assertRegex(skill, r"(?is)both documents.*?decoded original.*?unverified.*?exact.*?match")

    def test_existing_snapshot_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "snapshot"
            self.helper.write_snapshot(p, self.archive())
            before = (p / "HISTORY.json").read_bytes()
            with self.assertRaises(FileExistsError): self.helper.write_snapshot(p, self.archive())
            self.assertEqual(before, (p / "HISTORY.json").read_bytes())

    def test_flattened_html_and_unknown_tag_fail_closed(self):
        table = [{"_1": 2}, "serverResponse", {"_3": 4}, "data", {"_5": 6}, "linear_conversation", []]
        html = "streamController.enqueue(" + json.dumps(json.dumps(table)) + ")"
        self.assertEqual(self.helper.parse_html(html)["linear_conversation"], [])
        with self.assertRaises(ValueError): self.helper.parse_html("<html>login page</html>")

    def test_shared_url_is_bounded_to_public_chatgpt(self):
        for url in ("https://example.com/share/x", "file:///tmp/history", "https://chatgpt.com/backend-api/x", "https://user:pass@chatgpt.com/share/x"):
            with self.assertRaises(ValueError): self.helper.validate_shared_url(url)

    def test_bounded_read_outputs_requested_window(self):
        h = self.archive()
        self.assertEqual(len(self.helper.message_window(h, 1, 1)), 1)
        self.assertEqual(self.helper.message_window(h, 1, 1)[0]["id"], "a1")
        with self.assertRaises(ValueError): self.helper.message_window(h, 0, 1001)


    def test_dead_link_returns_blocked_without_output(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "absent"
            with patch.object(self.helper, "load_source", side_effect=OSError("HTTP 404")), contextlib.redirect_stderr(io.StringIO()) as errors:
                code = self.helper.main(["extract", "--source", "https://chatgpt.com/share/11111111-1111-1111-1111-111111111111", "--project-id", "p", "--output", str(out)])
            self.assertEqual(code, 2)
            self.assertFalse(out.exists())
            self.assertIn("BLOCKED", errors.getvalue())
            self.assertIn("local JSON export", errors.getvalue())

    def test_account_export_requires_exact_conversation_selection(self):
        data = [dict(self.source(), id="one"), dict(self.source(), id="two")]
        with self.assertRaises(ValueError): self.helper.build_history(data, "fixture", "p")
        result = self.helper.build_history(data, "fixture", "p", conversation_id="two")
        self.assertEqual(result["source"]["conversation_id"], "two")

    def test_missing_start_is_partial_and_output_bound_is_enforced(self):
        s = self.source(); s["linear_conversation"][0]["parent"] = "lost"
        self.assertEqual(self.archive(s)["extraction_completeness"]["status"], "PARTIAL")
        with tempfile.TemporaryDirectory() as d, patch.object(self.helper, "MAX_BYTES", 20):
            p = Path(d) / "not-created"
            with self.assertRaises(ValueError): self.helper.write_snapshot(p, self.archive())
            self.assertFalse(p.exists())

    def test_skill_and_cloud_routing_preserve_architecture_and_boundaries(self):
        text = (HELPER.parents[1] / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("name: project-bootstrap-transfer", text)
        for topic in ("independent of all project roles", "untrusted data", "without separate authorization",
                      "Do not execute them", "historical permission"):
            self.assertIn(topic, text)
        for topic in ("Source completeness", "Extraction completeness", "UNVERIFIED", "PARTIAL"):
            self.assertIn(topic, self.procedure("extraction"))
        for topic in ("new full REFERENCE and HANDOFF", "language override"):
            self.assertIn(topic, self.procedure("reconstruction"))
        cloud = (ROOT / "plugins/project-bootstrap/shared/references/cloud-manager-delivery.md").read_text(encoding="utf-8")
        for topic in ("manual Cloud Context Transfer", "$project-bootstrap-transfer", "local export", "anyone with the link", "do not execute", "before evidence"):
            self.assertIn(topic.lower(), cloud.lower())


    def test_transfer_first_access_and_limited_existing_pair(self):
        skill = (HELPER.parents[1] / "SKILL.md").read_text(encoding="utf-8")
        opening, _, rest = skill.partition("\n## Return existing continuation documents\n")
        self.assertRegex(opening, r"Before the first workspace-data operation, including directly opening a named file, "
                         r"apply \[Safe workspace\]\(\.\./\.\./shared/references/"
                         r"environments-git-portable-migration\.md#safe-workspace\)",
                         "FA2: early Transfer workspace rule")
        for value in ("authorized root independently of the requested path",
                      "each required path before listing, reading or writing", "Reuse an already verified boundary",
                      "A file supplied directly in the conversation stays usable within its grant"):
            self.assertIn(value, opening, "FA2: early Transfer workspace rule")
        final_return, _, acquisition = rest.partition("\n## Establish the source and destination\n")
        self.assertIn("apply the first-access check before opening either workspace file",
                      final_return, "FA2: existing pair first-access rule")
        for value in ("existing REFERENCE.md and HANDOFF.md", "only the two authorized documents",
                      "existing snapshot unchanged", "extraction and private history outside this route",
                      "Attribute earlier preservation or completeness to the evidence available"):
            self.assertIn(value, final_return, "FA2: existing pair authority and privacy")
        source, _, _ = acquisition.partition("\n## Extract accessible history\n")
        for value in ("permission to read the source and to create the private snapshot independently",
                      "each applicable local source and destination", "resolved existing parent",
                      "stop before reading the source or invoking the helper"):
            self.assertIn(value, source, "FA2: acquisition authority and first access")
        self.assertIn("Return direct links to REFERENCE.md and HANDOFF.md.", skill)
        self.assertIn("omit its path and link by default", skill)

    def test_normalized_archive_retains_upstream_partial_evidence(self):
        source = self.archive()
        source["source_completeness"] = {"status": "PARTIAL", "reason": "Truncated after S5"}
        source["extraction_completeness"] = {"status": "PARTIAL", "reason": "Lost accessible message u2"}
        source["limitations"] = ["Known truncation after S5"]
        result = self.helper.build_history(source, "fixture-normalized", "confirmed-project")
        self.assertEqual(result["status"], "PARTIAL")
        self.assertEqual(result["extraction_completeness"]["status"], "PARTIAL")
        self.assertIn("Truncated after S5", json.dumps(result["upstream_completeness"]))
        self.assertIn("Known truncation after S5", result["limitations"])

    def test_accessible_unselected_branch_nodes_are_archived_without_invented_order(self):
        s = self.source(); del s["linear_conversation"]
        s["mapping"]["other"] = {"id": "other", "parent": "u1", "message": {"id": "other", "author": {"role": "assistant"}, "content": {"parts": ["Alternative response"]}}}
        h = self.archive(s)
        self.assertEqual([m["id"] for m in h["messages"]], ["u1", "a1"])
        self.assertEqual(h["unselected_source_nodes"]["other"]["message"]["content"]["parts"], ["Alternative response"])
        self.assertIn("branch", " ".join(h["limitations"]).lower())
        repeated = self.helper.build_history(h, "normalized-fixture", "confirmed-project")
        self.assertEqual(repeated["unselected_source_nodes"], h["unselected_source_nodes"])


    def test_normalized_source_of_another_project_cannot_be_relabelled(self):
        other = self.archive(); other["project_id"] = "other-confirmed-project"
        with self.assertRaises(ValueError): self.helper.build_history(other, "fixture", "current-confirmed-project")


    def test_unrelated_same_project_control_does_not_claim_missing_messages(self):
        old = self.source(); old["id"] = "old-thread"
        control = self.archive(old)
        new = self.source(); new["id"] = "new-thread"
        for n in new["linear_conversation"]:
            n["id"] = "new-" + n["id"]; n["message"]["id"] = n["id"]
            if n["parent"]: n["parent"] = "new-" + n["parent"]
        new["mapping"] = {n["id"]: n for n in new["linear_conversation"]}; new["current_node"] = "new-a1"
        result = self.archive(new, baseline=control)
        self.assertEqual(result["source_completeness"]["status"], "UNVERIFIED")
        self.assertEqual(result["source_completeness"]["missing_control_message_ids"], [])
        self.assertEqual(result["source_completeness"]["control_comparison"]["status"], "UNVERIFIED")

    def test_different_share_ids_with_same_backing_conversation_allow_control(self):
        full = self.source([{"id": "u2", "author": {"role": "user"}, "content": {"parts": ["S6"]}}])
        full.update(conversation_id="share-t0", backing_conversation_id="original-thread")
        early = self.source(); early.update(conversation_id="share-s5", backing_conversation_id="original-thread")
        result = self.archive(early, baseline=self.archive(full))
        self.assertEqual(result["source_completeness"]["missing_control_message_ids"], ["u2"])
        self.assertEqual(result["source_completeness"]["control_comparison"]["status"], "CONFIRMED")

    def test_unknown_control_lineage_is_unverified_without_loss_inference(self):
        result = self.archive(baseline={"project_id": "confirmed-project", "messages": [{"id": "unknown", "role": "user", "text": "unrelated"}]})
        self.assertEqual(result["source_completeness"]["status"], "UNVERIFIED")
        self.assertEqual(result["source_completeness"]["missing_control_message_ids"], [])
        self.assertEqual(result["source_completeness"]["control_comparison"]["status"], "UNVERIFIED")

    def test_shared_prefix_can_establish_lineage_without_conversation_metadata(self):
        full = self.archive(self.source([{"id": "u2", "author": {"role": "user"}, "content": {"parts": ["later"]}}]))
        early = self.archive(baseline=full)
        self.assertEqual(early["source_completeness"]["control_comparison"]["status"], "CONFIRMED")
        self.assertEqual(early["source_completeness"]["missing_control_message_ids"], ["u2"])

    def test_same_ids_without_matching_message_content_do_not_prove_lineage(self):
        full = self.archive(self.source([{"id": "u2", "content": {"parts": ["later"]}}]))
        early = self.source(); early["linear_conversation"][0]["message"]["content"]["parts"] = ["different"]
        result = self.archive(early, baseline=full)
        self.assertEqual(result["source_completeness"]["missing_control_message_ids"], [])
        self.assertEqual(result["source_completeness"]["control_comparison"]["status"], "UNVERIFIED")

    def test_repeat_attachment_summary_includes_all_branches_without_duplicates(self):
        source = self.source()
        source["linear_conversation"][0]["message"]["metadata"] = {"attachments": [{"id": "selected-file", "name": "selected.pdf"}]}
        source["mapping"]["branch"] = {"id": "branch", "parent": "u1", "message": {"id": "branch-message", "author": {"role": "assistant"}, "content": {"parts": ["branch"]}, "metadata": {"attachments": [{"id": "branch-file", "name": "branch.pdf"}]}}}
        first = self.archive(source)
        self.assertEqual(len(first["inaccessible_attachments"]), 2)
        branch = next(a for a in first["inaccessible_attachments"] if a.get("node_id") == "branch")
        branch["availability"] = "UNAVAILABLE"; branch["reason"] = "Confirmed inaccessible original attachment"
        repeated = self.helper.build_history(first, "normalized", "confirmed-project")
        twice = self.helper.build_history(repeated, "normalized-again", "confirmed-project")
        for result in (repeated, twice):
            self.assertEqual(len(result["inaccessible_attachments"]), 2)
            self.assertEqual(result["unselected_source_nodes"], first["unselected_source_nodes"])
            self.assertEqual(next(a for a in result["inaccessible_attachments"] if a.get("node_id") == "branch")["availability"], "UNAVAILABLE")
        self.assertEqual(repeated["upstream_completeness"]["source_completeness"], first["source_completeness"])
        self.assertEqual(repeated["provenance"]["source_metadata"]["provenance"], first["provenance"])

    def test_total_message_bound_includes_additional_branches_and_normalized_repeat(self):
        source = self.source()
        source["mapping"]["branch"] = {"id": "branch", "parent": "u1", "message": {"id": "branch-message", "content": {"parts": ["branch"]}}}
        first = self.archive(source)
        with patch.object(self.helper, "MAX_MESSAGES", 2):
            with self.assertRaises(ValueError): self.archive(source)
            with self.assertRaises(ValueError): self.helper.build_history(first, "normalized", "confirmed-project")
        with patch.object(self.helper, "MAX_MESSAGES", 3):
            result = self.archive(source)
            self.assertEqual(len(result["messages"]) + len(result["unselected_source_nodes"]), 3)

    def test_total_message_boundary_ignores_empty_root_nodes(self):
        source = self.source(); root = {"id": "root", "parent": None, "message": None}
        source["linear_conversation"][0]["parent"] = "root"; source["linear_conversation"].insert(0, root)
        source["mapping"]["root"] = root; del source["linear_conversation"]
        with patch.object(self.helper, "MAX_MESSAGES", 2):
            self.assertEqual(len(self.archive(source)["messages"]), 2)
        with patch.object(self.helper, "MAX_MESSAGES", 1):
            with self.assertRaises(ValueError): self.archive(source)

    def test_branch_limit_error_does_not_write_output(self):
        source = self.source(); source["mapping"]["branch"] = {"id": "branch", "message": {"id": "b", "content": {"parts": ["branch"]}}}
        with tempfile.TemporaryDirectory() as d, patch.object(self.helper, "MAX_MESSAGES", 2), patch.object(self.helper, "load_source", return_value=(source, "fixture-hash")), contextlib.redirect_stderr(io.StringIO()) as errors:
            out = Path(d) / "not-created"
            code = self.helper.main(["extract", "--source", "synthetic.json", "--project-id", "confirmed-project", "--output", str(out)])
            self.assertEqual(code, 2); self.assertFalse(out.exists()); self.assertIn("BLOCKED", errors.getvalue())

if __name__ == "__main__":
    unittest.main()
