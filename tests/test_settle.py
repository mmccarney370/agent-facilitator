import pytest

from facilitator.verify.step import Requirement, Step, digest
from facilitator.verify.verdict import Ending, Ran, settle

CODE = "assert True"
STEP = Step("Add a cart.", (Requirement("R1", "It adds.", example=CODE),))


def model(group: int, after: Ending, before: Ending = "failed") -> Ran:
    return Ran(
        requirement="R1", check=f"{group}" * 16, source="model", group=group, before=before,
        after=after,
    )  # fmt: skip


def owner(after: Ending = "passed", code: str = CODE) -> Ran:
    return Ran(requirement="R1", check=digest(code), source="owner", before="failed", after=after)


@pytest.mark.parametrize(
    ("ran", "state"),
    [
        ([owner(), model(1, "passed"), model(2, "passed")], "done"),
        # The example alone is one input. It must not stand in for checks that never worked.
        ([owner()], "unproven"),
        ([owner(), model(1, "crashed"), model(2, "invalid"), model(3, "crashed")], "unproven"),
        ([owner(), model(1, "passed"), model(2, "crashed")], "unproven"),
        ([owner(), model(1, "passed"), model(1, "passed")], "unproven"),
        # A check that passed before the work shows nothing about a change.
        ([owner(), model(1, "passed"), model(2, "passed", before="passed")], "unproven"),
        ([owner(), model(1, "passed"), model(2, "passed"), model(3, "failed")], "unproven"),
        # Two groups against one and the example is a tie.
        ([owner(), model(1, "failed"), model(2, "failed"), model(3, "passed")], "unproven"),
        ([owner(), model(1, "failed"), model(2, "failed"), model(3, "failed")], "not_done"),
        ([owner("crashed"), model(1, "passed"), model(2, "passed")], "not_done"),
        ([model(1, "passed"), model(2, "passed")], "unproven"),
        ([owner(code="pass"), model(1, "passed"), model(2, "passed")], "unproven"),
        ([], "unproven"),
    ],
)
def test_the_state_of_a_step(ran: list[Ran], state: str) -> None:
    assert settle(STEP, ran) == state


def test_every_requirement_counts() -> None:
    two = Step("Two.", (*STEP.requirements, Requirement("R2", "More.", example=CODE)))
    ran = [owner(), model(1, "passed"), model(2, "passed")]
    assert settle(two, ran) == "unproven"
    assert settle(two, [*ran, *(r.model_copy(update={"requirement": "R2"}) for r in ran)]) == "done"
