# Transitions — two levels

## Clip → clip (inside a scene): continuity, kept simple
- The next clip starts exactly where the previous one ended: entry contract = previous exit (same objects,
  positions, colours). Never re-draw, fade out and fade back in an object that continues.
- Between clips use only simple moves: keep, move or scale to make room, Transform/ReplacementTransform into the
  next form, FadeOut (0.4–0.6 s) what the narration has left behind. No wipes, flourishes or camera tricks.
- The narration just continues; no "now let's move on".
- `transition_out` (each clip's plan.json field, applied by ffmpeg at assembly) is `cut` by default and whenever
  the next clip continues the same objects. Use `fade` (through the background) or `crossfade` only where the
  layout or idea changes, at most 0.3 s: it then covers only the silent lead-in and hold, never the voice. The
  last clip of a scene is a cut; the template's scene transition takes over there.

## Scene → scene: meaningful, explained
- Spoken — `bridge_in` of the next scene in `script.json`, 1–3 sentences: (1) what was just covered, in one plain
  sentence; (2) what comes next; (3) why it matters for the video's question or objectives.
  Example: "So gravity bends the path into an ellipse. Next: how fast the planet moves along it — that speed is
  what Kepler's second law describes."
- Visual — the previous scene's last clip fades everything out to an empty frame. The next scene's first clip is a
  BRIDGE (pattern BRIDGE, `self.bridge(covered, upcoming)`; `transition_in` in its plan): a card showing what was
  just explored → what comes now, timed to the spoken bridge, then cleared before the new topic starts. Name the
  topics as `script.json` titles them; the card may carry one small recap object of the previous scene beside
  the covered topic (same colour role).
- The first scene is the index scene and has no bridge: it opens with the hook and the route ahead; s02's bridge
  turns from that overview to the first topic. The last scene closes the loop with the
  objectives; nothing bridges out of it.
