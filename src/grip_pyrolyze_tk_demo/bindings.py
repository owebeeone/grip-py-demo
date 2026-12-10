"""Connect stock Tk entry and combobox events to the shared demo runtime."""

from collections.abc import Callable
from tkinter import Event, Misc
from tkinter.ttk import Combobox, Entry


def identify_widget(name: str, widget: Misc) -> None:
    widget.grip_demo_id = name


def bind_choice(name: str, change: Callable[[str], None], widget: Combobox) -> None:
    identify_widget(name, widget)
    widget.bind("<<ComboboxSelected>>", lambda _event: change(widget.get()), add="+")


def bind_editor(
    name: str, edit: Callable[[str], None], finish: Callable[[], str], widget: Entry,
) -> None:
    identify_widget(name, widget)
    observed = widget.get()
    editing = False

    def remember(_event: Event) -> None:
        nonlocal observed
        observed = widget.get()

    def report(_event: Event) -> None:
        nonlocal observed, editing
        draft = widget.get()
        if draft != observed:
            observed = draft
            editing = True
            edit(draft)

    def commit(event: Event) -> None:
        nonlocal editing, observed
        report(event)
        if not editing:
            return
        editing = False
        observed = finish()
        if observed != widget.get():
            widget.delete(0, "end")
            widget.insert(0, observed)

    # The widget binding runs before TEntry edits the text. The extra tag
    # runs after TEntry, so a render between press and release sees the draft.
    tag = "GripDemoEntryAfterEdit"
    tags = list(widget.bindtags())
    tags.insert(tags.index(widget.winfo_class()) + 1, tag)
    widget.bindtags(tuple(tags))
    for sequence in ("<KeyPress>", "<<Cut>>", "<<Paste>>", "<<Clear>>"):
        widget.bind(sequence, remember, add="+")
        widget.bind_class(tag, sequence, "event generate %W <<GripDemoDraftChanged>>")
    widget.bind("<<GripDemoDraftChanged>>", report, add="+")
    widget.bind("<FocusIn>", remember, add="+")
    widget.bind("<KeyRelease>", report, add="+")
    widget.bind("<FocusOut>", commit, add="+")
    widget.bind("<Return>", commit, add="+")
