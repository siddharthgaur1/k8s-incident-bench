import json
import re

import pytest

from incident_bench.faults import CATALOGUE
from incident_bench.kube import MANIFEST
from incident_bench.taxonomy import FAULT_TYPES, NO_FAULT

ALL = [(name, i, f) for name, vs in CATALOGUE.items() for i, f in enumerate(vs)]
GIVEAWAYS = re.compile(
    r"(?<!de)fault|inject|chaos|bench|broken|\bbad|wrong|incident|trial|experiment|sabotage"
    r"|deny|block(?!OwnerDeletion)", re.I)


def test_catalogue_covers_the_taxonomy():
    assert set(CATALOGUE) == set(FAULT_TYPES)
    assert all(f.type == name for name, _, f in ALL)


@pytest.mark.parametrize("name,i,fault", ALL, ids=[f"{n}-{i}" for n, i, _ in ALL])
def test_injected_values_do_not_name_the_fault(name, i, fault):
    for step in fault.inject:
        text = " ".join(step)
        assert not GIVEAWAYS.search(text)
        assert name not in text


def test_manifest_has_no_giveaways():
    assert not GIVEAWAYS.search(MANIFEST.read_text())


def test_ground_truth_is_what_was_touched():
    for _, _, f in ALL:
        if f.type != NO_FAULT:
            assert f.resource.lower() in [t.lower() for t in f.touched]


def test_patches_are_valid_json():
    for _, _, f in ALL:
        for step in f.inject:
            if step[0] == "patch":
                json.loads(step[-1])


def test_controls_exist_and_include_harmless_changes():
    assert any(not f.inject for f in CATALOGUE[NO_FAULT])
    assert any(f.inject for f in CATALOGUE[NO_FAULT])
