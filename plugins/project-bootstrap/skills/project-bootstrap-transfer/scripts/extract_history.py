#!/usr/bin/env python3
"""Bounded public/local extraction. Never executes page JavaScript or history commands."""
from __future__ import annotations
import argparse
import datetime
import hashlib
from heapq import merge
import json
from itertools import islice
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

MAX_BYTES = 64 * 1024 * 1024
MAX_MESSAGES = 100000
VERSION = "1"
EXTRACTOR_VERSION = "0.2.2"


class ExtractionError(ValueError):
    """Fixed diagnostic safe for display even when the input is private."""


def validate_shared_url(url):
    p = urllib.parse.urlsplit(url)
    if (p.scheme != "https" or p.hostname != "chatgpt.com" or p.username or p.password
            or p.port not in (None, 443) or p.query or p.fragment
            or not re.fullmatch(r"/share/[0-9a-fA-F-]{36}", p.path)):
        raise ExtractionError("Use a user-provided public https://chatgpt.com/share/<id> URL without credentials")
    return url

class PublicRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_shared_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def load_source(source):
    if source.startswith("https://"):
        validate_shared_url(source)
        opener = urllib.request.build_opener(PublicRedirect())
        with opener.open(urllib.request.Request(source, headers={"User-Agent": "Mozilla/5.0"}), timeout=25) as response:
            raw = response.read(MAX_BYTES + 1)
    else:
        path = Path(source)
        if path.stat().st_size > MAX_BYTES:
            raise ExtractionError("Source exceeds 64 MiB; supply a smaller explicit conversation export")
        raw = path.read_bytes()
    if len(raw) > MAX_BYTES:
        raise ExtractionError("Source exceeds 64 MiB; no partial archive was written")
    text = raw.decode("utf-8-sig")
    data = parse_html(text) if text.lstrip().startswith("<") else json.loads(text)
    return data, hashlib.sha256(raw).hexdigest()

def parse_html(text):
    # This is published page data, not a private API. Format changes fail closed.
    chunks = re.findall(r'streamController\.enqueue\(("(?:[^"\\]|\\.)*")\)', text)
    for chunk in chunks:
        try:
            table = json.loads(json.loads(chunk))
        except (ValueError, TypeError):
            continue
        if not isinstance(table, list):
            continue
        memo, active = {}, set()
        def decode(index, depth=0):
            if depth > 300 or not isinstance(index, int):
                raise ExtractionError("Unsupported/deep published page data")
            if index < 0:
                if index in (-1, -5): return None
                raise ExtractionError("Unsupported numeric sentinel in conversation data")
            if index >= len(table) or index in active:
                raise ExtractionError("Invalid or cyclic published data reference")
            if index in memo: return memo[index]
            value = table[index]; active.add(index)
            if isinstance(value, dict):
                result = {}
                for k, v in value.items():
                    if not re.fullmatch(r"_\d+", k): raise ExtractionError("Unknown published object encoding")
                    result[decode(int(k[1:]), depth+1)] = decode(v, depth+1)
            elif isinstance(value, list):
                if value and isinstance(value[0], str): raise ExtractionError("Unknown published typed encoding")
                result = [decode(v, depth+1) for v in value]
            else: result = value
            active.remove(index); memo[index] = result; return result
        for value in table:
            if not isinstance(value, dict): continue
            for key, ref in value.items():
                if re.fullmatch(r"_\d+", key) and int(key[1:]) < len(table) and table[int(key[1:])] == "serverResponse":
                    response = decode(ref)
                    data = response.get("data") if isinstance(response, dict) else None
                    if isinstance(data, dict) and ("linear_conversation" in data or "mapping" in data): return data
    raise ExtractionError("No supported public conversation data; use a user-provided JSON export")

def redacted(message):
    return bool(message.get("is_redacted") or (message.get("metadata") or {}).get("is_redacted"))


def same_json(left, right):
    """JSON booleans are distinct from numbers, including inside arrays and objects."""
    if isinstance(left, bool) or isinstance(right, bool):
        return left is right
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(same_json(v, right[k]) for k, v in left.items())
    if isinstance(left, (list, tuple)) and isinstance(right, (list, tuple)):
        return len(left) == len(right) and all(same_json(x, y) for x, y in zip(left, right))
    return left == right


def message_text(message):
    content = message.get("content")
    primary = content if isinstance(content, str) else visible_text(content)
    fallback = message.get("text")
    if fallback is not None and not isinstance(fallback, str):
        raise ExtractionError("Unsupported message text representation")
    if primary and fallback and primary != fallback:
        raise ExtractionError("Conflicting content and text fields")
    if primary or fallback is None:
        return primary
    return fallback


def content_detail(content):
    """Only plain text wrappers can be represented completely by decoded text."""
    if content is None or isinstance(content, str):
        return None
    if isinstance(content, dict) and content.get("content_type", "text") == "text":
        if set(content) <= {"content_type", "parts"}:
            parts = content.get("parts", [])
            if isinstance(parts, list) and all(isinstance(part, str) for part in parts):
                return None
        if set(content) <= {"content_type", "text"} and isinstance(content.get("text"), str):
            return None
    return content


def substantial(message):
    # Ignore transport timestamps and UI metadata, but never hide media or redaction.
    author = message.get("author") or {}
    return (message.get("id"), author.get("role", message.get("role")),
            (message_text(message), content_detail(message.get("content"))), redacted(message),
            attachment_records(message), author.get("name"), message.get("recipient"))


def has_content(message):
    return bool(message_text(message)) or content_detail(message.get("content")) is not None


def reconcile(node, mapped, losses):
    if mapped.get("id", node["id"]) != node["id"] or (
            "parent" in mapped and mapped["parent"] != node.get("parent")):
        raise ExtractionError("Conflicting node identity or parent order")
    left, right = node.get("message"), mapped.get("message")
    if left is right:
        return node
    if any(m is not None and not isinstance(m, dict) for m in (left, right)):
        raise ExtractionError("Invalid source message")
    a, b = left or {}, right or {}
    left_fields, right_fields = substantial(a), substantial(b)
    # Both sides here are direct source observations, so empty and absent
    # plain text are equivalent. Keep both raw inputs untouched.
    def comparable(fields):
        text, detail = fields[2]
        return (*fields[:2], (text or "", detail), *fields[3:])

    if left is not None and right is not None and same_json(comparable(left_fields), comparable(right_fields)):
        return node
    if left is None or right is None or has_content(a) != has_content(b):
        full, empty = (a, b) if right is None or has_content(a) else (b, a)
        full_fields, empty_fields = (left_fields, right_fields) if full is a else (right_fields, left_fields)
        if (all(empty_fields[i] is None or same_json(empty_fields[i], full_fields[i]) for i in (0, 1, 5, 6))
                and (not empty_fields[3] or full_fields[3])
                and (not empty_fields[4] or same_json(empty_fields[4], full_fields[4]))):
            losses.append("One representation lacked message content. Kept the populated record intact")
            return dict(node, message=full)
    raise ExtractionError("Conflicting linear and mapping message variants. Supply one verified representation")


def ordered_nodes(data):
    losses = []
    if data.get("mapping") is not None and not isinstance(data["mapping"], dict):
        raise ExtractionError("Invalid source mapping")
    if isinstance(data.get("linear_conversation"), list) and (
            data["linear_conversation"] or not data.get("mapping") or not data.get("current_node")):
        nodes = data["linear_conversation"]
        if any(not isinstance(n, dict) for n in nodes): raise ExtractionError("Invalid conversation node")
        if nodes and nodes[0].get("parent"): losses.append("Published chain starts with a missing ancestor")
        mapping = data.get("mapping")
        if isinstance(mapping, dict):
            if any(n.get("id") not in mapping for n in nodes): losses.append("Published linear nodes missing from mapping")
            nodes = [reconcile(n, mapping[n["id"]], losses) if n.get("id") in mapping else n for n in nodes]
        identified = [n["id"] for n in nodes if n.get("id")]
        if len(identified) != len(set(identified)):
            raise ExtractionError("Duplicate linear node identity")
        for i, node in enumerate(nodes):
            if i and (not nodes[i-1].get("id") or node.get("parent") != nodes[i-1].get("id")):
                losses.append("Published linear parent chain has a gap")
        if nodes and data.get("current_node") and nodes[-1].get("id") != data["current_node"]:
            losses.append("Published chain does not reach current_node")
        return nodes, losses
    mapping = data.get("mapping")
    if not isinstance(mapping, dict) or not data.get("current_node"):
        raise ExtractionError("No explicit message order; do not infer order from JSON object keys")
    nodes, seen, current = [], set(), data["current_node"]
    message_count = 0
    while current:
        if current in seen: raise ExtractionError("Cyclic conversation parent chain")
        seen.add(current)
        if current not in mapping:
            losses.append("Missing parent node in selected conversation chain"); break
        node = mapping[current]
        if node.get("id", current) != current:
            raise ExtractionError("Conflicting mapping node identity")
        nodes.append(dict(node, id=current))
        current = node.get("parent")
        if node.get("message") is not None: message_count += 1
        if message_count > MAX_MESSAGES: raise ExtractionError("Too many messages in selected chain")
    return list(reversed(nodes)), losses

def visible_text(content):
    if not isinstance(content, dict): return None
    parts = content.get("parts")
    if isinstance(parts, list):
        strings = [p for p in parts if isinstance(p, str)]
        if strings: return "\n".join(strings)
    return content.get("text") if isinstance(content.get("text"), str) else None

def attachment_records(message):
    found = []
    def visit(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if key == "attachments" and isinstance(item, list):
                    for a in item: found.append({"metadata": a, "availability": "NOT_FETCHED", "reason": "Attachment bytes are not in the extracted message; no download or reconstruction attempted"})
                elif key in ("asset_pointer", "image_url", "audio_url"):
                    found.append({"metadata": {key: item}, "availability": "NOT_FETCHED", "reason": "Referenced media is not archived as bytes"})
                else: visit(item)
        elif isinstance(value, list):
            for item in value: visit(item)
    visit(message)
    if isinstance(message, dict) and isinstance(message.get("rendered"), dict):
        rendered = message["rendered"]
        for block in rendered.get("blocks") or []:
            if isinstance(block, dict) and block.get("kind") == "media_reference":
                found.append({"metadata": block, "availability": "NOT_FETCHED",
                              "reason": "Rendered media reference only; original bytes not acquired"})
        if type(rendered.get("ordinal")) is int:
            for index, record in enumerate(found):
                record.update(rendered_ordinal=rendered["ordinal"], media_index=index)
    return found


def record_fields(record):
    """Prefer preserved raw evidence. Older normalized records can lack it."""
    raw = record.get("raw_message")
    if raw is None:
        raw = record if "content" in record else {}
    mid, role, (text, content), *metadata = substantial(raw)
    if record.get("text") is not None:
        if not isinstance(record["text"], str):
            raise ExtractionError("Unsupported normalized message text")
        if text is not None and text != record["text"]:
            raise ExtractionError("Conflicting normalized and raw text")
        text = record["text"]
    # On a normalized repeat the legacy row itself may have been wrapped
    # as raw_message. Absent metadata there cannot establish a removal.
    if not any(k in raw for k in ("author", "content", "metadata")):
        metadata = [value or None for value in metadata]
    return (record.get("id", record.get("message_id", mid)), record.get("role") or role,
            text, content, *metadata)


UNKNOWN_CONTENT = object()
PLAIN_CONTENT = object()


def structured_origin(history):
    """Follow preserved extraction evidence through normalized repeats."""
    for _ in range(10):
        if not isinstance(history, dict):
            break
        if "mapping" in history or "linear_conversation" in history:
            return True
        extraction = history.get("extraction_completeness") or {}
        if extraction.get("status") == "COMPLETE":
            return True
        if extraction.get("status") == "PARTIAL" and "Normalized local export" not in extraction.get("reason", ""):
            return True
        history = (history.get("provenance") or {}).get("source_metadata")
    return False


def comparison_fields(record, structured):
    mid, role, text, detail, *metadata = record_fields(record)
    raw = record.get("raw_message")
    # Old normalized rows may be wrapped as raw_message by a repeat. Their
    # index describes the archive row, not direct observation of empty content.
    observed = "content" in record
    if isinstance(raw, dict):
        wrapped = "index" in raw and ("source_index" in raw or "source_linear_index" in raw)
        observed |= "content" in raw or (structured and bool(raw) and not wrapped)
    if observed:
        text = text or ""
        if detail is None:
            detail = PLAIN_CONTENT
    else:
        text = UNKNOWN_CONTENT if text is None else text
        detail = UNKNOWN_CONTENT
    return mid, role, text, detail, *metadata


def control_comparison(data, messages, baseline, current_structured, prior_structured):
    """Project identity is not proof that two snapshots share conversation lineage."""
    def identities(value):
        backing = conversation = None
        for _ in range(8):
            if not isinstance(value, dict): break
            backing = backing or value.get("backing_conversation_id")
            source = value.get("source") or {}
            conversation = conversation or value.get("conversation_id") or value.get("id") or source.get("conversation_id")
            value = (value.get("provenance") or {}).get("source_metadata")
        return backing, conversation
    current_backing, current_id = identities(data)
    control_backing, control_id = identities(baseline)
    if current_backing and control_backing:
        if current_backing == control_backing:
            return {"status": "CONFIRMED", "reason": "Matching source backing_conversation_id", "conversation_id": current_backing}
        return {"status": "UNVERIFIED", "reason": "Conflicting backing conversation identities; control not applied"}
    if current_id and current_id == control_id:
        return {"status": "CONFIRMED", "reason": "Matching source conversation identity", "conversation_id": current_id}
    # Different share IDs may represent one original conversation. A common ordered,
    # content-matching prefix with a user message establishes observed lineage only.
    prefix, has_user = 0, False
    for current, control in zip(messages, baseline.get("messages") or []):
        mid, role, text, content, *_ = comparison_fields(current, current_structured)
        other_id, other_role, other_text, other_content, *_ = comparison_fields(control, prior_structured)
        if not mid or not role or not text or text is UNKNOWN_CONTENT or not same_json((mid, role, text), (other_id, other_role, other_text)):
            break
        if content is not UNKNOWN_CONTENT and other_content is not UNKNOWN_CONTENT and not same_json(content, other_content):
            break
        prefix += 1; has_user = has_user or role == "user"
    if prefix >= 2 and has_user:
        return {"status": "CONFIRMED", "reason": "Common ordered message-ID/content prefix including a user message", "matching_prefix_records": prefix}
    return {"status": "UNVERIFIED", "reason": "Common conversation lineage is not established; control not applied"}


def compare_records(messages, branches, baseline, comparison, structured, prior_structured):
    """Match both paths by stable message ID, independently of selection order."""
    def records(selected, alternatives, structured):
        for message in selected:
            key, *fields = comparison_fields(message, structured)
            yield key, fields
        for node in alternatives.values():
            raw = node.get("message")
            if raw is not None:
                key, *fields = comparison_fields({"raw_message": raw}, structured=True)
                yield key, fields

    def index(rows):
        by_id = {}
        unidentified = 0
        for key, value in rows:
            if not key:
                unidentified += 1
            elif key in by_id:
                raise ExtractionError("Duplicate message IDs across control or available branches")
            else:
                by_id[key] = value
        return by_id, unidentified

    current, unknown = index(records(messages, branches, structured))
    prior = baseline["messages"]
    old, unidentified = index(records(prior, baseline.get("unselected_source_nodes") or {}, prior_structured))
    missing, changed, limited = [], [], []
    for key, value in old.items():
        if key not in current:
            missing.append(key)
            continue
        observed = current[key]
        uncertain = False
        for before, after in zip(value, observed):
            if before is UNKNOWN_CONTENT or after is UNKNOWN_CONTENT:
                uncertain = True
            elif not same_json(before, after):
                if before is not None and after is not None:
                    changed.append(key)
                    break
                uncertain = True
        else:
            if uncertain:
                limited.append(key)
    selected = {m.get("id", m.get("message_id")) for m in messages}
    previous = {m.get("id", m.get("message_id")) for m in prior}
    comparison.update(scope="Identified messages across selected and additional branches",
                      selection_changed=any(key in current and key in old for key in selected ^ previous),
                      changed_message_ids=changed, limited_comparison_ids=limited,
                      unidentified_control_records=unidentified,
                      unidentified_current_records=unknown)
    return missing


def attachment_summary(messages, unselected, previous):
    """Recompute raw-record markers once, retaining known upstream availability."""
    records, aliases = {}, {}
    for message in messages:
        if message.get("id") and message.get("node_id"): aliases[message["id"]] = message["node_id"]
    for key, node in unselected.items():
        raw = node.get("message")
        if isinstance(raw, dict) and raw.get("id"): aliases[raw["id"]] = key
    def add(record):
        anchor = record.get("node_id") or record.get("message_id")
        anchor = aliases.get(anchor, anchor)
        key = (anchor, record.get("rendered_ordinal"), record.get("media_index"),
               json.dumps(record.get("metadata"), sort_keys=True, ensure_ascii=False))
        records[key] = record
    for message in messages:
        for record in attachment_records(message["raw_message"]):
            record["message_id"] = message.get("id")
            if message.get("node_id"): record["node_id"] = message["node_id"]
            add(record)
    for key, node in unselected.items():
        for record in attachment_records(node.get("message")):
            record["node_id"] = key
            if isinstance(node.get("message"), dict): record["message_id"] = node["message"].get("id")
            add(record)
    # Previous markers are evidence; do not replace an established availability with
    # a new generic NOT_FETCHED label or reconstruct missing attachment content.
    # A legacy rendered summary without positions can already be fully represented.
    legacy = {json.dumps({k: v for k, v in record.items() if k not in ("rendered_ordinal", "media_index")},
                         sort_keys=True, ensure_ascii=False)
              for record in records.values() if "rendered_ordinal" in record} if previous else set()
    for record in previous or []:
        if not isinstance(record, dict): raise ExtractionError("Invalid inherited attachment marker")
        if legacy and json.dumps(record, sort_keys=True, ensure_ascii=False) in legacy:
            continue
        add(dict(record))
    return list(records.values())


RENDERED = "rendered_shared_conversation"


def capture_rows(data):
    """Only explicit browser checkpoints with a full, stable inventory can resume."""
    if (data.get("source_kind") != RENDERED or not isinstance(data.get("messages"), list)
            or any(k in data for k in ("mapping", "linear_conversation", "unselected_source_nodes"))):
        raise ExtractionError("Expected a normalized browser checkpoint")
    provenance = data["browser_provenance"]
    validate_shared_url(provenance["url"])
    if not all(isinstance(provenance.get(k), str) and provenance[k].strip()
               for k in ("browser", "method", "captured_at_utc")):
        raise ExtractionError("Missing browser acquisition evidence")
    coverage = data["coverage"]
    inventory = coverage["inventory"]
    if not isinstance(inventory, list) or not 1 <= len(inventory) <= MAX_MESSAGES:
        raise ExtractionError("Expected a bounded browser inventory")
    keys = set()
    for i, item in enumerate(inventory, 1):
        key = item["view_key"]
        if (type(item["ordinal"]) is not int or item["ordinal"] != i or not isinstance(key, str)
                or not key.strip() or key in keys or not isinstance(item["role"], str) or not item["role"].strip()):
            raise ExtractionError("Invalid browser inventory order, key or role")
        keys.add(key)
    rows = {}
    last = 0
    for row in data["messages"]:
        raw = row["raw_message"]
        view = raw["rendered"]
        n = view["ordinal"]
        if (type(n) is not int or not last < n <= len(inventory)
                or view["view_key"] != inventory[n-1]["view_key"]
                or row["role"] != inventory[n-1]["role"] or raw.get("role", row["role"]) != row["role"]):
            raise ExtractionError("Browser record identity, role or order mismatch")
        record_fields(row)
        if (view.get("placeholder") or view.get("partial") or not isinstance(row["text"], str)
                or not (row["text"].strip() or
                        any(isinstance(v, dict) and v for v in view.get("attachments", [])) or
                        any(b.get("kind") == "media_reference" for b in view.get("blocks", [])))):
            raise ExtractionError("Unverified browser body; keep incomplete evidence separate")
        last = n
        rows[n] = row
    if not rows:
        raise ExtractionError("No confirmed browser records")
    for key, actual in (("expected", len(keys)), ("captured", len(rows)),
                        ("missing_ordinals", [n for n in range(1, len(keys)+1) if n not in rows])):
        if key in coverage and not same_json(coverage[key], actual):
            raise ExtractionError("Browser coverage disagrees with records")
    return rows


def resume_capture(base, batch, digest):
    prior, incoming = capture_rows(base), capture_rows(batch)
    a, b = base["browser_provenance"], batch["browser_provenance"]
    if (a["url"] != b["url"] or not same_json(base["coverage"]["inventory"], batch["coverage"]["inventory"])
            or base.get("project_id") != batch.get("project_id")):
        raise ExtractionError("Incompatible browser sources or inventories")
    overlap = prior.keys() & incoming.keys()
    if not overlap or not any(prior[n]["text"].strip() for n in overlap):
        raise ExtractionError("A common nonempty browser message is required")
    if any(not same_json(prior[n], incoming[n]) for n in overlap):
        raise ExtractionError("Conflicting browser records; preserve both captures separately")
    prior.update(incoming)
    inventory = base["coverage"]["inventory"]
    missing = [item["ordinal"] for item in inventory if item["ordinal"] not in prior]
    receipts = list(a.get("batches", []))
    if not any(r["sha256"] == digest for r in receipts):
        receipts.append({"sha256": digest, "acquisition": b, "added": len(incoming)-len(overlap),
                         "prior_status": {k: batch[k] for k in ("source_completeness", "extraction_completeness", "status") if k in batch}})
    result = dict(base, messages=[prior[n] for n in sorted(prior)],
                  browser_provenance=dict(a, batches=receipts),
                  coverage={"inventory": inventory, "expected": len(inventory),
                            "captured": len(prior), "missing_ordinals": missing},
                  limitations=list(dict.fromkeys(base.get("limitations", []) + batch.get("limitations", []))))
    # Gaps are derived at extraction time. Never clear an independent upstream loss.
    for field in ("source_completeness", "extraction_completeness"):
        if ((batch.get(field) or {}).get("status") == "PARTIAL"
                and (base.get(field) or {}).get("status") != "PARTIAL"):
            result[field] = batch[field]
    if batch.get("status") == "PARTIAL":
        result["status"] = "PARTIAL"
    return result


def resume_local(args):
    def checkpoint(name):
        path = Path(name)
        with path.open("rb") as handle:
            raw = handle.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ExtractionError("Browser input exceeds 64 MiB")
        return json.loads(raw), hashlib.sha256(raw).hexdigest()

    current, original = checkpoint(args.source)
    count = len(current["messages"])
    total = 0
    for name in args.batch:
        batch, digest = checkpoint(name)
        total += len(json.dumps(batch, ensure_ascii=False).encode("utf-8"))
        if total > MAX_BYTES:
            raise ExtractionError("Batch group exceeds 64 MiB; resume in smaller groups")
        current = resume_capture(current, batch, digest)
    current["browser_provenance"].setdefault("initial_sha256", original)
    current["browser_provenance"]["resumed_from_sha256"] = original
    encoded = json.dumps(current, ensure_ascii=False, allow_nan=False).encode("utf-8")
    if len(encoded) > MAX_BYTES:
        raise ExtractionError("Combined browser source exceeds 64 MiB")
    with Path(args.output).open("xb") as handle:
        handle.write(encoded)
    print(json.dumps({"captured": len(current["messages"]), "added": len(current["messages"])-count,
                      "missing": len(current["coverage"]["missing_ordinals"])}))


def build_history(data, source, project_id, baseline=None, source_sha256=None, conversation_id=None):
    if not project_id.strip(): raise ExtractionError("A confirmed project identifier is required")
    if isinstance(data, list):
        matches = [c for c in data if isinstance(c, dict) and (c.get("id") == conversation_id or c.get("conversation_id") == conversation_id)] if conversation_id else []
        if len(matches) != 1: raise ExtractionError("Multi-conversation export requires an exact --conversation-id")
        data = matches[0]
    if not isinstance(data, dict): raise ExtractionError("Unsupported source format")
    if baseline is not None and (not isinstance(baseline, dict) or not baseline.get("messages")):
        raise ExtractionError("Expected a nonempty normalized control archive")
    if data.get("project_id") and data["project_id"] != project_id:
        raise ExtractionError("Source archive belongs to a different confirmed project")
    if baseline and baseline.get("project_id") != project_id:
        raise ExtractionError("Control archive belongs to a different or unconfirmed project")
    losses, messages, attachments = [], [], []
    unselected = data.get("unselected_source_nodes") or {}
    if not isinstance(unselected, dict): raise ExtractionError("Invalid inherited branch records")
    upstream = {k: data[k] for k in ("source_completeness", "extraction_completeness", "status", "limitations") if k in data}
    normalized = "linear_conversation" not in data and "mapping" not in data
    browser_loss = False
    if normalized and data.get("source_kind") == RENDERED:
        coverage = data.get("coverage", {})
        if isinstance(coverage.get("inventory"), list) and all(
                isinstance(item, dict) and "view_key" in item for item in coverage["inventory"]):
            captured = capture_rows(data)
            browser_loss = len(captured) < len(coverage["inventory"])
        else:
            browser_loss = bool(coverage.get("missing_ordinals")) or (coverage.get("expected") or 0) > len(data["messages"])
            for row in data["messages"]:
                rendered = (row.get("raw_message") or {}).get("rendered") or {}
                if rendered.get("partial") or rendered.get("placeholder"):
                    browser_loss = True
        if browser_loss:
            losses.append("Published browser positions missing from capture")
    if not normalized:
        nodes, losses = ordered_nodes(data)
        selected_ids = {n.get("id") for n in nodes}
        unselected = {k: v for k, v in (data.get("mapping") or {}).items() if k not in selected_ids}
        for position, node in enumerate(nodes):
            message = node.get("message")
            if message is None: continue
            if not isinstance(message, dict): raise ExtractionError("Invalid source message")
            messages.append({"index": len(messages), "source_index": position, "id": message.get("id"),
                             "node_id": node.get("id"), "role": (message.get("author") or {}).get("role", message.get("role")),
                             "text": message_text(message), "raw_message": message})
    elif isinstance(data.get("messages"), list):
        for position, message in enumerate(data["messages"]):
            if not isinstance(message, dict): raise ExtractionError("Invalid exported message")
            mid, role, text, *_ = record_fields(message)
            messages.append({"index": position, "source_index": message.get("source_index", message.get("source_linear_index", position)),
                             "id": mid, "node_id": message.get("node_id"), "role": role, "text": text,
                             "raw_message": message.get("raw_message") or message})
        losses.append("Normalized local export: completeness of its original extraction is unverified")
    else: raise ExtractionError("Unsupported export; provide structured JSON or supported public-page HTML")
    if not messages: raise ExtractionError("No messages extracted; no HISTORY created")
    if any(not isinstance(node, dict) or (node.get("message") is not None
           and not isinstance(node["message"], dict)) for node in unselected.values()):
        raise ExtractionError("Invalid unselected branch node")
    total_messages = len(messages) + sum(node.get("message") is not None for node in unselected.values())
    if total_messages > MAX_MESSAGES:
        raise ExtractionError("Too many messages across selected chain and additional branches")
    for node in unselected.values():
        if node.get("message") is not None:
            message_text(node["message"])
    attachments = attachment_summary(messages, unselected, data.get("inaccessible_attachments"))
    ids = [m["id"] for m in messages if m["id"]]
    if len(ids) != len(set(ids)): raise ExtractionError("Duplicate message IDs; ambiguous source")
    missing = []
    comparison = None
    if baseline:
        # Compare original normalized rows before wrapping them for storage.
        records = messages if "mapping" in data or "linear_conversation" in data else data["messages"]
        structured, prior_structured = structured_origin(data), structured_origin(baseline)
        comparison = control_comparison(data, records, baseline, structured, prior_structured)
        if comparison["status"] == "CONFIRMED":
            missing = compare_records(records, unselected, baseline, comparison, structured, prior_structured)
    changed = (comparison or {}).get("changed_message_ids")
    limitations = list(data.get("limitations") or [])
    if comparison and comparison["status"] == "UNVERIFIED": limitations.append(comparison["reason"])
    if unselected: limitations.append("Additional accessible branch nodes are preserved separately without inventing cross-branch chronology")
    limitations += ["A public snapshot/export does not prove completeness of the original private conversation", "Alternative branches, UI rendering and private attachment bytes are not verified"]
    if attachments: limitations.append("Referenced attachments/media are unavailable in this archive")
    has_redactions = (any(redacted(m["raw_message"]) for m in messages)
                      or any(redacted(n["message"]) for n in unselected.values() if n.get("message")))
    if comparison and (comparison.get("unidentified_control_records") or comparison.get("unidentified_current_records")):
        limitations.append("Records without stable IDs could not be compared reliably")
    if comparison and comparison.get("limited_comparison_ids"):
        limitations.append("Some matching IDs lacked comparable fields. Only available evidence compared")
    if has_redactions: limitations.append("Published redacted messages are preserved as supplied; private content unavailable")
    source_partial = (upstream.get("source_completeness") or {}).get("status") == "PARTIAL" or upstream.get("status") == "PARTIAL"
    extraction_partial = (upstream.get("extraction_completeness") or {}).get("status") == "PARTIAL"
    source_status = "PARTIAL" if missing or changed or attachments or has_redactions or source_partial or extraction_partial or browser_loss else "UNVERIFIED"
    concrete_losses = [x for x in losses if not x.startswith("Normalized local export")]
    if extraction_partial: losses.append("Upstream extraction remains PARTIAL: " + str(upstream["extraction_completeness"].get("reason", "Known upstream loss")))
    extraction_status = "PARTIAL" if concrete_losses or extraction_partial else ("UNVERIFIED" if losses else "COMPLETE")
    source_reasons = ["Original private conversation completeness is not independently attested"]
    if browser_loss: source_reasons.append("Some published browser positions are unavailable")
    if attachments: source_reasons.append("Some referenced attachment contents are unavailable")
    if changed: source_reasons.append("Substantive message variants from the confirmed control are absent under matching IDs")
    if has_redactions: source_reasons.append("Redacted source content is unavailable")
    if missing: source_reasons.append("Confirmed same-lineage control contains messages absent from this source")
    if source_partial or extraction_partial: source_reasons.append("Known upstream loss/completeness limitations are retained")
    if comparison and comparison["status"] == "UNVERIFIED": source_reasons.append(comparison["reason"])
    method = "Public page data or user-provided local export; no JavaScript execution/private API"
    if normalized and data.get("source_kind") == RENDERED:
        method = "Rendered shared conversation captured through supported browser capabilities"
    return {"schema_version": VERSION, "project_id": project_id, "source": {"location": source, "sha256": source_sha256, "conversation_id": data.get("conversation_id", data.get("id")), "title": data.get("title")}, "extracted_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "provenance": {"extractor_version": EXTRACTOR_VERSION, "method": method, "source_metadata": {k: v for k, v in data.items() if k not in ("mapping", "linear_conversation", "messages", "unselected_source_nodes", "inaccessible_attachments")}}, "upstream_completeness": upstream, "unselected_source_nodes": unselected, "source_completeness": {"status": source_status, "scope": "Original conversation versus supplied snapshot", "reason": "; ".join(source_reasons), "missing_control_message_ids": missing, "control_comparison": comparison, "control_provenance": {"project_id": baseline.get("project_id"), "source": baseline.get("source"), "extracted_at_utc": baseline.get("extracted_at_utc")} if baseline else None}, "extraction_completeness": {"status": extraction_status, "scope": "Selected ordered records and separately preserved accessible branch nodes; excludes inaccessible media bytes", "reason": "; ".join(losses) if losses else "Available structured messages extracted without detected gaps; some attachment contents may be unavailable; original private conversation completeness is not confirmed"}, "status": "PARTIAL" if source_status == "PARTIAL" or extraction_status == "PARTIAL" else "UNVERIFIED", "limitations": list(dict.fromkeys(limitations + losses)), "inaccessible_attachments": attachments, "messages": messages}

def write_snapshot(destination, history):
    encoded = json.dumps(history, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if len(encoded.encode("utf-8")) > MAX_BYTES:
        raise ExtractionError("Archive exceeds 64 MiB; no oversized snapshot written")
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    with (destination / "HISTORY.json").open("x", encoding="utf-8", newline="\n") as handle: handle.write(encoded)

MAX_WINDOW_CHARS = 65536


def message_window(history, start, count, scope="selected"):
    if start < 0 or count < 1 or count > 1000:
        raise ExtractionError("Use a nonnegative start and count 1..1000")
    if scope == "selected":
        return history["messages"][start:start+count]
    nodes = history.get("unselected_source_nodes", {})
    return [{"node_id": key, "node": node}
            for key, node in islice(nodes.items(), start, start + count)]


# Only the display copy is filtered. Match decoded values before JSON escaping
# and pagination so an offset cannot expose part of a protected literal.
DISPLAY_MARKERS = re.compile(
    r"(?:MOCK_ONLY_|SYNTHETIC_PRIVATE_)[A-Za-z0-9_-]+|"
    r"(?:ghp_|github_pat_|sk-proj-)[A-Za-z0-9_-]{16,}"
)
PRIVATE_FIELD = re.compile(r"(?:password|passwd|secret|token|api[_-]?key|authorization|private[_-]?key)$", re.I)


def display_filter(literals=()):
    if not isinstance(literals, (list, tuple)) or any(not isinstance(s, str) or not s for s in literals):
        raise ExtractionError("Expected a private JSON list of nonempty strings")
    terms = set(literals)

    def matches(value, term):
        start = value.find(term)
        while start >= 0:
            yield start, start + len(term)
            start = value.find(term, start + 1)

    def filtered(value):
        if isinstance(value, str):
            if not terms:
                return DISPLAY_MARKERS.sub("[withheld]", value)
            # Merge overlaps on the original text so one replacement cannot
            # break another match and expose the remainder of a protected value.
            markers = (match.span() for match in DISPLAY_MARKERS.finditer(value))
            pieces, end = [], 0
            for start, stop in merge(markers, *(matches(value, term) for term in terms)):
                if start >= end:
                    pieces.extend((value[end:start], "[withheld]"))
                end = max(end, stop)
            return "".join(pieces) + value[end:]
        if isinstance(value, list):
            return [filtered(item) for item in value]
        if isinstance(value, dict):
            result = {}
            for key, item in value.items():
                label = filtered(key)
                if label in result:
                    raise ExtractionError("Filtered fields collide. Use a permitted sanitized source")
                result[label] = "[withheld]" if PRIVATE_FIELD.search(key) else filtered(item)
            return result
        return value

    return filtered


def read_window(history, args):
    terms = ()
    if args.redact_file:
        with Path(args.redact_file).open("rb") as handle:
            raw = handle.read(65537)
        if len(raw) > 65536:
            raise ExtractionError("Private exclusion list exceeds 64 KiB")
        terms = json.loads(raw)
        if not terms:
            raise ExtractionError("Empty private exclusion list")
    filtered = display_filter(terms)
    def display(rows):
        if getattr(args, "text_only", False):
            if args.scope != "selected":
                raise ExtractionError("Text-only reading requires the selected path")
            rows = [{key: row.get(key) for key in ("index", "role", "text")} for row in rows]
        return filtered(rows)

    if args.offset is not None:
        if args.offset < 0 or not 1 <= args.chars <= MAX_WINDOW_CHARS:
            raise ExtractionError("Use a nonnegative offset and chars 1..65536")
        if args.count not in (None, 1):
            raise ExtractionError("Fragment mode reads one record")
        record = message_window(history, args.start, 1, args.scope)
        if not record:
            raise ExtractionError("Record outside requested scope")
        serialized = json.dumps(display(record)[0], ensure_ascii=False, allow_nan=False)
        if args.offset >= len(serialized):
            raise ExtractionError("Offset beyond record")
        end = args.offset + args.chars
        return json.dumps({"scope": args.scope, "start": args.start, "offset": args.offset,
                           "fragment": serialized[args.offset:end],
                           "next_offset": end if end < len(serialized) else None},
                          ensure_ascii=False)
    if args.chars != MAX_WINDOW_CHARS:
        raise ExtractionError("Use --offset 0 to start reading fragments")
    rows = message_window(history, args.start, 20 if args.count is None else args.count, args.scope)
    result = json.dumps(display(rows), ensure_ascii=False, allow_nan=False)
    if len(result) > MAX_WINDOW_CHARS:
        raise ExtractionError("Window too large. Reduce --count or read one record with --offset 0")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    extract = sub.add_parser("extract")
    extract.add_argument("--source", required=True); extract.add_argument("--project-id", required=True)
    extract.add_argument("--output", required=True); extract.add_argument("--conversation-id"); extract.add_argument("--control-history")
    resume = sub.add_parser("resume", help="Combine verified local browser checkpoints into a new private JSON source")
    resume.add_argument("--source", required=True)
    resume.add_argument("--batch", action="append", required=True)
    resume.add_argument("--output", required=True)
    read = sub.add_parser("read")
    read.add_argument("history"); read.add_argument("--start", type=int, default=0); read.add_argument("--count", type=int)
    read.add_argument("--scope", choices=("selected", "branches"), default="selected")
    read.add_argument("--offset", type=int)
    read.add_argument("--text-only", action="store_true", help="Selected roles and full filtered texts without raw metadata")
    read.add_argument("--chars", type=int, default=MAX_WINDOW_CHARS)
    read.add_argument("--redact-file", help="Private JSON list of exact literals to withhold from display")
    args = parser.parse_args(argv)
    try:
        if args.command == "resume":
            resume_local(args)
            return 0
        if args.command == "read":
            path = Path(args.history)
            if path.stat().st_size > MAX_BYTES: raise ExtractionError("History exceeds bounded reader size")
            history = json.loads(path.read_text(encoding="utf-8"))
            print(read_window(history, args))
            return 0
        data, sha = load_source(args.source)
        baseline = None
        if args.control_history:
            path = Path(args.control_history)
            if path.stat().st_size > MAX_BYTES: raise ExtractionError("Control history exceeds bounded reader size")
            baseline = json.loads(path.read_text(encoding="utf-8"))
        history = build_history(data, args.source, args.project_id, baseline, sha, args.conversation_id)
        write_snapshot(args.output, history)
        branches = history["unselected_source_nodes"]
        # Keep raw source locations, titles, IDs and inherited reasons in the private archive.
        print(json.dumps({"status": history["status"], "messages": len(history["messages"]),
                          "branch_nodes": len(branches),
                          "branch_messages": sum(n.get("message") is not None for n in branches.values()),
                          "unavailable_media": len(history["inaccessible_attachments"]),
                          "source_completeness": {"status": history["source_completeness"]["status"]},
                          "extraction_completeness": {"status": history["extraction_completeness"]["status"]}}))
        return 0
    except (ValueError, OSError, KeyError, TypeError, AttributeError, RecursionError, OverflowError) as error:
        # External errors may include a private path, URL or input fragment.
        reason = str(error) if isinstance(error, ExtractionError) else "Source, output or format unavailable"
        print("BLOCKED: " + reason + ". Use an available user-provided local JSON export if appropriate.", file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
