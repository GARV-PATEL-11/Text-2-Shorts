"""The layout standard (video_settings.layout): one source of where things go, for every template combination."""

import itertools

from templates import video_settings as vs

ZONE_PAIRS_APART = [("TITLE", "MAIN"), ("MAIN", "CAPTION"), ("LEFT", "RIGHT"), ("MAIN_NARROW", "SIDE")]


def look_with(**chosen):
    template = vs.starter("obsidian")
    template["elements"].update(chosen)
    return vs.resolve(template)


def apart(a, b):
    """Boxes [x0, y0, x1, y1] that do not overlap (touching edges allowed)."""
    return a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]


def test_every_zone_stays_in_the_safe_area_below_the_mark_and_clear_of_subtitles():
    lib = vs.library()
    names = lambda element: list(lib[element]["variants"])
    for position, margin, style, border, subtitles in itertools.product(
        names("caption_position"), names("margin"), names("subtitle_style"), names("border_style"), names("subtitles")
    ):
        look = look_with(caption_position=position, margin=margin, subtitle_style=style, border_style=border,
                         subtitles=subtitles)  # fmt: skip
        plan, case = vs.layout(look), (position, margin, style, border, subtitles)
        safe, band = plan["safe"], plan["subtitle_band"]
        assert plan["inset"] >= look["border_style"].get("inset", 0) + 0.1 - 1e-9, case  # never on a drawn border
        assert safe["y_max"] <= plan["brand_band_y"], case  # the title zone sat at y 3.2 above the mark's band (3.0)
        if band and band[0] < 0:
            assert safe["y_min"] >= band[1], case
        elif band:
            assert safe["y_max"] <= band[0], case
        for name, box in plan["zones"].items():
            assert safe["x_min"] <= box[0] < box[2] <= safe["x_max"], (case, name)
            assert safe["y_min"] <= box[1] < box[3] <= safe["y_max"], (case, name)
        for first, second in ZONE_PAIRS_APART:
            assert apart(plan["zones"][first], plan["zones"][second]), (case, first, second)
        main = plan["zones"]["MAIN"]
        assert main[3] - main[1] >= 2.0, (case, "too little room for content")


def test_type_sizes_and_line_limits_follow_the_typography():
    lib = vs.library()
    for typography in lib["typography"]["variants"]:
        plan = vs.layout(look_with(typography=typography))
        sizes = plan["type"]["sizes"]
        assert plan["type"]["min_size"] == min(sizes["label"], sizes["caption"])
        assert plan["type"]["max_chars"]["MAIN"]["body"] > plan["type"]["max_chars"]["SIDE"]["body"] > 10


def test_a_template_saved_before_the_margin_element_still_resolves_with_the_standard_margin():
    template = vs.starter("obsidian")
    template["elements"].pop("margin", None)
    assert vs.problems(template) == []
    assert vs.resolve(template)["margin"]["id"] == "standard"


def test_the_minimum_reading_time_grows_with_content_and_never_drops_below_the_floor():
    assert vs.min_hold("text", 1) == vs.READING["floor"]
    assert vs.min_hold("text", 12) == 4.0  # 12 words at 3 words a second
    assert vs.min_hold("formula", 20) > vs.min_hold("formula", 5)


def test_the_brief_gives_the_whole_safe_area_and_the_zones():
    brief = vs.brief(vs.starter("obsidian"))
    plan = vs.layout(vs.resolve(vs.starter("obsidian")))
    assert f"y {plan['safe']['y_min']} to {plan['safe']['y_max']}" in brief  # the bottom edge was missing (F49)
    assert all(f"{name} {box}" in brief for name, box in plan["zones"].items())


# ── the helpers scene code uses (look_renderer, exposed by the scene harness as self.zone, self.place, …) ──────
def drawn_look(**chosen):
    from templates import look_renderer

    look_renderer.register_fonts()
    template = vs.starter("obsidian")
    template["elements"].update({"subtitles": "on", **chosen})
    return vs.drawing(template)


def inside(mobject, box, slack=1e-3):
    return (box[0] - slack <= mobject.get_left()[0] and mobject.get_right()[0] <= box[2] + slack
            and box[1] - slack <= mobject.get_bottom()[1] and mobject.get_top()[1] <= box[3] + slack)  # fmt: skip


def test_every_helper_puts_its_result_inside_its_zone():
    from templates import look_renderer as lr

    look = drawn_look()
    zones = look["layout"]["zones"]
    assert inside(lr.title(look, "How the Fourier Transform Splits a Sound into Pure Tones"), zones["TITLE"])
    assert inside(lr.caption(look, "Each tall spike is a strong pure tone"), zones["CAPTION"])
    flow = lr.flow(look, ["Signal", "Multiply", "Add up", "Score", "Plot", "Spectrum"])
    assert inside(flow, zones["MAIN"]) and len(flow.nodes) == 6 and len(flow.arrows) == 5
    boxes = [(n.get_left()[0], n.get_bottom()[1], n.get_right()[0], n.get_top()[1]) for n in flow.nodes]
    assert all(apart(a, b) for i, a in enumerate(boxes) for b in boxes[i + 1:])  # no node on another
    axes, labels = lr.axes(look, "MAIN_NARROW", (0, 10, 1), (0, 1, 0.5), "frequency (Hz)", "strength")
    assert inside(lr.M.VGroup(axes, labels), zones["MAIN_NARROW"])
    derivation = lr.derivation(look, ["s(f) = \\int x(t) e^{-2\\pi i f t} dt", "s(3) = 1.0", "s(7) \\approx 0"])
    assert inside(derivation, zones["SIDE"])
    equals = [row[1].get_x() for row in derivation[0:1]] + [row[1].get_x() for row in derivation[1:] if len(row) == 3]
    assert max(equals) - min(equals) < 1e-3  # every '=' lines up
    assert inside(lr.bridge(look, "Adding waves", "Finding the frequencies"), zones["MAIN"])
    big = lr.M.Square(side_length=20)
    assert inside(lr.place(look, big, "LEFT"), zones["LEFT"])  # shrinks to fit


def test_helpers_refuse_what_the_patterns_do_not_allow():
    import pytest
    from templates import look_renderer as lr

    look = drawn_look()
    with pytest.raises(ValueError, match="at most 8"):
        lr.flow(look, [f"step {n}" for n in range(9)])
    with pytest.raises(ValueError, match="at most 4"):
        lr.derivation(look, ["a = b"] * 5)
    with pytest.raises(KeyError, match="unknown zone"):
        lr.zone(look, "TOP_STRIP")  # the old prompt-only names are gone


def test_scene_code_lays_out_with_the_harness_helpers_and_the_probe_finds_nothing(tmp_path):
    """End to end: a scene placing everything by zone renders through the harness and passes the layout probe."""
    import json
    import os
    import shutil
    import subprocess
    import sys
    from pathlib import Path

    backend = Path(__file__).resolve().parents[1] / "backend"
    runtime = Path(os.environ["TEXT_2_SHORTS_RUNTIME_TEMPLATE"])
    for name in ("look_renderer.py", "faraday-logo.svg"):  # what install_template copies there
        shutil.copy(backend / "templates" / name, runtime / name)
    scene = tmp_path / "s01"
    scene.mkdir()
    (scene / "scene_code.py").write_text(
        "from manim import *\n"
        "class Scene01(Scene):\n"
        "    def construct(self):\n"
        "        self._clip_1()\n"
        "    def _clip_1(self):\n"
        "        title = self.title('Why every sound is a pile of waves')\n"
        "        steps = self.flow(['Signal', 'Multiply', 'Add up', 'Score', 'Spectrum'])\n"
        "        note = self.caption('Each frequency gets one score')\n"
        "        self.play(Write(title))\n"
        "        self.play(LaggedStart(*[FadeIn(n) for n in steps.nodes], lag_ratio=0.3))\n"
        "        self.play(*[GrowArrow(a) for a in steps.arrows])\n"
        "        self.add(note)\n"
        "        self.wait(0.5)\n"
    )
    harness = backend / "tools" / "scene_harness.py"
    subprocess.run([sys.executable, str(harness), "compose", str(scene), "--scene-id", "s01"], check=True)
    look = drawn_look()
    result = subprocess.run(
        [sys.executable, str(backend / "tools" / "layout_probe.py"), "scene.py", "Scene01", "--json"],
        cwd=scene, capture_output=True, text=True, env={**os.environ, "TEXT_2_SHORTS_LOOK": json.dumps(look)},
    )  # fmt: skip
    report = json.loads(result.stdout)
    errors = [finding for finding in report["findings"] if finding["severity"] == "ERROR"]
    assert errors == [], errors


# ── the plan names each clip's layout, and the validator checks it against the standard ───────────────────────
def test_the_plan_validator_checks_each_clips_layout(tmp_path):
    from conftest import make_plan
    from schemas.plans import ScenePlan
    from test_workflow import approved_script_run

    from app.workflow import validation

    script = approved_script_run(tmp_path, 30, 30)
    plan = make_plan(script, 2, clip_count=2, exits=[["wave"], []])
    problems = lambda: [p for clip in ScenePlan.model_validate(plan).clips
                        for p in validation.clip_problems(tmp_path, ScenePlan.model_validate(plan), clip)]  # fmt: skip
    assert problems() == []
    plan["clips"][1]["layout"] = None
    assert any("layout missing" in p for p in problems())
    plan["clips"][1]["layout"] = {"pattern": "WIDE_SHOT", "zones": {}}
    assert any("unknown pattern" in p for p in problems())
    plan["clips"][1]["layout"] = {"pattern": "FOCUS", "zones": {"note": "SIDE_PANEL"}}
    assert any("SIDE_PANEL" in p for p in problems())  # an old prompt zone, or one the pattern doesn't use
    plan["clips"][1]["layout"] = {"pattern": "FOCUS", "zones": {"title": "TITLE", "wave": "MAIN"}}
    assert problems() == []  # the scene's title is held in TITLE through every clip
    plan["clips"][0]["layout"] = {"pattern": "FOCUS", "zones": {"wave": "MAIN"}}
    assert any("BRIDGE" in p for p in problems())  # from s02 the scene opens with its bridge
    plan["clips"][0]["layout"] = {"pattern": "BRIDGE", "zones": {"wave": "MAIN"}}
    plan["clips"][0]["transition_out"] = {"style": "fade", "seconds": 0.3}
    assert any("carries" in p for p in problems())  # 'wave' continues into clip 2: a fade would blink it


# ── the probe measures the standard; the static gate flags hand-made layout ────────────────────────────────────
def probe(tmp_path, body, look):
    import json
    import os
    import subprocess
    import sys
    from pathlib import Path

    (tmp_path / "scene.py").write_text(f"from manim import *\nclass Check(Scene):\n    def construct(self):\n{body}")
    tool = Path(__file__).resolve().parents[1] / "backend" / "tools" / "layout_probe.py"
    result = subprocess.run([sys.executable, str(tool), "scene.py", "Check", "--json"], cwd=tmp_path, capture_output=True,
                            text=True, env={**os.environ, "TEXT_2_SHORTS_LOOK": json.dumps(look)})  # fmt: skip
    return {finding["code"] for finding in json.loads(result.stdout)["findings"]}


def test_the_probe_fails_a_title_in_the_mark_band_and_finds_tiny_text_inside_groups(tmp_path):
    look = drawn_look()
    top = "        self.add(Text('Fourier', font_size=48).to_edge(UP, buff=0.5))\n        self.wait(0.5)\n"
    assert "IN_BRAND_BAND" in probe(tmp_path, top, look)  # TOP_STRIP/to_edge(UP) sat above y 3.0
    tiny = "        self.add(VGroup(Square(), Text('tiny', font_size=8)))\n        self.wait(0.5)\n"
    assert "TINY_TEXT" in probe(tmp_path, tiny, look)  # text inside a group was never checked
    fine = "        self.add(Text('Fourier', font_size=40))\n        self.wait(0.5)\n"
    assert not {"IN_BRAND_BAND", "OUT_OF_FRAME", "TINY_TEXT"} & probe(tmp_path, fine, look)


def test_the_static_gate_flags_hand_made_layout():
    from validate_manim_code import layout_lint

    code = "\n".join([
        'TPL_FOCUS = "#F2C14E"',  # allowed: the role constant (X6)
        "        title.to_edge(UP)",
        "        dot.move_to([3.5, 1.0, 0])",
        "        label = Text('x', font_size=24, color=YELLOW)",
        '        box.set_fill("#FF0000")',
        "        # to_edge(UP) in a comment is fine",
    ])  # fmt: skip
    found = {(finding["code"], finding["line"]) for finding in layout_lint(code)}
    assert found == {("FRAME_POSITION", 2), ("LITERAL_POSITION", 3), ("LITERAL_SIZE", 4), ("LITERAL_COLOR", 4),
                     ("LITERAL_COLOR", 5)}  # fmt: skip


def test_a_rebuild_is_told_what_the_last_checks_found(tmp_path):
    import json

    from app.workflow import scene_code

    checks = tmp_path / "checks.last"
    checks.mkdir()
    (checks / "probe.json").write_text(json.dumps({"ok": False, "findings": [
        {"severity": "ERROR", "code": "IN_BRAND_BAND", "t": 0.3}, {"severity": "WARN", "code": "TINY_TEXT", "t": 1.0}]}))  # fmt: skip
    (checks / "static.json").write_text(json.dumps({"ok": True, "findings": []}))
    summary = scene_code.last_findings(checks)
    assert "probe: ERROR IN_BRAND_BAND, WARN TINY_TEXT" == summary
    assert scene_code.last_findings(tmp_path / "none") == "none"


GOLDEN = '''from manim import *


class Scene01(Scene):
    def construct(self):
        for clip in (self._clip_1, self._clip_2, self._clip_3, self._clip_4, self._clip_5, self._clip_6, self._clip_7,
                     self._clip_8, self._clip_9):
            clip()
            self.play(*[FadeOut(m) for m in self.content() if m is not getattr(self, "_subtitle", None)], run_time=0.3)

    def _clip_1(self):  # TITLE_CARD
        self.add(self.title("How the Fourier Transform Works"),
                 self.place(self.text("Every sound is a pile of simple waves", "heading"), "MAIN"))
        self.wait(0.3)

    def _clip_2(self):  # BRIDGE
        self.add(self.bridge("Adding waves", "Finding the frequencies"))
        self.wait(0.3)

    def _clip_3(self):  # FOCUS
        wave = self.place(FunctionGraph(lambda x: np.sin(2 * x), x_range=[-6, 6]), "MAIN")
        self.add(wave, self.caption("One pure tone"))
        self.wait(0.3)

    def _clip_4(self):  # EXPLAIN
        wave = self.place(FunctionGraph(lambda x: np.sin(3 * x), x_range=[-6, 6]), "MAIN_NARROW")
        self.add(wave, self.derivation(["f = 3\\\\,\\\\text{Hz}", "T = 1/3\\\\,\\\\text{s}"], "SIDE"))
        self.wait(0.3)

    def _clip_5(self):  # COMPARE
        left = self.place(FunctionGraph(lambda x: np.sin(2 * x), x_range=[-3, 3]), "LEFT")
        right = self.place(FunctionGraph(lambda x: np.sin(5 * x), x_range=[-3, 3]), "RIGHT")
        self.add(left, right, self.label(left, "low"), self.label(right, "high"))
        self.wait(0.3)

    def _clip_6(self):  # FLOW
        steps = self.flow(["Signal", "Multiply", "Add up", "Score", "Plot"])
        self.add(steps)
        self.wait(0.3)

    def _clip_7(self):  # GRAPH
        axes, labels = self.axes("MAIN_NARROW", (0, 10, 1), (0, 1, 0.5), "frequency (Hz)", "strength")
        self.add(axes, labels, self.place(self.text("spike at 3 Hz", "label"), "SIDE"))
        self.wait(0.3)

    def _clip_8(self):  # DERIVATION
        self.add(self.derivation(["s(f) = \\\\int x(t) e^{-2\\\\pi i f t} dt", "s(3) = 1", "s(7) = 0"], "MAIN"))
        self.wait(0.3)

    def _clip_9(self):  # SUMMARY
        items = VGroup(*[self.text(t, "body") for t in ("Waves add", "Scores find them", "The spectrum shows them")])
        self.add(self.place(items.arrange(DOWN, aligned_edge=LEFT), "MAIN"))
        self.wait(0.3)
'''


def test_every_pattern_built_with_the_helpers_renders_with_no_probe_error(tmp_path):
    """Golden scene: one clip per layout pattern, through the harness, checked by the probe (with subtitles on)."""
    import json
    import os
    import shutil
    import subprocess
    import sys
    from pathlib import Path

    backend = Path(__file__).resolve().parents[1] / "backend"
    runtime = Path(os.environ["TEXT_2_SHORTS_RUNTIME_TEMPLATE"])
    for name in ("look_renderer.py", "faraday-logo.svg"):
        shutil.copy(backend / "templates" / name, runtime / name)
    scene = tmp_path / "s01"
    scene.mkdir()
    (scene / "scene_code.py").write_text(GOLDEN)
    subprocess.run([sys.executable, str(backend / "tools" / "scene_harness.py"), "compose", str(scene), "--scene-id",
                    "s01"], check=True)  # fmt: skip
    for typography in ("compact", "lecture_xl"):  # the smallest and the largest type scale
        look = drawn_look(typography=typography)
        result = subprocess.run(
            [sys.executable, str(backend / "tools" / "layout_probe.py"), "scene.py", "Scene01", "--json"],
            cwd=scene, capture_output=True, text=True, env={**os.environ, "TEXT_2_SHORTS_LOOK": json.dumps(look)},
        )  # fmt: skip
        report = json.loads(result.stdout)
        errors = [finding for finding in report["findings"] if finding["severity"] == "ERROR"]
        assert errors == [], (typography, errors)
