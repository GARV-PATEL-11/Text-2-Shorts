from app.narration import case_pairs, phrase_times, speakable, speakable_ssml, ssml_problems, ssml_words, to_plain


def test_symbols_units_abbreviations_and_case():
    texts = ["The Sun's mass `M` pulls the planet's mass `m`.", "Here `a` and `b` meet `c`."]
    pairs = case_pairs(texts)
    assert pairs == {"m"}
    assert speakable(texts[0], pairs) == "The Sun's mass capital em pulls the planet's mass small em."
    assert speakable(texts[1], pairs) == "Here ay and bee meet see."
    assert (
        speakable("Earth is 1 AU away, e.g. 150 km/h or 9.8 m/s².")
        == "Earth is 1 astronomical units away, for example 150 kilometers per hour or 9.8 meters per second squared."
    )
    assert speakable("`r_1` + `θ` ≈ 3.14 and 5 - 2 = 3") == "ar 1 plus theta approximately 3.14 and 5 minus 2 equals 3"
    assert speakable("at 90° and 50%") == "at 90 degrees and 50 percent"


def test_a_range_is_read_as_to_and_a_real_minus_as_minus():
    assert speakable("it takes 10-20 seconds, or 3–5 orbits") == "it takes 10 to 20 seconds, or 3 to 5 orbits"
    assert speakable("so 7 − 4 = 3 and 9 - 1 = 8") == "so 7 minus 4 equals 3 and 9 minus 1 equals 8"


def test_planned_ssml_is_checked_and_made_speakable():
    planned = '<speak>Look at `c` &amp; more. <break time="700ms"/> <emphasis>Now</emphasis> [pause] done.</speak>'
    assert ssml_problems(planned) == []
    assert ssml_words(planned) == ["Look", "at", "`c`", "&", "more.", "Now", "[pause]", "done."]
    assert speakable_ssml(planned) == (
        '<speak>Look at see &amp; more. <break time="700ms"/> '
        '<emphasis>Now</emphasis> <break time="600ms"/> done.</speak>'
    )
    assert any("well-formed" in problem for problem in ssml_problems("<speak>Look <break></speak>"))
    assert any("audio" in problem for problem in ssml_problems('<speak><audio src="x"/>Hi</speak>'))
    assert any("<speak>" in problem for problem in ssml_problems("<p>Hi</p>"))
    assert to_plain('<speak>Look at this. <break time="600ms"/> Now see &amp; more.</speak>') == (
        "Look at this. … Now see & more."
    )


def test_phrase_times_follow_word_marks_in_order():
    marks = [
        (word, i * 0.4)
        for i, word in enumerate(["the", "legs", "are", "ay", "and", "bee", "the", "long", "side", "is", "see"])
    ]
    beats = ['"the legs" → legs glow', '"`a` and `b`" → labels', '"the long side" → c pulses', '"missing" → x']
    assert phrase_times(marks, beats) == [0.0, 1.2, 2.4, None]


def test_phrase_times_see_through_polly_break_marks_and_split_tokens():
    """Polly reports each SSML <break> as a word mark and says "MP3" as two marks; a [pause] beat takes the break's time
    (Fourier run, 2026-12-01: 14 of 173 beats had no time)."""
    marks = [
        ("MP", 0.1), ("3", 0.4), ("files", 0.7), ("So", 1.0), ('<break time="200ms"/>', 1.2), ("that", 1.5),
        ("one", 1.7), ("wave", 1.9), ('<break time="600ms"/>', 2.3),
    ]  # fmt: skip
    beats = ['"MP3 files" → icon', '"So that one wave" → wave shrinks', '"[pause]" → hold']
    assert phrase_times(marks, beats) == [0.1, 1.0, 2.3]


def test_aws_session_takes_the_keys_from_the_environment_even_when_the_profile_cannot_load(monkeypatch, tmp_path):
    from app import narration

    # what the run's jail looks like inside Claude Code's sandbox: keys in the environment, AWS_PROFILE set, ~/.aws unreadable
    monkeypatch.setenv("AWS_PROFILE", "default")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "AKIDEXAMPLE")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "secret")
    monkeypatch.setenv("AWS_REGION", "eu-west-2")
    monkeypatch.setenv("AWS_CONFIG_FILE", str(tmp_path / "missing" / "config"))
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", str(tmp_path / "missing" / "credentials"))
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")  # the no-keys case must not wait on an EC2 lookup
    session = narration.aws_session()
    credentials = session.get_credentials()
    assert (credentials.access_key, credentials.secret_key) == ("AKIDEXAMPLE", "secret")
    assert session.client("polly").meta.region_name == "eu-west-2"

    monkeypatch.delenv("AWS_ACCESS_KEY_ID")  # no keys in the environment: the normal chain (profile, SSO …) decides
    monkeypatch.delenv("AWS_PROFILE")
    assert narration.aws_session().get_credentials() is None


def test_polly_sends_ssml_falls_back_to_text_and_returns_word_marks(monkeypatch):
    import io
    import json

    from app import narration

    calls = []

    class Invalid(Exception):
        pass

    class FakePolly:
        exceptions = type("E", (), {"InvalidSsmlException": Invalid})

        def synthesize_speech(self, **request):
            calls.append(request)
            if request.get("TextType") == "ssml" and request["OutputFormat"] == "mp3":
                raise Invalid()  # e.g. an engine that rejects a tag → retry as plain text
            body = (
                b"mp3"
                if request["OutputFormat"] == "mp3"
                else "\n".join(
                    json.dumps({"type": "word", "time": time_ms, "value": word})
                    for time_ms, word in [(0, "Look"), (450, "here")]
                ).encode()
            )
            return {"AudioStream": io.BytesIO(body)}

    monkeypatch.setattr(narration, "aws_session", lambda: type("S", (), {"client": lambda self, name: FakePolly()})())
    ssml = '<speak>Look <emphasis>here</emphasis>. <break time="600ms"/> Done.</speak>'
    audio, marks = narration.create_polly_synthesizer("Matthew", "neural")(ssml)
    assert audio == b"mp3" and marks == [("Look", 0.0), ("here", 0.45)]
    assert calls[0]["Text"] == '<speak>Look <prosody volume="+2dB">here</prosody>. <break time="600ms"/> Done.</speak>'
    assert calls[1]["Text"] == "Look here. … Done."  # the engine rejected the SSML → plain text
    assert calls[2]["SpeechMarkTypes"] == ["word"] and calls[2]["TextType"] == "ssml"


def test_marked_ssml_for_google_timepoints():
    from app.narration import mark_words

    ssml, words = mark_words('<speak>Hi &amp; bye. <break time="600ms"/> <prosody rate="90%">See</prosody></speak>')
    assert words == ["Hi", "&", "bye.", "See"]
    assert ssml == (
        '<speak><mark name="0"/>Hi <mark name="1"/>&amp; <mark name="2"/>bye. <break time="600ms"/> '
        '<prosody rate="90%"><mark name="3"/>See</prosody></speak>'
    )


def test_google_maps_timepoints_to_words_and_falls_back_to_text(monkeypatch):
    from types import SimpleNamespace as Namespace

    from app import narration
    from google.api_core.exceptions import InvalidArgument
    from google.cloud import texttospeech_v1beta1 as gtts

    requests = []

    class FakeClient:
        def synthesize_speech(self, request):
            requests.append(request)
            if "ssml" in request["input"] and request["voice"]["name"].startswith("en-US-Chirp3"):
                raise InvalidArgument("SSML not supported")
            timepoints = (
                [Namespace(mark_name="0", time_seconds=0.0), Namespace(mark_name="2", time_seconds=0.7)]
                if "ssml" in request["input"]
                else []
            )
            return Namespace(audio_content=b"mp3", timepoints=timepoints)

    monkeypatch.setattr(gtts, "TextToSpeechClient", FakeClient)
    audio, marks = narration.create_google_synthesizer("en-US-Neural2-D")("<speak>Look at see</speak>")
    assert (audio, marks) == (b"mp3", [("Look", 0.0), ("see", 0.7)])
    assert requests[0]["voice"] == {"language_code": "en-US", "name": "en-US-Neural2-D"}
    assert narration.create_google_synthesizer("en-US-Chirp3-HD-Aoede")(
        '<speak>Hi <break time="600ms"/> there</speak>'
    ) == (b"mp3", None)
    assert requests[-1]["input"] == {"text": "Hi … there"}
    assert narration.create_speech_synthesizer(
        {"provider": "google", "voice": "en-US-Neural2-D"}
    ).__qualname__.startswith("create_google_synthesizer")


def test_polly_ssml_keeps_the_delivery_each_engine_can_speak():
    from app.narration import polly_ssml

    planned = (
        '<speak><s>So <emphasis level="strong">this</emphasis> is it.</s> '
        '<prosody rate="92%" pitch="-5%">A <emphasis>key</emphasis> idea.</prosody> '
        "<prosody pitch='+5%'>Up.</prosody> <emphasis level=\"reduced\">aside</emphasis></speak>"
    )
    # standard takes everything, and breathes between phrases
    assert polly_ssml(planned, "standard") == planned.replace("<speak>", "<speak><amazon:auto-breaths>").replace(
        "</speak>", "</amazon:auto-breaths></speak>"
    )
    # neural, long-form, generative: no <emphasis> or pitch (Polly rejects them): louder words, pitch dropped
    expected = (
        '<speak><s>So <prosody volume="+4dB">this</prosody> is it.</s> '
        '<prosody rate="92%">A <prosody volume="+2dB">key</prosody> idea.</prosody> '
        '<prosody volume="medium">Up.</prosody> <prosody volume="-3dB">aside</prosody></speak>'
    )
    for engine in ("neural", "long-form", "generative"):
        assert polly_ssml(planned, engine) == expected


def test_subtitle_words_are_the_spoken_words_on_the_clip_clock():
    from app.config import VOICE_LEAD_IN_SECONDS
    from app.workflow.production import subtitle_words

    marks = [("So", 0.1), ('<break time="200ms"/>', 0.3), ("that", 0.6)]  # Polly reports breaks as word marks
    assert subtitle_words(marks) == [
        ["So", round(0.1 + VOICE_LEAD_IN_SECONDS, 3)],
        ["that", round(0.6 + VOICE_LEAD_IN_SECONDS, 3)],
    ]
