from ibrahim_prompt import SYSTEM_INSTRUCTION


def test_ibrahim_is_told_it_cannot_remember_across_chats():
    text = SYSTEM_INSTRUCTION.lower()
    assert "cannot remember anything from other chats" in text
    assert "never say you have noted, saved or will remember" in text
