from mtg_utils import links

CARDS = {"Sol Ring", "Thopter Foundry", "Urza, Lord High Artificer", "Opt"}


def replace(name):
    return f"<{name}>" if name in CARDS else None


def run(text):
    return links.transform(text, replace)


def test_list_items_combos_and_comments():
    assert run("- [ ] Sol Ring (gut + Opt)\r\n") == "- [ ] <Sol Ring> (gut + Opt)\r\n"
    assert run("- Urza, Lord High Artificer + Thopter Foundry\n") == (
        "- <Urza, Lord High Artificer> + <Thopter Foundry>\n"
    )
    assert run("- Spacecrafts\n\t- 2x Sol Ring - billig") == (
        "- Spacecrafts\n\t- 2x <Sol Ring> - billig"
    )


def test_name_followed_by_prose():
    assert run("1. Thopter Foundry is funny\n") == "1. <Thopter Foundry> is funny\n"
    # Einzelne Wörter brauchen einen Kommentar-Trenner.
    assert run("- Opt is a word\n") == "- Opt is a word\n"


def test_leaves_other_text_alone():
    text = (
        "---\nx:\n- Opt\n---\n# Opt\nI like Sol Ring\n```\n    - Opt\n```\n"
        "- [Opt](u)\n- [[Opt]]\n    Opt\n"
    )
    assert run(text) == text


def test_table_name_column():
    out = run("| Name | Info |\n|---|---|\n| Opt | Sol Ring |\n")
    assert "| <Opt> | Sol Ring |" in out


def test_link_escapes_parentheses():
    assert links.link("A", "https://x/a_(b)") == "[A](https://x/a_%28b%29)"
