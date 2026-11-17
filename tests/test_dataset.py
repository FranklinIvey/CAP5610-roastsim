import json

import numpy as np
import pytest

from roastsim.dataset import generate
from roastsim.dataset import ROAST_TIME


def test_generate_small_dataset(tmp_path):
    s = generate(6, tmp_path, seed=3, workers=2)
    assert s["n_valid"] == 6
    recs = [json.loads(line) for line in (tmp_path / "roasts.jsonl").read_text().splitlines()]
    d = np.load(tmp_path / "curves.npz")
    assert d["bt"].shape[0] == len(recs) == 6
    for i, r in enumerate(recs):
        assert r["index"] == i and 0 <= r["outcomes"]["roast_degree"] <= 1
        assert ROAST_TIME[0] <= r["events"]["drop"] <= ROAST_TIME[1]
        n = d["length"][i]
        assert np.all(np.isfinite(d["bt"][i, :n])) and np.all(d["bt"][i, n:] == 0)
        tg = r["targets"]
        assert 0.05 < tg["roast_loss"] < 0.25 and tg["development_time"] >= 0
        assert d["target_roast_degree"][i] == np.float32(tg["roast_degree"])
        et = d["et1"][i, :n]  # commanded 185-290 °C, read through a lagged, offset probe
        assert et.min() >= 185 - 3.5 and et.max() <= 290 + 3.5
        et2 = d["et2"][i, :n]  # exhaust: dips below the inlet at charge, never above it (+ offsets)
        assert et2.min() < et.min() and np.all(et2 <= et + 7)


def test_balanced_quotas(tmp_path):
    s = generate(20, tmp_path, seed=4, workers=2, balanced=True)
    assert s["roast_degree_hist"] == [2] * 10 and s["n_valid"] == 20


def test_worker_seed_blocks_never_overlap():
    from roastsim.dataset import WORKER_BLOCK, worker_starts
    blocks = [(s, s + WORKER_BLOCK) for seed in range(4) for s in worker_starts(seed, 64)]
    blocks.sort()
    assert all(a_end <= b_start for (_, a_end), (b_start, _) in zip(blocks, blocks[1:]))


def test_archetype_coffees_are_labelled_and_in_bounds(tmp_path):
    from roastsim import coffees
    generate(6, tmp_path, seed=5, workers=2)
    recs = [json.loads(line) for line in (tmp_path / "roasts.jsonl").read_text().splitlines()]
    assert all(r["coffee"] in coffees.BY_NAME for r in recs)
    for r in recs:
        assert coffees.BOUNDS["density"][0] <= r["bean"]["density"] <= coffees.BOUNDS["density"][1]
        assert r["physics"]["first_crack_L"] is not None and r["physics"]["crack_heat"] >= 0


def test_independent_coffee_mode(tmp_path):
    s = generate(4, tmp_path, seed=5, workers=2, coffee="independent")
    recs = [json.loads(line) for line in (tmp_path / "roasts.jsonl").read_text().splitlines()]
    assert s["coffee"] == "independent" and all(r["coffee"] == "independent" for r in recs)


def test_archetype_draws_follow_their_means():
    from roastsim import coffees
    rng = np.random.default_rng(0)
    for a in (coffees.BY_NAME["robusta"], coffees.BY_NAME["decaf_swiss_water"]):
        cs = [coffees.sample_coffee(rng, a) for _ in range(2000)]
        assert np.median([c.color_scale for c in cs]) == pytest.approx(a.color_scale, rel=0.05)
        assert np.mean([c.moisture_wb for c in cs]) == pytest.approx(a.moisture, abs=0.1)
        m = np.array([[c.moisture_wb, c.density] for c in cs])
        assert 0.4 < np.corrcoef(m.T)[0, 1] < 0.6


def test_stored_ror_starts_at_zero_not_nan(tmp_path):
    generate(2, tmp_path, seed=6, workers=2)
    d = np.load(tmp_path / "curves.npz")
    for i in range(2):
        n = d["length"][i]
        assert np.all(np.isfinite(d["ror"][i, :n])) and np.all(d["ror"][i, :14] == 0)
    assert all(np.isfinite(d[k]).all() for k in ("bt", "et1", "et2", "ror"))


def test_crack_heat_belongs_to_the_coffee():
    from roastsim import blocks, coffees
    rng = np.random.default_rng(1)
    h = np.array([coffees.sample_coffee(rng).crack_heat for _ in range(4000)])
    lo, hi = blocks.CRACK_HEAT_RANGE
    assert h.min() >= lo and h.max() <= hi
    assert np.mean(h) == pytest.approx((lo + hi) / 2, abs=0.4)


def test_one_roast_can_force_the_family():
    from roastsim import Method
    from roastsim.dataset import ROAST_TIME, one_roast
    m = Method(max_time=ROAST_TIME[1] + 30)
    rec, _, _ = one_roast(7, m, family="crash")
    assert rec["family"] == "crash"
    with pytest.raises(ValueError):
        one_roast(7, m, family="not_a_family")
