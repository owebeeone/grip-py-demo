"""Instructions for the interactive examples and their graph observations."""

from .grips import ExampleTab


GUIDES: tuple[tuple[ExampleTab, str, str, str], ...] = (
    ("clock", "Clock & Counter", "Edit the count and the middle of the description.",
     "Even counts subscribe to the clock. Follow the description provider to its slug and statistics."),
    ("calc", "Calculator", "Enter two numbers and an operation, then select equals.",
     "GRIP provides both the button actions and the display value. Find them under the calculator tap."),
    ("weather", "Weather", "Choose different cities and switch the weather provider.",
     "Find each city's context and see how the shared provider choice changes both columns."),
    ("coins", "Coins", "Choose different products for each market. Start with MockCoin.",
     "Follow each market's stream and compare its provider. Live feeds depend on exchange availability."),
)
