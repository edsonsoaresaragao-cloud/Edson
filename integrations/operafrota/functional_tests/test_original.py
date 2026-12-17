"""Run the supplied regression tests without colliding with the portal's tests/ directory."""

import importlib.util
from pathlib import Path


def original_module(name, filename):
    path = Path(__file__).resolve().parents[1] / "project" / filename
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CoreTests = original_module("operafrota_original_core", "tests.py").CoreTests
V6Tests = original_module("operafrota_original_v6", "test_v6.py").V6Tests
