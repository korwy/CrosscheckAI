from claimscope.matching import match


def pair(a, b):
    return [{"doc": doc, "ref": "p", "topic": topic, "quote": topic}
            for doc, topic in (("a", a), ("b", b))]


def test_equivalent_property_names_preserve_scopes():
    for a, b in [
        ("Subscriber chosen memorized secret minimum length", "Password single-factor minimum length"),
        ("Memorized secret additional complexity requirements", "Password composition requirements"),
        ("Memorized secret arbitrary changes", "Password periodic changes"),
        ("Compromised authenticator forced change", "Password compromise changes"),
    ]:
        left, right = pair(a, b)
        assert match([left, right]) == [(left, right)]


def test_distinct_properties_do_not_match():
    for a, b in [
        ("Password minimum length", "Password maximum length"),
        ("Password periodic changes", "Password compromise changes"),
        ("Password Unicode length counting", "Password minimum length"),
        ("Publication identifier", "Publication title"),
    ]:
        assert match(pair(a, b)) == []
