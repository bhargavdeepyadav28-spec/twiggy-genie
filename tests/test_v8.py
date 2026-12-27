from backend import dialogue
SEL={"city":"x","choices":[{"name":"Mysore Masala Dosa"},{"name":"Plain Dosa"}]}
def test_followups():
    assert dialogue.followup("mysore masala dosa",SEL)[0]=="pick"
    assert dialogue.followup("confirm mysore masala dosa",SEL)[0]=="checkout"
    two=dialogue.followup("i want two",dict(SEL,picked=SEL["choices"][0]))
    assert two[0]=="qty" and two[2]==2
    assert dialogue.followup("yes",SEL) is None
