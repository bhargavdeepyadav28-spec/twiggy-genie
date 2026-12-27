from tests.test_scenarios_v102 import chat  # noqa: F401  (fixture)


def place(chat):
    for text in ("show me dosa", "add the first one", "place my order", "yes, confirm my order"):
        chat(text)


def test_cancel_needs_confirmation(chat):
    place(chat)
    assert "Are you sure" in chat("cancel my order")
    assert chat.orders()[0]["status"] != "CANCELLED"
    assert "unchanged" in chat("keep order")
    chat("cancel my order")
    chat("confirm cancellation")
    assert chat.orders()[0]["status"] == "CANCELLED"
    assert "no" in chat("cancel my order").lower() or "don't" in chat("cancel my order")
