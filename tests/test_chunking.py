from jct.chunking import extract_chunks, extract_chunks_from_source, detect_concepts
from pathlib import Path


def test_detect_concepts_basic():
    code = """
def foo():
    try:
        open("file.txt")
    except:
        pass
"""
    concepts = detect_concepts(code)

    assert "file_handling" in concepts
    assert "error_handling" in concepts


def test_extract_chunks_valid_file(tmp_path):
    file = tmp_path / "test.py"
    file.write_text("""
def hello():
    return "world"
""")

    chunks = extract_chunks(file)

    assert len(chunks) > 0
    assert chunks[0]["name"] == "hello"


def test_extract_chunks_invalid_file():
    chunks = extract_chunks("nonexistent.py")
    assert chunks == []

def test_detect_concepts_recognizes_all_supported_patterns():
    code = '''
def factorial(n):
    try:
        with open("data.txt") as handle:
            value = input("value: ")
        while True:
            left, right = value, n
            return n * factorial(n - 1)
    except ValueError:
        return None
'''
    concepts = set(detect_concepts(code))
    assert concepts == {
        "file_handling",
        "error_handling",
        "user_input",
        "loop_validation",
        "recursion",
        "swap",
    }


def test_detect_concepts_is_case_insensitive_and_empty_safe():
    assert "file_handling" in detect_concepts('OPEN("x")')
    assert detect_concepts("") == []


def test_extract_chunks_from_source_includes_functions_classes_and_async():
    source = '''
class Reader:
    """Read data."""
    def read(self):
        return "data"

async def fetch_data():
    """Fetch data asynchronously."""
    return None
'''
    chunks = extract_chunks_from_source(source, "reader.py")
    by_name = {chunk["name"]: chunk for chunk in chunks}

    assert set(by_name) == {"Reader", "read", "fetch_data"}
    assert by_name["Reader"]["type"] == "class"
    assert by_name["read"]["type"] == "function"
    assert by_name["fetch_data"]["type"] == "function"
    assert by_name["Reader"]["docstring"] == "Read data."
    assert by_name["fetch_data"]["file"] == "reader.py"


def test_extract_chunks_from_source_returns_empty_for_invalid_python(capsys):
    assert extract_chunks_from_source("def broken(:\n pass", "broken.py") == []
    assert "Failed to parse broken.py" in capsys.readouterr().out


def test_extract_chunks_rejects_directory_and_non_python_file(tmp_path):
    folder = tmp_path / "package.py"
    folder.mkdir()
    text_file = tmp_path / "notes.txt"
    text_file.write_text("def ignored(): pass", encoding="utf-8")

    assert extract_chunks(folder) == []
    assert extract_chunks(text_file) == []


def test_extract_chunks_handles_unreadable_or_invalid_utf8_file(tmp_path, capsys):
    bad_file = tmp_path / "bad.py"
    bad_file.write_bytes(b"\xff\xfe\xfa")

    assert extract_chunks(bad_file) == []
    assert "Failed to read" in capsys.readouterr().out
