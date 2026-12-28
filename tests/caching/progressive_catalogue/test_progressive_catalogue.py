import json
import random

import pytest

from velopt.caching.progressive_catalogue import Catalogue, Option
from velopt.caching.progressive_catalogue.baseline import WholeCatalogue

NAMES = ["send_mail", "readMail", "create-invoice", "list.invoices", "weather", "ÖffneDatei"]


def option(name, *also):
    return Option(name, {"about": f"details of {name}", "arguments": ["a", "b"]}, also)


def catalogue(*options, **limits):
    limits = {"whole_below": 0, **limits}
    return Catalogue(options or [option(name) for name in NAMES], **limits)


def decoded(selection):
    return json.loads(selection.payload)


@pytest.mark.parametrize(
    ("request_text", "chosen"),
    [
        ("Please send a mail", ["send_mail"]),
        ("use send_mail or sendMail", ["send_mail"]),
        ("SEND MAIL!", ["send_mail"]),
        ("read my mail and create an invoice", ["readMail", "create-invoice"]),
        ("list-invoices", ["list.invoices"]),
        ("what about the invoice?", []),
        ("mail", []),
        ("Datei öffne", ["ÖffneDatei"]),
        ("ｗｅａｔｈｅｒ", ["weather"]),
        ("whether", []),
        ("", []),
        ("\0 \ud800 weather", ["weather"]),
    ],
)
def test_details_go_out_for_what_the_request_mentions(request_text, chosen):
    selection = catalogue().select(request_text)
    assert list(selection.chosen) == chosen and not selection.whole
    received = decoded(selection)
    assert received["names"] == NAMES
    assert received["details"] == {name: option(name).details for name in chosen}


def test_every_entry_is_named_always_and_can_be_looked_up():
    pick = random.Random(2)
    options = [option(f"tool_{number}") for number in range(300)]
    made = Catalogue(options, whole_below=1000)
    for _ in range(50):
        selection = made.select(" ".join(f"tool {pick.randrange(400)}" for _ in range(5)))
        assert decoded(selection)["names"] == [o.name for o in options]
    for one in options:
        assert made.lookup(one.name).option is one


def test_other_phrases_mean_the_same_entry():
    made = catalogue(option("delete_ticket", "remove ticket", "throw away"), option("other"))
    for text in ("remove that ticket", "delete this ticket", "throw it away"):
        assert made.select(text).chosen == ("delete_ticket",)
    assert made.select("remove it").chosen == ()


def test_equal_requests_get_equal_bytes_in_any_order_of_words():
    first, second = catalogue(), catalogue()
    a = first.select("weather, send mail, list invoices")
    b = second.select("invoices list; mail send; weather weather")
    assert a == b and a.payload == b.payload
    assert list(a.chosen) == ["send_mail", "list.invoices", "weather"]  # the catalogue's order


def test_a_small_catalogue_is_always_sent_whole():
    options = [option(name) for name in NAMES]
    size = len(WholeCatalogue(options).select("").payload)
    whole = Catalogue(options, whole_below=size)
    assert whole.select("anything") is whole.select("else")
    assert whole.select("x").payload == WholeCatalogue(options).select("x").payload
    assert whole.select("x").whole and whole.select("x").chosen == tuple(NAMES)
    assert not Catalogue(options, whole_below=size - 1).select("anything").whole


def test_too_many_mentions_are_cut_the_most_exact_first():
    options = [option("mail"), option("send_mail"), option("send_mail_later"), option("later")]
    made = catalogue(*options, max_details=2)
    assert made.select("send the mail later").chosen == ("send_mail", "send_mail_later")
    asked = made.select("send the mail later", looked_up=["mail", "gone", "later"])
    assert asked.chosen == ("mail", "later")
    assert made.select("nothing", looked_up=["mail", "send_mail", "later"]).chosen == (
        "send_mail",
        "later",
    )
    assert catalogue(*options, max_details=0).select("mail").chosen == ()


def test_what_was_looked_up_stays_and_is_not_repeated():
    made = catalogue()
    selection = made.select("the weather", looked_up=["weather", "send_mail", "weather"])
    assert selection.chosen == ("send_mail", "weather")


@pytest.mark.parametrize("asked", ["send_mail", "sendMail", "Send mail", "SEND-MAIL"])
def test_a_name_is_found_however_it_is_written(asked):
    found = catalogue().lookup(asked)
    assert found.option.name == "send_mail" and found.asked == asked and found.suggestions == ()


@pytest.mark.parametrize(
    ("asked", "similar"),
    [
        ("send_mial", {"send_mail"}),
        ("wether", {"weather"}),
        ("invoice", {"create-invoice", "list.invoices"}),
    ],
)
def test_an_unknown_name_gets_suggestions(asked, similar):
    found = catalogue().lookup(asked)
    assert found.option is None and similar <= set(found.suggestions[:2])
    assert set(found.suggestions) <= set(NAMES) and len(found.suggestions) <= 5


@pytest.mark.parametrize("asked", ["", "??", "qqq", "x" * 1_000_000, "a b " * 200_000])
def test_strange_names_are_no_error(asked):
    assert catalogue().lookup(asked).option is None


def test_names_with_the_same_words_are_not_confused():
    made = catalogue(option("send_mail"), option("sendMail"))
    assert made.lookup("sendMail").option.name == "sendMail"
    unclear = made.lookup("send mail")
    assert unclear.option is None and unclear.suggestions == ("send_mail", "sendMail")
    assert made.select("send mail").chosen == ("send_mail", "sendMail")


def test_a_name_without_words_is_never_mentioned_but_found():
    made = catalogue(option("+"), option("plus"))
    assert made.select("+ and more").chosen == ()
    assert made.lookup("+").option.name == "+"


def test_an_empty_catalogue():
    made = Catalogue([])
    assert decoded(made.select("x")) == {"names": [], "details": {}}
    assert made.lookup("x").suggestions == ()


def test_bad_catalogues_are_refused():
    with pytest.raises(ValueError, match="same name"):
        Catalogue([option("a"), option("a")])
    with pytest.raises(TypeError):
        Catalogue([Option("a", object())])
    with pytest.raises(ValueError, match="JSON"):
        Catalogue([Option("a", float("nan"))])
    for limits in ({"whole_below": -1}, {"max_details": -1}):
        with pytest.raises(ValueError, match="negative"):
            Catalogue([], **limits)


def test_every_selection_is_a_part_of_the_whole():
    pick = random.Random(5)
    words = ["send", "mail", "list", "get", "add", "item", "user"]
    names = sorted({f"{pick.choice(words)}_{pick.choice(words)}_{n % 4}" for n in range(60)})
    options = [option(name) for name in names]
    everything = decoded(WholeCatalogue(options).select(""))
    made = Catalogue(options, whole_below=0, max_details=1000)
    for _ in range(200):
        request = [*pick.choices(words, k=4), str(pick.randrange(4))]
        selection = made.select(" ".join(request))
        received = decoded(selection)
        assert received["names"] == everything["names"]
        assert received["details"] == {n: everything["details"][n] for n in selection.chosen}
        assert list(selection.chosen) == [n for n in names if set(n.split("_")) <= set(request)]
