import time

import pytest

from groundtruth_review.redact import describe_error, mask_secrets, redact


def test_the_reason_is_kept():
    text = describe_error(RuntimeError("Missing credentials. Set OPENAI_API_KEY"))
    assert text == "RuntimeError: Missing credentials. Set OPENAI_API_KEY"


def test_only_the_first_line_is_kept():
    assert describe_error(ValueError("first line\nsecond line\nthird")) == "ValueError: first line"


def test_long_messages_are_trimmed():
    assert len(describe_error(RuntimeError("x " * 400))) <= 240


def test_an_empty_message_still_names_the_error():
    assert describe_error(TimeoutError()) == "TimeoutError"


# CI logs on a public repository are public, and providers sometimes echo
# part of the key back in their error message
def test_an_openai_style_key_is_redacted():
    out = redact("Incorrect API key provided: sk-proj-abc123def456ghi789")
    assert "sk-proj" not in out and "[redacted]" in out


def test_an_nvidia_key_is_redacted():
    out = redact("401 for key nvapi-AbCdEf1234567890xyz")
    assert "nvapi-" not in out


def test_a_bearer_token_is_redacted():
    out = redact("header was Bearer eyJhbGciOiJIUzI1NiJ9.payload")
    assert "eyJ" not in out


def test_a_long_opaque_token_is_redacted():
    assert "[redacted]" in redact("token=" + "a1B2" * 10)


def test_ordinary_words_survive():
    msg = "Model not found: openai/gpt-oss-20b at integrate.api.nvidia.com"
    assert redact(msg) == msg


# --- secrets in reviewed code ------------------------------------------------
# Fake keys are joined at run time so secret scanners don't flag this file.
BODY = "a1B2c3D4e5F6g7H8" * 3


@pytest.mark.parametrize(
    "secret",
    [
        "sk-" + "ant-api03-" + BODY,
        "sk" + "_live_" + BODY,
        "gh" + "p_" + BODY,
        "github" + "_pat_" + BODY,
        "glpat" + "-" + BODY,
        "AKIA" + "ABCDEFGH12345678",
        "AIza" + BODY,
        "xoxb" + "-" + BODY,
        "npm" + "_" + BODY,
        "hf" + "_" + BODY,
        "eyJ" + "hbGciOiJI." + BODY + "." + BODY,
    ],
)
def test_known_key_formats_are_masked_wherever_they_appear(secret):
    masked = mask_secrets(f"+client = connect({secret!r})  # prod")
    assert secret not in masked
    assert masked == "+client = connect('[redacted]')  # prod"


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ('+    bank_api_key: str = "demo-4f9a81c2"', '+    bank_api_key: str = "[redacted]"'),
        ("  'password': 'hunter2hunter2',", "  'password': '[redacted]',"),
        ('const clientSecret = "p4ssw0rd-long"', 'const clientSecret = "[redacted]"'),
        ("+DB_PASSWORD=corr3cthorse", "+DB_PASSWORD=[redacted]"),
        ("export API_TOKEN=abc12345xyz", "export API_TOKEN=[redacted]"),
        ("url = 'postgres://app:s3cr3tpw@db/main'", "url = 'postgres://app:[redacted]@db/main'"),
        ('"Authorization: Bearer abcdef1234567890xyz"', '"Authorization: Bearer [redacted]"'),
    ],
)
def test_values_assigned_to_secret_names_are_masked(line, expected):
    assert mask_secrets(line) == expected


@pytest.mark.parametrize(
    "line",
    [
        "result = categorize_transaction_and_compile_rule(db, config, tx_id)",
        'commit = "3f786850e387550fdab836ed7e6dc881de23001b"',
        'token = os.environ["GITHUB_TOKEN2"]',
        "API_KEY=${{ secrets.API_KEY2 }}",
        'password = "${DB_PASSWORD_1}"',
        'secret_name = "production-database"',
        "def check(password: str, token: str = None) -> bool:",
        "max_tokens = 16384",
        "https://example.com:8080/a@b",
    ],
)
def test_ordinary_code_is_left_alone(line):
    assert mask_secrets(line) == line


def test_a_private_key_is_masked_without_moving_any_line():
    text = "\n".join(
        [
            '+KEY = """-----BEGIN RSA ' + "PRIVATE KEY-----",
            "+" + BODY,
            "+" + BODY,
            "+-----END RSA PRIVATE KEY-----",
            "+x = 1",
        ]
    )
    masked = mask_secrets(text)
    assert BODY not in masked
    assert masked.count("\n") == text.count("\n") and masked.endswith("+x = 1")


def test_masking_twice_changes_nothing_more():
    once = mask_secrets('api_key = "abc12345"')
    assert mask_secrets(once) == once


def test_masking_a_large_minified_file_stays_fast():
    start = time.perf_counter()
    mask_secrets("a-token_" * 40_000 + "x:" * 40_000 + "ab" * 100_000)
    assert time.perf_counter() - start < 5
