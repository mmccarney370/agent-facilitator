"""Twelve more projects and three starts, for the third version. Written after the freeze."""

HISTORIES = {
    "tried again and proven": (
        "yes A, text A, yes A, unproven A, yes B, done B, no C, no D, pass ?A, retry A, done A, "
        "pass"
    ),
    "tried twice, then accepted": (
        "text B, yes B, yes A, done A, unproven B, no C, no D, pass ?B, retry B, tried B, "
        "tried B, accept B"
    ),
    "asked for more tries": (
        "yes A, yes C, no B, done A, unproven C, no D, pass ?C, retry C, tried C, tried C, "
        "retry C, tried C, done C, pass"
    ),
    "a try broke another step": (
        "yes A, unproven A, yes B, text B, yes B, done B, no C, no D, pass ?A, retry A, done A, "
        "pass -B, done B, "
        "pass"
    ),
    "two unproven, two answers": (
        "yes A, yes B, unproven A, unproven B, no C, no D, pass ?A ?B, accept A, retry B, done B, "
        "pass ?A, accept A"
    ),
    "accepted, then tried after all": (
        "no D, yes A, done A, yes B, unproven B, no C, pass ?B, accept B, retry B, tried B, "
        "done B, pass"
    ),
    "a try, then given up": (
        "yes A, done A, yes B, unproven B, no C, no D, pass ?B, retry B, tried B, no B, drop B, "
        "remove B, pass"
    ),
    "another text instead of a try": (
        "yes A, unproven A, yes B, done B, no C, no D, pass ?A, retry A, tried A, text A, yes A, "
        "done A, pass"
    ),
    "a new charter during the tries": (
        "yes A, unproven A, no B, yes C, done C, no D, pass ?A, retry A, charter, yes charter, "
        "pass ?A, retry A, done A, pass"
    ),
    "broken, mended, unproven, proven": (
        "yes A, yes B, done A, done B, no C, no D, pass -A, unproven A, pass ?A, retry A, done A, "
        "pass"
    ),
    "undone after a try": (
        "yes A, done A, yes B, unproven B, no C, no D, pass ?B, retry B, done B, undo B, "
        "text B, yes B, done B, pass"
    ),
    "four steps, one by one": (
        "yes D, unproven D, yes C, done C, yes B, done B, yes A, done A, pass ?D, "
        "retry D, tried D, done D, pass"
    ),
}

STARTS = {
    "after two finished steps": "yes B, done B, yes C, done C, no D, yes A, unproven A, pass ?A",
    "already accepted": "text A, yes A, unproven A, no B, no D, yes C, done C, pass ?A, accept A",
    "one try used": "yes A, unproven A, yes B, done B, no C, no D, pass ?A, retry A, tried A",
}
