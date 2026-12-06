from src.app.components import skill_label


def test_skill_label():
    assert skill_label("cpp") == "C++"
    assert skill_label("gcp") == "Google Cloud"
    assert skill_label("machine_learning") == "Machine learning"
