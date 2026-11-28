"""Rerunning the macro level experiment's selection step from committed outputs must reproduce the stored
choice and gate (Codex review on PR 3: the baseline must be the pre-macro model, not the adjusted hybrid)."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "experiments" / "macro_level" / "run.py"
STORED = ROOT / "outputs" / "experiments" / "macro_level" / "summary.json"


@pytest.fixture(scope="module")
def rerun():
    spec = importlib.util.spec_from_file_location("macro_level_run", RUN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    summary, _ = mod.compute()
    return mod, summary


def test_baseline_is_pre_macro(rerun):
    mod, _ = rerun
    assert (mod.bt.hybrid == mod.bt.hybrid_pre_macro).all()
    assert (mod.bt.p10 == mod.bt.p10_pre_macro).all() and (mod.bt.q90 == mod.bt.q90_pre_macro).all()


def test_rerun_reproduces_choice_and_gate(rerun):
    _, s = rerun
    st = json.loads(STORED.read_text())
    assert s["baseline"]["reproduced_to_4dp"]
    c = s["chosen"]
    assert (c["indicator"], c["form"], c["lag"], c["level"], c["w"]) == ("Industrial_Util_Rate_Pct", "yoy", 2, "family", 0.5)
    assert c["variant"] == st["chosen"]["variant"]
    for k, v in st["gate_confirmation"].items():
        if k == "overall_pass":
            assert s["gate_confirmation"][k] is v is True
            continue
        for f, x in v.items():
            got = s["gate_confirmation"][k][f]
            assert got == x if isinstance(x, bool) else got == pytest.approx(x, abs=1e-9), (k, f)
