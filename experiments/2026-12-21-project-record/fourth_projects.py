"""Twelve more projects and three starts, for the fourth version. Written after the freeze.

Most have several full passes on one commit, because that is where the third version missed.
"""

HISTORIES = {
    "left out, then back": (
        "yes A, done A, yes B, done B, no C, no D, pass, no B, keep B, pass, yes B, pass"
    ),
    "a new charter, the same code": (
        "yes A, text A, yes A, done A, no B, yes C, done C, no D, pass, charter, yes charter, "
        "pass, charter, yes charter, pass"
    ),
    "plans that grow without code": (
        "yes A, done A, no B, no C, no D, pass, yes D, done D, pass, no D, keep D, pass, yes D, "
        "pass"
    ),
    "unproven under two charters": (
        "yes A, unproven A, yes B, text B, yes B, done B, no C, no D, pass ?A, accept A, "
        "charter, yes charter, pass ?A, accept A"
    ),
    "unproven, out, back and tried": (
        "yes B, unproven B, yes A, done A, no C, no D, pass ?B, no B, keep B, pass, yes B, "
        "pass ?B, retry B, tried B, done B, pass"
    ),
    "out and back twice": (
        "yes C, done C, yes D, done D, no A, no B, pass, no C, keep C, pass, yes C, pass, no D, "
        "keep D, pass, yes D, pass"
    ),
    "proven, then a new charter in doubt": (
        "yes A, yes B, text B, yes B, done B, done A, no C, no D, pass, charter, yes charter, "
        "pass ?B, retry B, done B, pass"
    ),
    "removed after two passes": (
        "yes A, done A, yes C, text C, yes C, done C, no B, no D, pass, charter, yes charter, "
        "pass, no C, drop C, remove C, pass"
    ),
    "broken only under the new charter": (
        "yes D, done D, yes A, done A, no B, no C, pass, charter, yes charter, pass -A, done A, "
        "pass, charter, yes charter, pass"
    ),
    "both unproven, one goes": (
        "yes A, yes C, text A, yes A, unproven A, unproven C, no B, no D, pass ?A ?C, accept A, "
        "no C, keep C, pass ?A, accept A"
    ),
    "a step nobody missed": (
        "no A, yes B, done B, yes C, done C, yes D, done D, pass, no C, keep C, pass, text C, "
        "yes C, done C, pass"
    ),
    "tried in vain, then a new charter": (
        "yes A, done A, yes D, unproven D, no B, no C, pass ?D, retry D, tried D, tried D, "
        "charter, yes charter, pass ?D, accept D"
    ),
}

STARTS = {
    "two passes on one commit": (
        "yes A, unproven A, yes D, done D, no B, no C, pass ?A, no A, keep A, pass, yes A, pass ?A"
    ),
    "two charters on one commit": (
        "yes B, done B, yes A, unproven A, no C, no D, pass ?A, charter, yes charter, pass ?A"
    ),
    "left out for now": ("yes C, done C, yes A, done A, no B, no D, pass, no A, keep A, pass"),
}
