"""Every sentence a person sees, in plain English.

Other modules take their text from here and write none of their own.
A failure message is named FAILED_... (or failed_... if it is a function)
and is built with _didnt_work, so it always says what to do next.
"""


def _didnt_work(what, todo):
    """Both parts are written without their closing full stop."""
    return f"Didn't work: {what}. {todo}."


HOME_INTERNET = "Home internet"
WORKED = "Worked"

SET_UP = "Set up"
CONNECTED = "Connected"
NAME = "Name"
ADDRESS = "Address"
NOTE = "Note"
YES = "yes"
NO = "no"
ON = "on"
OFF = "off"

# The health of the node when nothing is wrong; problems are FAILED_... below.
STARTING = "Starting"
WORKING = "Working"


def status_line(label, value):
    return f"{label}: {value}"


NOT_SET_UP = "Home internet is not set up yet. Run first-time setup."
NO_CONNECTION = "No connection. Check the network cable and the router."
NO_OTHER_DEVICES = "No other devices are linked yet."

START_BROWSER = "Start browser"
UPDATE_NOW = "Update now"
GO_BACK = "Go back"

USAGE = ("usage: python3 -m burrow version | health | checkin | "
         "light --cycles N | "
         "vpn status|exit-on|exit-off|leave | "
         "setup --dir FOLDER --provider CHOICE --key KEY --node-name NAME "
         "--timezone ZONE [--checkin-url URL] --label MAIN|SPARE")

# How a good value for a setting looks, to finish failed_setting_wrong.
RULE_CHOICE = "must be one of the supported choices"
RULE_NODE_NAME = "must be 1 to 30 small letters (a-z), digits or hyphens"
RULE_TEXT = "must be text and must not be empty"
RULE_URL = "must be empty or start with https://"
RULE_TEXT_LIST = "must be a list of text entries"

_SET_UP_AGAIN = "Set up this device again"
_RESTART = "Restart the device and try again"
_OTHER_CHOICE = "Choose another one in the settings"

FAILED_SETUP_KEY = _didnt_work(
    "the setup key was not accepted",
    "Copy the whole key and paste it again",
)
FAILED_CARD = _didnt_work(
    "this is not a small removable card",
    "Put in the card you want to use and try again",
)
FAILED_UPDATE = _didnt_work(
    "the update could not be installed, so the old version is still in use",
    "Wait a while, then press Update now again",
)
FAILED_NOT_SET_UP = _didnt_work(
    "Home internet is not set up yet",
    "Run first-time setup",
)
FAILED_SETTINGS_MISSING = _didnt_work(
    "the settings file config.json is missing",
    "Run first-time setup",
)
FAILED_SETTINGS_UNREADABLE = _didnt_work(
    "the settings file config.json cannot be read", _RESTART)
FAILED_SETTINGS_DAMAGED = _didnt_work(
    "the settings file config.json is damaged", _SET_UP_AGAIN)
FAILED_SETTINGS_FIELDS = _didnt_work(
    "the settings must be a set of named fields", _SET_UP_AGAIN)


def failed_setting_missing(name):
    return _didnt_work(f"the setting '{name}' is missing", _SET_UP_AGAIN)


def failed_setting_wrong(name, rule):
    return _didnt_work(f"the setting '{name}' {rule}", _SET_UP_AGAIN)


FAILED_CHOICE_NOT_READY = _didnt_work(
    "this VPN choice is not ready yet", _OTHER_CHOICE)
FAILED_CHOICE_UNKNOWN = _didnt_work(
    "the settings name a VPN choice that does not exist", _OTHER_CHOICE)
FAILED_DETAILS_DAMAGED = _didnt_work(
    "the saved connection details are damaged", _SET_UP_AGAIN)
FAILED_DETAILS_SAVE = _didnt_work(
    "the connection details could not be saved", _RESTART)
FAILED_SHARE = _didnt_work("the page could not be shared", _RESTART)

_CHECK_NETWORK = "Check the network cable and the router"

FAILED_PROGRAM_MISSING = _didnt_work(
    "a program that Home internet needs is missing", _SET_UP_AGAIN)
FAILED_TOO_SLOW = _didnt_work(
    "this took too long", f"{_CHECK_NETWORK}, then try again")
FAILED_JOIN = _didnt_work(
    "this device could not join",
    f"{_CHECK_NETWORK}. If they are fine, make a new setup key and try again",
)
FAILED_STATUS = _didnt_work("the connection could not be checked", _RESTART)
FAILED_SWITCH = _didnt_work(
    "Home internet could not be turned on or off", _RESTART)
FAILED_NETWORK_ON = _didnt_work(
    "the private network could not be turned on", _RESTART)
FAILED_SWITCH_EVERY = _didnt_work(
    "Home internet could not be changed for every device", "Try again")
FAILED_LEAVE = _didnt_work(
    "this device could not be removed", f"{_CHECK_NETWORK}, then try again")

FAILED_BROWSER_NOT_OWNER = _didnt_work(
    "this device is not allowed to use the remote browser",
    "Use one of the owner's devices",
)
FAILED_BROWSER_START = _didnt_work(
    "the remote browser could not be started", _RESTART)
FAILED_BROWSER_STOP = _didnt_work(
    "the remote browser could not be stopped and cleared", _RESTART)
FAILED_BROWSER_SAVE = _didnt_work(
    "the remote browser could not note that it is in use", _RESTART)

CHECKIN_NOT_SET_UP = f"{WORKED}. Check-in is not set up, so nothing was sent."
FAILED_CHECKIN = _didnt_work(
    "the check-in could not be sent", f"{_CHECK_NETWORK}, then try again")

# The laptop setup tool.

KEY_LOOKS_RIGHT = "The setup key looks right."
CARD_IS_SAFE = "This card can be used."


def card_marker(label):
    return f"This is the {label} card for {HOME_INTERNET}."


_OTHER_CARD = "Take it out and put in a card of 256 GB or less"

FAILED_CARD_SYSTEM = _didnt_work(
    "this is the disk that this computer runs from",
    "Put in the card you want to use and choose that instead",
)
FAILED_CARD_TOO_BIG = _didnt_work("this card is too big", _OTHER_CARD)
FAILED_CARD_SIZE_UNKNOWN = _didnt_work(
    "the size of this card is not known", _OTHER_CARD)
FAILED_CARD_MISSING = _didnt_work(
    "the card was not found",
    "Take the card out, put it in again and try again",
)
FAILED_CARD_WRITE = _didnt_work(
    "the card could not be written",
    "Take the card out, put it in again and try again. "
    "If that does not help, use another card",
)
FAILED_CARD_REMOVE = _didnt_work(
    "the card is still in use",
    "Close any windows that show the card, wait a minute and try again",
)
FAILED_LABEL = _didnt_work(
    "the card label must be MAIN or SPARE", "Choose one of them and try again")
FAILED_SPARE_NAME = _didnt_work(
    "the name is too long for the spare card",
    "Choose a name of at most 24 characters and prepare both cards with it",
)

STEP_KEY = "Paste the setup key."
STEP_KEY_WORKED = f"{WORKED}. {KEY_LOOKS_RIGHT}"
STEP_INSERT_MAIN = "Put the first card in this computer."
STEP_INSERT_WORKED = f"{WORKED}. {CARD_IS_SAFE}"
STEP_PREPARE_MAIN = "Prepare the first card as the MAIN card."
STEP_PREPARE_MAIN_WORKED = f"{WORKED}. The MAIN card is ready."
STEP_SWAP = ("Take the card out and write MAIN on it. "
             "Then put the second card in this computer.")
STEP_PREPARE_SPARE = "Prepare the second card as the SPARE card."
STEP_PREPARE_SPARE_WORKED = f"{WORKED}. The SPARE card is ready."
STEP_FINISH = "Take the card out and write SPARE on it."
STEP_FINISH_WORKED = f"{WORKED}. Both cards are ready."

# Health problems.
FAILED_SETUP_UNFINISHED = _didnt_work("setup did not finish", _SET_UP_AGAIN)
FAILED_NOT_SIGNED_IN = _didnt_work(
    "not signed in",
    "Restart the device. If that does not help, set it up again",
)
FAILED_NO_CONNECTION = _didnt_work("no connection", _CHECK_NETWORK)
FAILED_EXIT_OFF = _didnt_work(
    "Home internet is switched off on the box", "Switch it on again")
