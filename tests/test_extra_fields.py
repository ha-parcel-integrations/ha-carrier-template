"""Tests for the published and withheld fields of ``extra``."""

import logging
from pathlib import Path
import re

from custom_components.example_carrier.extra_fields import (
    _CONTAINERS,
    EXTRA_FIELDS,
    WITHHELD_FIELDS,
    build_extra,
    warn_unknown_fields,
)
from custom_components.example_carrier.parcels import normalize_parcel

from .payloads import active_sample, delivered_sample, pickup_sample

_DOC = Path(__file__).parent.parent / "docs" / "api-fields.md"


def test_extra_holds_only_published_fields():
    raw = active_sample()
    raw["brandNew"] = "x"
    parcel = normalize_parcel(raw)
    assert "raw" not in parcel
    assert parcel["extra"] == {"service_type": "HOME"}


def test_extra_leaves_out_empty_fields_but_keeps_false():
    assert build_extra({"serviceType": None}) == {}
    assert build_extra({"serviceType": False}) == {"service_type": False}


def test_extra_of_a_never_scanned_parcel_is_empty():
    assert build_extra({"trackingNumber": "X"}) == {}


def test_known_payloads_log_nothing(caplog):
    for sample in (active_sample(), delivered_sample(), pickup_sample()):
        warn_unknown_fields(sample)
    assert not caplog.records


def test_unknown_fields_are_logged_once_by_name_only(caplog):
    raw = active_sample()
    raw["doorCode"] = "secret-1"
    for item in raw["events"]:
        item["depot"] = "secret-2"

    warn_unknown_fields(raw)
    warn_unknown_fields(raw)

    assert len(caplog.records) == 1
    assert caplog.records[0].levelno == logging.WARNING
    assert "doorCode, events.depot" in caplog.text
    assert "secret" not in caplog.text


def test_the_document_matches_the_module():
    text = _DOC.read_text("utf-8")
    rows = re.findall(
        r"^\| `([^`]+)` \| ([^|]+) \| (?:`([^`]+)`|–) \|", text, re.MULTILINE
    )
    assert len(rows) == len({field for field, _, _ in rows})
    assert {field: name for field, _, name in rows if name} == EXTRA_FIELDS
    assert {field for field, _, name in rows if not name} == WITHHELD_FIELDS
    # What we publish has a type someone can build on.
    assert not [field for field, kind, name in rows if name and kind == "not confirmed"]
    # Every object listed field by field has its own section, holding its fields.
    top, *sections = re.split(r"^## `([^`]+)`$", text, flags=re.MULTILINE)
    assert set(sections[::2]) == _CONTAINERS
    assert not re.search(r"^\| `[^`]+\.", top, re.MULTILINE)
    for name, body in zip(sections[::2], sections[1::2], strict=True):
        fields = re.findall(r"^\| `([^`]+)`", body, re.MULTILINE)
        assert fields
        assert all(field.startswith(f"{name}.") for field in fields)
