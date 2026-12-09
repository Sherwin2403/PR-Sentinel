
from app.services.impact_service import analyze_impact


def test_low_impact():
    data = {
        "changed_files": 1,
        "total_additions": 5,
        "total_deletions": 2,
        "files": [{"file": "app.py"}]
    }

    result = analyze_impact(data)

    assert result["impact_level"] == "low"


def test_medium_impact():
    data = {
        "changed_files": 5,
        "total_additions": 50,
        "total_deletions": 10,
        "files": [{"file": f"file{i}.py"} for i in range(5)]
    }

    result = analyze_impact(data)

    assert result["impact_level"] == "medium"


def test_high_impact():
    data = {
        "changed_files": 10,
        "total_additions": 200,
        "total_deletions": 150,
        "files": [{"file": f"file{i}.py"} for i in range(10)]
    }

    result = analyze_impact(data)

    assert result["impact_level"] == "high"


def test_no_impact():
    data = {
        "changed_files": 0,
        "total_additions": 0,
        "total_deletions": 0,
        "files": []
    }

    result = analyze_impact(data)

    assert result["impact_level"] == "none"
