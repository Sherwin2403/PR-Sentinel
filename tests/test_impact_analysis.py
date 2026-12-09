
from impact_analysis.dependency_mapper import DependencyMapper


def test_dependency_mapping():
    mapper = DependencyMapper()

    graph = {
        "process_payment": {"validate_user"},
        "validate_user": {"check_account"},
        "create_order": {"validate_user"},
        "check_account": set()
    }

    mapper.call_graph.update(graph)

    affected = mapper.get_affected_functions("validate_user")

    assert affected == {"process_payment", "create_order"}


def test_indirect_dependencies():
    mapper = DependencyMapper()

    mapper.call_graph.update({
        "A": {"B"},
        "B": {"C"},
        "C": set()
    })

    affected = mapper.get_affected_functions("C")

    assert affected == {"A", "B"}

def test_analyze_real_python_file(tmp_path):
    sample_file = tmp_path / "sample.py"

    sample_file.write_text(
        """
def process_payment():
    validate_user()

def validate_user():
    check_account()

def check_account():
    return True
""",
        encoding="utf-8"
    )

    mapper = DependencyMapper()
    graph = mapper.analyze_directory(tmp_path)

    assert "sample.py::validate_user" in graph["sample.py::process_payment"]
    assert "sample.py::check_account" in graph["sample.py::validate_user"]

    affected = mapper.get_affected_functions("sample.py::check_account")

    assert affected == {
        "sample.py::validate_user",
        "sample.py::process_payment"
    }
