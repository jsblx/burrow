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

# The status page.
APPEAR_AT_HOME = status_line("You appear to be at", "Home")
LAST_UPDATE = "Last update"
NO_UPDATE_YET = "none yet"
VERSION = "Version"


def browser_ready(url, password):
    # No full stop at the end: it could be taken for a part of the password.
    return f"{WORKED}. Open {url} and use this password: {password}"


USAGE = ("usage: python3 -m burrow version | health | checkin | first-start | "
         "light --cycles N | watch | status-page | "
         "browser-run browser|viewer | browser-check browser|viewer | "
         "vpn status|exit-on|exit-off|leave | "
         "firewall --lan <name> --vpn <name> | "
         "setup --dir FOLDER --provider CHOICE --key KEY --node-name NAME "
         "--timezone ZONE [--checkin-url URL] --label MAIN|SPARE | "
         "compare record CHOICE NUMBER yes|no NOTE [--taps COUNT] | "
         "compare pick | "
         "update ARCHIVE | go-back | "
         "standin --root FOLDER [--provider CHOICE]")

# The twelve checks used to choose a VPN: a name and what counts as a pass.
CHECK_JOIN_NAME = "Join the second phone"
CHECK_JOIN_RULE = ("A second phone joins and uses Home internet without help "
                   "from a technical person.")
CHECK_HOME_NAME = "Looks like home"
CHECK_HOME_RULE = ("Away from home with Home internet on, every address that "
                   "a checking site shows belongs to the home.")
CHECK_SPEED_NAME = "Speed"
CHECK_SPEED_RULE = ("Video plays without stopping to load. Write the measured "
                    "speed in the note.")
CHECK_SERVER_NAME = "Home to another server and back"
CHECK_SERVER_RULE = ("The phone switches from Home internet to another server "
                     "and back, and each time sites see the expected place.")
CHECK_APP_NAME = "Per-app"
CHECK_APP_RULE = ("A chosen app uses Home internet while another app uses the "
                  "phone's own connection.")
CHECK_OFF_NAME = "Node switched off"
CHECK_OFF_RULE = ("With the home device off, the phone shows that there is no "
                  "connection and does not quietly use another one.")
CHECK_RESTART_NAME = "Node restarted"
CHECK_RESTART_RULE = ("After the home device restarts, Home internet works "
                      "again with nobody touching anything.")
CHECK_WEEK_NAME = "Seven days later"
CHECK_WEEK_RULE = ("Seven days after setup, Home internet still works and "
                   "nobody has had to sign in again.")
CHECK_TV_NAME = "TV app"
CHECK_TV_RULE = "The TV box joins and plays video through Home internet."
CHECK_BROWSER_NAME = "Remote browser, owner only"
CHECK_BROWSER_RULE = ("An owner's device can use the remote browser with the "
                      "password, and any other device is refused.")
CHECK_DEVICES_NAME = "Home devices unreachable"
CHECK_DEVICES_RULE = ("Away from home with Home internet on, no other device "
                      "at home can be opened.")
CHECK_BATTERY_NAME = "Idle battery"
CHECK_BATTERY_RULE = ("With Home internet on and the phone left alone, the "
                      "battery runs down about as slowly as with it off.")


def picked(choice):
    return f"Choice: {choice}"


def undecided(reason):
    return f"Undecided: {reason}."


def reason_neither(first, first_checks, second, second_checks):
    return ("neither choice has passed every must-pass check. "
            f"Not yet passed by {first}: {first_checks}. "
            f"Not yet passed by {second}: {second_checks}")


REASON_TIED = ("both passed every must-pass check, with the same number of "
               "passes and the same number of taps")
REASON_TAPS_UNEVEN = ("both passed every must-pass check with the same number "
                      "of passes, and taps were not counted on the same checks "
                      "for both")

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
FAILED_UPDATE_MISSING = _didnt_work(
    "the update file was not found",
    "Check the name of the file and try again",
)
FAILED_UPDATE_REFUSED = _didnt_work(
    "the update could not be proven genuine, so nothing changed",
    "Get the update and its signature file again and try again",
)
FAILED_UPDATE_UNUSABLE = _didnt_work(
    "the update file is not a proper update, so nothing changed",
    "Get the update again and try again",
)
FAILED_UPDATE_SAME = _didnt_work(
    "this version is already in use", "Choose a different version")
FAILED_UPDATE_REVERTED = _didnt_work(
    "Failed, nothing changed",
    "The old version is still in use. Wait a while, then try again",
)
FAILED_UPDATE_STUCK = _didnt_work(
    "the update failed and the old version could not be put back",
    "Press Go back. If that does not help, use the SPARE card",
)
FAILED_NO_PREVIOUS = _didnt_work(
    "there is no earlier version to go back to", "Keep using this version")
FAILED_GO_BACK = _didnt_work(
    "the earlier version could not be put back", _RESTART)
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


def failed_connection_name(which):
    return _didnt_work(
        f"the {which} connection name must be letters (a-z, A-Z), "
        "digits, '-' or '_'",
        "Correct the name and try again",
    )


FAILED_SAME_CONNECTION = _didnt_work(
    "the lan and vpn connection names must be different",
    "Correct one of them and try again",
)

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
FAILED_BROWSER_COMMAND = _didnt_work(
    "the remote browser is not set up on this device",
    "Ask the person who set it up to fill in the file browser.env",
)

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

# First start.
_PREPARE_AGAIN = "Prepare the card again with the setup tool"

FAILED_SETUP_FILE_MISSING = _didnt_work(
    "the setup file burrow-setup.json is missing", _PREPARE_AGAIN)
FAILED_SETUP_FILE_DAMAGED = _didnt_work(
    "the setup file burrow-setup.json cannot be read", _PREPARE_AGAIN)
FAILED_SETUP_SAVE = _didnt_work("the setup could not be saved", _RESTART)

# The stand-in.
FAILED_STANDIN_FOLDER = _didnt_work(
    "this folder cannot be used for the stand-in",
    "Choose a new folder that you can write to, and try again",
)
FAILED_STANDIN_CHOICE = _didnt_work(
    "there is no VPN choice with that name", "Check the name and try again")
FAILED_STANDIN_OTHER_CHOICE = _didnt_work(
    "this folder is already set up with another VPN choice",
    "Use a new folder",
)

# Health problems.
FAILED_SETUP_UNFINISHED = _didnt_work("setup did not finish", _SET_UP_AGAIN)
FAILED_NOT_SIGNED_IN = _didnt_work(
    "not signed in",
    "Restart the device. If that does not help, set it up again",
)
FAILED_NO_CONNECTION = _didnt_work("no connection", _CHECK_NETWORK)
FAILED_EXIT_OFF = _didnt_work(
    "Home internet is switched off on the box", "Switch it on again")

# The status page, when something is wrong.
FAILED_PRESS_REFUSED = _didnt_work(
    "this did not come from a button on the current page",
    "Open the page again and press the button there",
)
FAILED_NO_PAGE = _didnt_work(
    "there is no page at this address", "Check the address and try again")
FAILED_ACTION = _didnt_work("something went wrong", _RESTART)

# The comparison record.

_RECORD_AGAIN = "Record the check again"

FAILED_RESULT_CHOICE = _didnt_work(
    "there is no VPN choice with that name",
    "Use the same name as in the settings",
)
FAILED_RESULT_NUMBER = _didnt_work(
    "there is no check with that number", "Use a number from 1 to 12")
FAILED_RESULT_ANSWER = _didnt_work(
    "the result must be yes or no", _RECORD_AGAIN)
FAILED_RESULT_NOTE = _didnt_work("the note must be text", _RECORD_AGAIN)
FAILED_RESULT_TAPS = _didnt_work(
    "the number of taps must be a whole number, zero or more", _RECORD_AGAIN)
FAILED_RESULTS_UNREADABLE = _didnt_work(
    "the results file compare.json cannot be read", _RESTART)
FAILED_RESULTS_DAMAGED = _didnt_work(
    "the results file compare.json is damaged",
    "Move the file away and record the checks again",
)
FAILED_RESULTS_SAVE = _didnt_work("the result could not be saved", _RESTART)
