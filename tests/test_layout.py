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
