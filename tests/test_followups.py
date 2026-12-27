from backend.dialogue import followup

SEL = {"choices": [{"name": "Paneer Biryani"}], "quantity": 1}


def kind(text):
    hit = followup(text, SEL)
    return hit and (hit[0], hit[2])


def test_spice_question_stays_on_dish():
    assert kind("Is it spicy?") == ("spice", 1)
    assert kind("Adhi spicy ga untundha?") == ("spice", 1)


def test_bare_add_uses_focused_dish():
    assert kind("Add two") == ("add", 2)
    assert kind("Cart lo add chey") == ("add", 1)


def test_telugu_correction_to_one():
    assert kind("Vaddu okate pettu") == ("qty", 1)
