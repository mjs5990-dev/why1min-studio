from why1min import timeline as tl


def _lines():
    return [
        {"text": "첫 줄 **후킹**입니다.", "dur": 2.0, "pad": 0.2,
         "words": [{"t": 0.0, "d": 0.4, "w": "첫"}, {"t": 0.5, "d": 0.4, "w": "줄"},
                   {"t": 1.0, "d": 0.5, "w": "후킹입니다"}]},
        {"text": "둘째 줄, 원리를 **설명**합니다.", "dur": 2.5, "pad": 0.2,
         "words": [{"t": 0.0, "d": 0.4, "w": "둘째"}, {"t": 0.6, "d": 0.4, "w": "줄"},
                   {"t": 1.2, "d": 0.6, "w": "원리를"}, {"t": 1.9, "d": 0.4, "w": "설명합니다"}]},
    ]


def test_build_timeline_starts():
    meta = tl.build_timeline(_lines(), lead=0.14, tail=0.12)
    assert meta["starts"] == [0.14, 2.34]
    assert meta["end"] == 5.16


def test_timeline_end_after_last_speech():
    lines = _lines()
    meta = tl.build_timeline(lines, lead=0.14, tail=0.12)
    last = meta["starts"][-1] + lines[-1]["dur"]
    assert meta["end"] > last


def test_parse_marked():
    chars = tl.parse_marked("가**나**다")
    assert "".join(c for c, _ in chars) == "가나다"
    assert [hl for _, hl in chars] == [False, True, False]


def test_split_chunks_short():
    chunks = tl.split_chunks(tl.parse_marked("짧은 문장입니다."))
    assert len(chunks) == 1
    assert tl.plain_of(chunks[0]) == "짧은 문장입니다."


def test_split_chunks_long_splits():
    text = "아주 긴 문장이 계속 이어지면서 자막 한 줄로는 도저히 다 보여 줄 수 없을 만큼 길어집니다."
    chunks = tl.split_chunks(tl.parse_marked(text))
    assert len(chunks) >= 2
    assert all(len(tl.plain_of(c)) <= 27 for c in chunks)


def test_protect_keyword_not_split():
    keep = ["일정한 소리"]
    chunks = tl.split_chunks(tl.parse_marked("빗소리는 **일정한 소리**라서 뇌를 이완시킵니다."), max_len=8)
    joined_before = [tl.plain_of(c) for c in chunks]
    chunks2 = tl._protect_keywords(chunks, keep)
    assert len(chunks2) <= len(chunks)
    assert any("일정한 소리" in tl.plain_of(c) for c in chunks2)
    assert joined_before  # 원본도 존재


def test_build_subtitles_spans():
    lines = _lines()
    meta = tl.build_timeline(lines)
    subt, cue = tl.build_subtitles(lines, meta["starts"], meta["end"])
    assert len(subt) == len(cue) == 2
    for spans in cue:
        assert spans
        for a, b in spans:
            assert b > a
        for k in range(1, len(spans)):
            assert spans[k][0] >= spans[k - 1][1] - 0.3


def test_subtitles_follow_word_boundaries():
    lines = _lines()
    meta = tl.build_timeline(lines)
    subt, cue = tl.build_subtitles(lines, meta["starts"], meta["end"])
    first_start = cue[1][0][0]
    assert first_start >= meta["starts"][1] - 0.05
