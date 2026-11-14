from types import SimpleNamespace

from autonomous_studio.workflow.publication import title_candidates


def test_title_uses_chosen_hook_without_appending_raw_brief_or_unused_hooks():
    hook = "Can Earth and Moon reveal where Theia came from?"
    project = SimpleNamespace(spec=SimpleNamespace(
        hook=hook,
        candidate_hooks=["Did a lost planet come from beyond Jupiter?"],
        brief=SimpleNamespace(
            hook="Old brief hook",
            title='"Theia - the hypothetical planet that formed the Moon"',
            topic="Theia",
        ),
    ))
    assert title_candidates(project) == [hook]


def test_title_falls_back_when_approved_hook_is_absent():
    project = SimpleNamespace(spec=SimpleNamespace(
        hook="", candidate_hooks=[],
        brief=SimpleNamespace(hook="", title="A science story", topic="Science"),
    ))
    assert title_candidates(project) == ["A science story"]
