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


def status_line(label, value):
    return f"{label}: {value}"


NOT_SET_UP = "Home internet is not set up yet. Run first-time setup."
NO_CONNECTION = "No connection. Check the network cable and the router."
NO_OTHER_DEVICES = "No other devices are linked yet."

START_BROWSER = "Start browser"
UPDATE_NOW = "Update now"
GO_BACK = "Go back"

USAGE = ("usage: python3 -m burrow version | "
         "vpn status|exit-on|exit-off|leave")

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
FAILED_NO_CONNECTION = _didnt_work("there is no connection", _CHECK_NETWORK)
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
