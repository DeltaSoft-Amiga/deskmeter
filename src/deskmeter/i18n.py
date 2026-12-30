"""Tiny translation table. Add a language by adding a dict below."""

import locale
import os

_TABLES = {
    "el": {
        # menu
        "Lock position": "Κλείδωμα θέσης",
        "Indicators": "Ενδείξεις",
        "Show": "Εμφάνιση",
        "Theme": "Θέμα",
        "Size": "Μέγεθος",
        "Background opacity": "Αδιαφάνεια φόντου",
        "Layer": "Επίπεδο",
        "Below windows": "Κάτω από τα παράθυρα",
        "Normal": "Κανονικό",
        "Above windows": "Πάνω από τα παράθυρα",
        "Monitors": "Οθόνες",
        "Placement": "Τοποθέτηση",
        "Show this widget on these monitors:": "Εμφάνιση του widget σε αυτές τις οθόνες:",
        "Show on all workspaces": "Εμφάνιση σε όλους τους χώρους εργασίας",
        "primary": "κύρια",
        "Update interval": "Συχνότητα ανανέωσης",
        "Battery update": "Ανανέωση μπαταρίας", "Same as the others": "Όπως οι υπόλοιπες",
        "Start at login": "Εκκίνηση κατά τη σύνδεση",
        "Quit": "Έξοδος",
        "Network": "Δίκτυο",
        "Weather": "Καιρός",
        "Graphics card": "Κάρτα γραφικών",
        "Automatic": "Αυτόματα",
        "Intel GPU usage needs permission (see README)":
            "Η χρήση Intel GPU θέλει άδεια (δες το README)",
        # styles
        "Graph": "Γράφημα",
        "Bar": "Μπάρα",
        "Ring": "Δακτύλιος",
        "Gauge": "Όργανο με βελόνα",
        "Card": "Κάρτα",
        "Forecast": "Πρόγνωση",
        # themes
        "Midnight": "Μεσάνυχτα",
        "Light": "Φωτεινό",
        "Glass": "Γυαλί",
        "Neon": "Νέον",
        "Phosphor": "Φώσφορος",
        "Sunset": "Ηλιοβασίλεμα",
        # widget labels
        "NET": "ΔΙΚΤΥΟ",
        "AUDIO": "ΗΧΟΣ",
        "WEATHER": "ΚΑΙΡΟΣ",
        "unavailable": "μη διαθέσιμο",
        "updating…": "ενημέρωση…",
        "H": "Μ",
        "L": "Ε",
        # weather conditions
        "Clear": "Αίθριος",
        "Partly cloudy": "Λίγα σύννεφα",
        "Cloudy": "Συννεφιά",
        "Fog": "Ομίχλη",
        "Drizzle": "Ψιχάλα",
        "Rain": "Βροχή",
        "Snow": "Χιόνι",
        "Thunderstorm": "Καταιγίδα",
        "Mon": "Δευ", "Tue": "Τρι", "Wed": "Τετ", "Thu": "Πεμ",
        "Fri": "Παρ", "Sat": "Σαβ", "Sun": "Κυρ",
        # weather dialog
        "Weather source": "Πηγή καιρού",
        "API key": "Κλειδί API",
        "Get a free API key": "Πάρε δωρεάν κλειδί API",
        "Location": "Τοποθεσία",
        "City name": "Όνομα πόλης",
        "Search": "Αναζήτηση",
        "Searching…": "Αναζήτηση…",
        "No places found": "Δεν βρέθηκαν τοποθεσίες",
        "Units": "Μονάδες",
        "Metric (°C, km/h)": "Μετρικό (°C, km/h)",
        "Imperial (°F, mph)": "Αγγλοσαξονικό (°F, mph)",
        "Refresh every (minutes)": "Ανανέωση κάθε (λεπτά)",
        "Choose a location first.": "Διάλεξε πρώτα τοποθεσία.",
        "This source needs an API key.": "Αυτή η πηγή χρειάζεται κλειδί API.",
        "Your location is sent (rounded to about 1 km) to the source you choose.":
            "Η τοποθεσία σου (στρογγυλεμένη στο ~1 km) στέλνεται στην πηγή που διαλέγεις.",
        # --- indicators, styles, widget text
        "Clock": "Ρολόι", "CPU cores": "Πυρήνες CPU", "Disks": "Δίσκοι",
        "Disk health (SMART)": "Υγεία δίσκων (SMART)", "Battery": "Μπαταρία",
        "Fans": "Ανεμιστήρες", "Top processes": "Κορυφαίες διεργασίες",
        "System info": "Πληροφορίες συστήματος", "Now playing": "Τώρα παίζει",
        "Audio level": "Στάθμη ήχου",
        "Digital": "Ψηφιακό", "Analog": "Αναλογικό", "Columns": "Στήλες",
        "Heat map": "Θερμικός χάρτης", "List": "Λίστα", "By CPU": "Κατά CPU",
        "By memory": "Κατά μνήμη",
        "CLOCK": "ΡΟΛΟΪ", "CORES": "ΠΥΡΗΝΕΣ", "DISKS": "ΔΙΣΚΟΙ", "DISK HEALTH": "ΥΓΕΙΑ ΔΙΣΚΩΝ",
        "BATTERY": "ΜΠΑΤΑΡΙΑ", "FANS": "ΑΝΕΜΙΣΤΗΡΕΣ", "TOP PROCESSES": "ΔΙΕΡΓΑΣΙΕΣ",
        "SYSTEM": "ΣΥΣΤΗΜΑ", "NOW PLAYING": "ΤΩΡΑ ΠΑΙΖΕΙ",
        "OK": "OK", "Warning": "Προσοχή", "Failing": "Βλάβη",
        "{0} threads · avg {1:.0f}%": "{0} νήματα · μ.ό. {1:.0f}%",
        "no disks": "δεν υπάρχουν δίσκοι", "free": "ελεύθερα",
        "reading…": "ανάγνωση…", "no SMART-capable drives": "κανένας δίσκος με SMART",
        "{0} drives healthy": "{0} δίσκοι υγιείς",
        "{0} of {1} need attention": "{0} από {1} θέλουν προσοχή",
        "{0} h on": "{0} ώρες λειτουργίας", "{0}% worn": "φθορά {0}%",
        "by CPU": "κατά CPU", "by memory": "κατά μνήμη",
        "System": "Σύστημα", "Kernel": "Πυρήνας", "Uptime": "Χρόνος λειτουργίας",
        "Load": "Φορτίο", "up {0}": "ενεργό {0}", "load {0}": "φορτίο {0}",
        "Nothing playing": "Δεν παίζει τίποτα",
        "charging": "φορτίζει", "full": "γεμάτη", "on battery": "σε μπαταρία",
        "not charging": "δεν φορτίζει", "plugged in": "στο ρεύμα",
        "{0} left": "ακόμη {0}", "rain {0}%": "βροχή {0}%",
        "Right-click → Settings…": "Δεξί κλικ → Ρυθμίσεις…",
        "Right-click → Settings… → Weather": "Δεξί κλικ → Ρυθμίσεις… → Καιρός",
        "Monday": "Δευτέρα", "Tuesday": "Τρίτη", "Wednesday": "Τετάρτη",
        "Thursday": "Πέμπτη", "Friday": "Παρασκευή", "Saturday": "Σάββατο",
        "Sunday": "Κυριακή",
        "January": "Ιανουαρίου", "February": "Φεβρουαρίου", "March": "Μαρτίου",
        "April": "Απριλίου", "May": "Μαΐου", "June": "Ιουνίου", "July": "Ιουλίου",
        "August": "Αυγούστου", "September": "Σεπτεμβρίου", "October": "Οκτωβρίου",
        "November": "Νοεμβρίου", "December": "Δεκεμβρίου",
        "Jan": "Ιαν", "Feb": "Φεβ", "Mar": "Μαρ", "Apr": "Απρ", "Jun": "Ιουν",
        "Jul": "Ιουλ", "Aug": "Αυγ", "Sep": "Σεπ", "Oct": "Οκτ", "Nov": "Νοε", "Dec": "Δεκ",
        # --- menu
        "Settings…": "Ρυθμίσεις…", "New widget": "Νέο widget",
        "Remove this widget": "Αφαίρεση αυτού του widget",
        "Remove this widget?": "Να αφαιρεθεί αυτό το widget;",
        # --- settings window
        "DeskMeter settings": "Ρυθμίσεις DeskMeter", "Widget": "Widget",
        "General": "Γενικά", "Alerts": "Ειδοποιήσεις", "Widget {0}": "Widget {0}",
        "Tick what to show, in the order you want it; arrows change the order.":
            "Τσέκαρε ό,τι θέλεις να εμφανίζεται, με τη σειρά που το θέλεις· τα βέλη αλλάζουν τη σειρά.",
        "(not on this computer)": "(δεν υπάρχει σε αυτόν τον υπολογιστή)",
        "Look": "Εμφάνιση", "Language": "Γλώσσα", "24-hour clock": "Ρολόι 24 ωρών",
        "Apply": "Εφαρμογή", "Saved.": "Αποθηκεύτηκε.",
        "Show desktop notifications": "Εμφάνιση ειδοποιήσεων επιφάνειας εργασίας",
        "The indicator concerned also turns red on the widget while an alert is active.":
            "Όσο μια ειδοποίηση είναι ενεργή, η αντίστοιχη ένδειξη γίνεται κόκκινη.",
        "CPU temperature above": "Θερμοκρασία CPU πάνω από",
        "GPU temperature above": "Θερμοκρασία GPU πάνω από",
        "Memory use above": "Χρήση μνήμης πάνω από",
        "A disk fuller than": "Δίσκος γεμάτος πάνω από",
        "Battery below": "Μπαταρία κάτω από",
        "Disk health (SMART) problems": "Προβλήματα υγείας δίσκων (SMART)",
        "Rain chance in the next 3 hours above":
            "Πιθανότητα βροχής τις επόμενες 3 ώρες πάνω από",
        "The rain alert needs a weather location (Weather tab).":
            "Η ειδοποίηση βροχής θέλει τοποθεσία καιρού (καρτέλα Καιρός).",
        "Send a test notification": "Αποστολή δοκιμαστικής ειδοποίησης",
        "Notifications work.": "Οι ειδοποιήσεις λειτουργούν.",
        "Filesystems": "Συστήματα αρχείων",
        "Show every disk automatically": "Αυτόματη εμφάνιση όλων των δίσκων",
        "Read through udisks2: no administrator rights needed. A short self-test takes "
        "about two minutes and asks for your password.":
            "Διαβάζονται μέσω udisks2, χωρίς δικαιώματα διαχειριστή. Ένα σύντομο self-test "
            "διαρκεί περίπου δύο λεπτά και ζητά τον κωδικό σου.",
        "hard disk": "σκληρός δίσκος", "last self-test: {0}": "τελευταίο self-test: {0}",
        "Run a short self-test": "Εκτέλεση σύντομου self-test",
        "Starting…": "Εκκίνηση…",
        "Self-test started. Read the result again in a few minutes.":
            "Το self-test ξεκίνησε. Διάβασε ξανά το αποτέλεσμα σε λίγα λεπτά.",
        "Read SMART data again": "Ανάγνωση SMART ξανά",
        # --- notifications
        "CPU is hot": "Η CPU ζεσταίνεται", "GPU is hot": "Η GPU ζεσταίνεται",
        "CPU temperature is {0:.0f} °C.": "Η θερμοκρασία της CPU είναι {0:.0f} °C.",
        "GPU temperature is {0:.0f} °C.": "Η θερμοκρασία της GPU είναι {0:.0f} °C.",
        "Memory almost full": "Η μνήμη σχεδόν γέμισε",
        "{0:.0f}% of RAM is in use.": "Χρησιμοποιείται το {0:.0f}% της RAM.",
        "Disk almost full": "Ο δίσκος σχεδόν γέμισε",
        "{0} is {1:.0f}% full.": "Το {0} είναι γεμάτο κατά {1:.0f}%.",
        "Battery low": "Χαμηλή μπαταρία", "Battery is at {0:.0f}%.": "Η μπαταρία είναι στο {0:.0f}%.",
        "Disk failing: {0}": "Βλάβη δίσκου: {0}", "Disk warning: {0}": "Προσοχή δίσκος: {0}",
        "Rain expected": "Έρχεται βροχή", "now": "τώρα",
        "in about {0} h": "σε περίπου {0} ώρες",
        "{0}% chance of rain {1}.": "Πιθανότητα βροχής {0}% {1}.",
    },
}


LANGUAGES = {"en": "English", "el": "Ελληνικά", "system": "System default"}


def _system_language():
    for var in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        value = os.environ.get(var)
        if value:
            return value.split(":")[0][:2].lower()
    lang = locale.getlocale()[0] or ""
    return lang[:2].lower()


_current = "en"
_table = {}


def set_language(code):
    """code: 'en', 'el', ... or 'system' to follow the desktop's language."""
    global _current, _table
    if code == "system":
        code = _system_language()
    _current = code if code in _TABLES or code == "en" else "en"
    _table = _TABLES.get(_current, {})


def current():
    return _current


def _(text):
    return _table.get(text, text)
