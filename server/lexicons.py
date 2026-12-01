"""Hinglish lexicons — the India wedge. All keyword matching happens on
lower-cased, punctuation-stripped tokens."""

HARD_STOP_WORDS = {
    "ruk", "ruko", "rukja", "rukja", "rukjao", "arre", "wait", "waitwait",
    "stop", "holdon", "sun", "suno", "sunno", "rukr", "excuse", "excuseme",
}
NOISE_WORDS = {
    "hmm", "hmmhmm", "acha", "achha", "achaacha", "achhaachha", "accha",
    "haan", "han", "haanhaan", "ok", "okok", "okay", "okayokay", "theek",
    "theekhai", "sahi", "sahiha", "right", "yes", "yeah", "alright",
}
FRUSTRATION_WORDS = {
    "pagal", "pagalhogaye", "bakwas", "bakwaskarro", "bakwasmatkaro",
    "bewakoof", "bewakoofbana", "useless", "stupid", "nonsense",
    "frustrated", "irritating", "listentonowhere", "sunai",
    "sunainahideraha", "koisuntanahi", "harbaarkuchaur",
}
ESCALATION_ASK_WORDS = {
    "human", "insaan", "insaanagent", "realperson", "realagent",
    "manager", "supervisor", "customercare", "representative",
    "connecthuman", "bologuman",
}
INTENT_WORDS = (  # tuple, priority order: action words outrank object words
    "cancel", "refund", "return", "kyc", "emi", "payment", "loan",
    "insurance", "recharge", "installation", "delivery", "order",
)
# Latin-script Hindi markers used to detect code-mixed turns
HINGLISH_MARKERS = {
    "hai", "nahi", "nahin", "kya", "kar", "karo", "karna", "mujhe", "aap",
    "tum", "yaar", "acha", "achha", "mat", "mera", "meri", "hai?", "raha",
    "rahi", "hoga", "de", "do", "dedo", "chahiye", "theek", "batao",
    "bhejo", "kal", "abhi", "kuch", "wala", "wali", "liye", "usko", "isko",
}

SOUNDS_EN = ["hmm", "go on", "right", "I see"]
SOUNDS_HI = ["acha", "haan", "theek hai", "sahi hai", "achha ji"]

HANDOFF_LINE = (
    "Main aapko turant human agent se connect kar raha hoon. "
    "Aapki poori baat aage transfer kar di hai. Ek minute dijiye."
)

PHONE_GREETING = (
    "Namaste! Main Samvad hoon, aapka AI calling agent. "
    "Bataiye, main aapki kya madad kar sakta hoon?"
)

STOPWORDS = {",", ".", "!", "?", ";", ":", "-", "—", "'", '"'}
