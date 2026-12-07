# Video standards and explanation style (apply to every scene and clip)

VIDEO STANDARDS — identical for every scene and clip
Frame: 16:9, final 2560×1440, drafts 854×480 at 15 fps (Manim frame 14.22 × 8 units).
The look comes from the run's template (template.json, resolved by backend/templates/video_settings.py and written
into every TASK.md): background (set by the harness — never in clip code), colour roles (text · focus = current
highlight · given = known inputs · derived = results · warning · secondary · accent · outline · dim · surface, each a
hex colour), the font and the text sizes (title · heading · body · label · caption · math). Never hard-code another
colour, font or size. Each math symbol keeps ONE colour role for the whole video (SYMBOL COLORS).
Layout: references/layout-standards.md (zones, patterns and their budgets, margins, rules LG1-LG10): one title per
scene, every object in a named zone, placed with the helpers.
Timing: Write/Create 0.8–1.5 s · FadeIn/FadeOut 0.4–0.6 s · Transform 0.8–1.2 s · hold at least the minimum reading time (layout-standards.md).
Nothing moves during a [pause]: that is when the viewer looks.
Clip rhythm: the picture starts 0.3 s before the voice; the final frame holds ≥ 0.8 s after the voice ends.
Scenes: every scene starts on an empty frame and ends with its objects faded out (last beat of the last clip).
Transitions: simple and continuous between clips; between scenes the scene fades to empty and the next opens with a
BRIDGE card (explored → now) under its spoken bridge — see transitions.md.
Narration text: plain spoken English for a voice. Write math symbols in backticks (`a`, `M`, `v_1`, `θ`) so the voice
says their names; write [pause] where the viewer needs a moment to look (after a key result, before a new step);
write units and abbreviations as words when in doubt ("meters per second", "astronomical units"). If one letter is used
in both cases (M and m), say the difference in words the first time ("big `M`, the Sun's mass").

EXPLANATION STYLE — ELI5 / Feynman
- Start from something the viewer already knows (an everyday object or experience), then name the idea.
- One new idea per sentence; short sentences; every term gets a plain-words meaning where it first appears.
- Concrete before abstract: a picture or a worked number first, the general rule after.
- Show why it is true, not only that it is true: give the step the viewer would otherwise have to take on trust.
- After each key step, a one-line plain recap ("So: …").
- Talk to one curious person ("you"), warm and direct; no filler, no hype.
