from app.services.audit import find_uncited_claims


def test_find_uncited_claims_flags_missing_inline_citations() -> None:
    answer = """
- Auth uses bearer tokens [auth.py:10-20]
- Session refresh is done via middleware
"""
    uncited = find_uncited_claims(answer)
    assert len(uncited) == 1
    assert "Session refresh" in uncited[0]


def test_find_uncited_claims_empty_when_all_claims_cited() -> None:
    answer = """
- Auth uses bearer tokens [auth.py:10-20]
- Session refresh is done via middleware [middleware.py:5-15]
"""
    assert find_uncited_claims(answer) == []
