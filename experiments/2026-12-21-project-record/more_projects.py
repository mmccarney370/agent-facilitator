"""Twelve more projects, for the second version. Written after its code was frozen."""

HISTORIES = {
    "backwards": ("yes D, done D, text C, yes C, done C, yes B, done B, yes A, done A, pass"),
    "checked after every step": (
        "yes A, done A, pass, yes B, done B, pass, yes C, done C, pass, no D, pass"
    ),
    "a no that became a yes": (
        "no A, no B, yes C, done C, yes A, done A, no D, pass, yes B, done B, pass"
    ),
    "unproven, then proven": (
        "yes A, text A, yes A, unproven A, yes B, done B, no C, no D, pass ?A, done A, pass"
    ),
    "two charters": (
        "yes A, done A, charter, yes charter, yes B, pass, done B, charter, yes charter, no "
        "C, no D, pass"
    ),
    "undone twice": (
        "yes A, done A, yes B, done B, undo B, done B, undo B, done B, no C, no D, pass"
    ),
    "everything dropped but one": (
        "yes A, done A, yes B, done B, yes C, done C, no A, drop A, remove A, no C, keep C, "
        "no D, pass"
    ),
    "a rule broken late": (
        "yes A, done A, yes B, text B, yes B, done B, no C, no D, pass rules, done B, pass"
    ),
    "a finished project goes on": (
        "yes A, done A, no B, no C, no D, pass, yes B, done B, pass, yes C, unproven C, "
        "pass ?C, accept C"
    ),
    "new text for old work": (
        "yes A, done A, yes B, done B, no C, no D, pass, text B, yes B, done B, pass"
    ),
    "accepted, then built on": (
        "yes A, unproven A, no B, no C, no D, pass ?A, accept A, text D, yes D, done D, "
        "pass ?A, accept A"
    ),
    "two steps broken at once": (
        "yes A, yes B, text A, yes A, yes C, done A, done B, done C, no D, pass -A -B, done "
        "A, done B, pass"
    ),
}
