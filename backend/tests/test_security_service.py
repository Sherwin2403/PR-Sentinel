
from app.services.security_service import analyze_security


def test_detect_hardcoded_password():
    diff = '+password = "admin123"'

    result = analyze_security(diff)

    assert result["security_issues"] == 1
    assert result["findings"][0]["rule"] == "Hardcoded Secret"


def test_detect_eval():
    diff = "+result = eval(user_input)"

    result = analyze_security(diff)

    assert result["security_issues"] == 1
    assert result["findings"][0]["rule"] == "Dangerous eval Usage"


def test_detect_exec():
    diff = "+exec(user_code)"

    result = analyze_security(diff)

    assert result["security_issues"] == 1
    assert result["findings"][0]["rule"] == "Dangerous exec Usage"


def test_safe_code():
    diff = "+print('Hello World')"

    result = analyze_security(diff)

    assert result["security_issues"] == 0
    assert result["findings"] == []


def test_ignore_deleted_code():
    diff = '-password = "old_password"'

    result = analyze_security(diff)

    assert result["security_issues"] == 0
