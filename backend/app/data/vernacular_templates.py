from html import escape
from string import Formatter

FALLBACK_LANGUAGE = "en"
REQUIRED_TEMPLATE_FIELDS = ("headline", "banner", "spoken_alert", "family_checklist")

SUPPORTED_LANGUAGES = {
    "en": {"name": "English", "native_name": "English", "bcp47": "en-IN"},
    "hi": {"name": "Hindi", "native_name": "हिन्दी", "bcp47": "hi-IN"},
    "mr": {"name": "Marathi", "native_name": "मराठी", "bcp47": "mr-IN"},
    "ta": {"name": "Tamil", "native_name": "தமிழ்", "bcp47": "ta-IN"},
    "te": {"name": "Telugu", "native_name": "తెలుగు", "bcp47": "te-IN"},
    "bn": {"name": "Bengali", "native_name": "বাংলা", "bcp47": "bn-IN"},
}

VERNACULAR_ADVISORIES = {
    "digital_arrest": {
        "scenario_key": "digital_arrest",
        "risk_level": "critical",
        "templates": {
            "en": {
                "headline": "STOP! 'Digital Arrest' Is a Fake Scam",
                "banner": "Indian Police, CBI, ED, and Customs never arrest anyone on a phone or video call.",
                "spoken_alert": "Warning! Stop immediately. There is no such thing as digital arrest under Indian law. Police or CBI never ask for money or video verification on a call. Hang up right now and dial 1930.",
                "family_checklist": [
                    "Disconnect the phone or WhatsApp video call immediately.",
                    "Do not transfer money to any 'RBI' or 'Court Escrow' account.",
                    "Dial 1930 or inform a family member right away.",
                ],
            },
            "hi": {
                "headline": "रुकिए! 'डिजिटल अरेस्ट' एक झूठा स्कैम है",
                "banner": "पुलिस, CBI, ED या कस्टम्स कभी भी फोन या वीडियो कॉल पर गिरफ्तारी नहीं करते।",
                "spoken_alert": "सावधान! तुरंत रुकिए। भारतीय कानून में डिजिटल अरेस्ट जैसा कुछ नहीं होता। पुलिस या सी बी आई कभी भी कॉल पर पैसे या वीडियो जांच नहीं मांगते। अभी फोन काटें और 1930 पर कॉल करें।",
                "family_checklist": [
                    "फोन या व्हाट्सएप वीडियो कॉल तुरंत काट दें।",
                    "किसी भी 'RBI' या 'कोर्ट खाते' में पैसे ट्रांसफर न करें।",
                    "तुरंत 1930 पर कॉल करें या परिवार के सदस्य को बताएं।",
                ],
            },
            "mr": {
                "headline": "थांबा! 'डिजिटल अरेस्ट' हा पूर्णपणे खोटा सापळा आहे",
                "banner": "पोलीस, CBI, ED किंवा कस्टम्स कधीही फोन किंवा व्हिडिओ कॉलवर अटक करत नाहीत.",
                "spoken_alert": "सावधान! ताबडतोब थांबा. भारतीय कायद्यात डिजिटल अरेस्ट नावाची कोणतीही गोष्ट नाही. पोलीस किंवा सी बी आय कधीही कॉलवर पैसे मागत नाहीत. आत्ताच फोन ठेवा आणि 1930 वर संपर्क साधा.",
                "family_checklist": [
                    "फोन किंवा व्हॉट्सॲप व्हिडिओ कॉल ताबडतोब बंद करा.",
                    "कोणत्याही 'RBI' किंवा 'कोर्ट खात्यात' पैसे पाठवू नका.",
                    "ताबडतोब 1930 वर कॉल करा किंवा कुटुंबातील सदस्याला सांगा.",
                ],
            },
            "ta": {
                "headline": "நிறுத்துங்கள்! 'டிஜிட்டல் கைது' என்பது ஒரு மோசடி",
                "banner": "காவல்துறை, CBI அல்லது சுங்கத்துறை ஒருபோதும் தொலைபேசி அல்லது வீடியோ அழைப்பில் கைது செய்வதில்லை.",
                "spoken_alert": "எச்சரிக்கை! உடனே நிறுத்துங்கள். இந்திய சட்டத்தில் டிஜிட்டல் கைது என்று எதுவும் இல்லை. காவல்துறையோ சிபிஐயோ அழைப்பில் பணம் கேட்க மாட்டார்கள். உடனே அழைப்பைத் துண்டித்து 1930 என்ற எண்ணை அழைக்கவும்.",
                "family_checklist": [
                    "தொலைபேசி அல்லது வாட்ஸ்அப் வீடியோ அழைப்பை உடனே துண்டிக்கவும்.",
                    "எந்த வங்கிக் கணக்கிற்கும் பணம் அனுப்ப வேண்டாம்.",
                    "உடனே 1930-க்கு அழைக்கவும் அல்லது குடும்பத்தினரிடம் தெரிவிக்கவும்.",
                ],
            },
            "te": {
                "headline": "ఆగండి! 'డిజిటల్ అరెస్ట్' అనేది పూర్తిగా మోసం",
                "banner": "పోలీసులు, CBI లేదా కస్టమ్స్ అధికారులు ఎప్పుడూ ఫోన్ లేదా వీడియో కాల్‌లో అరెస్ట్ చేయరు.",
                "spoken_alert": "హెచ్చరిక! వెంటనే ఆగండి. భారత చట్టంలో డిజిటల్ అరెస్ట్ అనేది లేదు. పోలీసులు లేదా సి బి ఐ కాల్‌లో డబ్బు అడగరు. వెంటనే కాల్ కట్ చేసి 1930 కి కాల్ చేయండి.",
                "family_checklist": [
                    "ఫోన్ లేదా వాట్సాప్ వీడియో కాల్‌ను వెంటనే కట్ చేయండి.",
                    "ఏ ఖాతాకు కూడా డబ్బు బదిలీ చేయవద్దు.",
                    "వెంటనే 1930 కు కాల్ చేయండి లేదా కుటుంబ సభ్యులకు చెప్పండి.",
                ],
            },
            "bn": {
                "headline": "থামুন! 'ডিজিটাল অ্যারেস্ট' একটি ভুয়ো প্রতারণা",
                "banner": "পুলিশ, CBI, ED বা কাস্টমস কখনোই ফোন বা ভিডিও কলে কাউকে গ্রেপ্তার করে না।",
                "spoken_alert": "সাবধান! এখনই থামুন। ভারতীয় আইনে ডিজিটাল অ্যারেস্ট বলে কিছু নেই। পুলিশ বা সি বি আই কখনোই কলে টাকা চায় না। এখনই ফোন কাটুন এবং 1930 নম্বরে কল করুন।",
                "family_checklist": [
                    "ফোন বা হোয়াটসঅ্যাপ ভিডিও কল এখনই কেটে দিন।",
                    "কোনো অ্যাকাউন্টে টাকা পাঠাবেন না।",
                    "দ্রুত 1930 নম্বরে কল করুন বা পরিবারের কাউকে জানান।",
                ],
            },
        },
    },
    "upi_collect_pin": {
        "scenario_key": "upi_collect_pin",
        "risk_level": "critical",
        "templates": {
            "en": {
                "headline": "NEVER Enter Your UPI PIN to Receive Money",
                "banner": "A UPI PIN is only used to send money out of your bank account, never to receive refunds or prizes.",
                "spoken_alert": "Warning! Never enter your UPI PIN or scan a QR code to receive money. Entering your PIN will deduct money from your bank account immediately. Cancel the request right now.",
                "family_checklist": [
                    "Decline any incoming UPI collect request immediately.",
                    "Never scan a QR code sent on WhatsApp for cashback or refunds.",
                    "Verify independently before authorizing any payment.",
                ],
            },
            "hi": {
                "headline": "पैसे प्राप्त करने के लिए कभी भी UPI PIN न डालें",
                "banner": "UPI PIN केवल पैसे भेजने के लिए होता है, रिफंड या कैशबैक पाने के लिए नहीं।",
                "spoken_alert": "सावधान! पैसे पाने के लिए कभी भी अपना यू पी आई पिन न डालें और न ही क्यू आर कोड स्कैन करें। पिन डालने से आपके खाते से पैसे कट जाएंगे। इस रिक्वेस्ट को अभी रद्द करें।",
                "family_checklist": [
                    "किसी भी अनजान UPI कलेक्ट रिक्वेस्ट को तुरंत अस्वीकार करें।",
                    "रिफंड या इनाम के लिए भेजे गए QR कोड को स्कैन न करें।",
                    "अपने बैंक ऐप में लाभार्थी का नाम ध्यान से जांचें।",
                ],
            },
            "mr": {
                "headline": "पैसे मिळवण्यासाठी कधीही UPI PIN टाकू नका",
                "banner": "UPI PIN फक्त पैसे पाठवण्यासाठी असतो, रिफंड किंवा बक्षीस मिळवण्यासाठी नाही.",
                "spoken_alert": "सावधान! पैसे मिळवण्यासाठी कधीही तुमचा यू पी आय पिन टाकू नका किंवा क्यू आर कोड स्कॅन करू नका. पिन टाकल्यास तुमच्या खात्यातून पैसे वजा होतील. ही विनंती आत्ताच रद्द करा.",
                "family_checklist": [
                    "कोणतीही अनोळखी UPI कलेक्ट विनंती ताबडतोब नाकारा.",
                    "रिफंडसाठी व्हॉट्सॲपवर आलेला QR कोड स्कॅन करू नका.",
                    "कोणतेही पेमेंट करण्यापूर्वी कुटुंबाशी खात्री करा.",
                ],
            },
            "ta": {
                "headline": "பணம் பெறுவதற்கு ஒருபோதும் UPI PIN உள்ளிடாதீர்கள்",
                "banner": "UPI PIN என்பது பணம் அனுப்ப மட்டுமே; பணம் பெற பின் எண் தேவையில்லை.",
                "spoken_alert": "எச்சரிக்கை! பணம் பெறுவதற்காக ஒருபோதும் உங்கள் யுபிஐ பின் எண்ணை உள்ளிடாதீர்கள். பின் எண்ணை உள்ளிட்டால் உங்கள் வங்கிக் கணக்கிலிருந்து பணம் எடுக்கப்படும். உடனே ரத்து செய்யவும்.",
                "family_checklist": [
                    "தெரியாத UPI பணம் கேட்கும் கோரிக்கையை உடனே நிராகரிக்கவும்.",
                    "பணம் திரும்பப் பெற QR குறியீட்டை ஸ்கேன் செய்யாதீர்கள்.",
                    "உடனே குடும்பத்தினரிடம் ஆலோசிக்கவும்.",
                ],
            },
            "te": {
                "headline": "డబ్బు అందుకోవడానికి ఎప్పుడూ UPI PIN ఎంటర్ చేయవద్దు",
                "banner": "UPI PIN కేవలం డబ్బు పంపడానికి మాత్రమే; రీఫండ్ రావడానికి పిన్ అవసరం లేదు.",
                "spoken_alert": "హెచ్చరిక! డబ్బు అందుకోవడానికి ఎప్పుడూ మీ యు పి ఐ పిన్ ఎంటర్ చేయవద్దు. పిన్ ఎంటర్ చేస్తే మీ ఖాతా నుండి డబ్బు కట్ అవుతుంది. వెంటనే క్యాన్సిల్ చేయండి.",
                "family_checklist": [
                    "తెలియని UPI కలెక్ట్ రిక్వెస్ట్‌ను వెంటనే తిరస్కరించండి.",
                    "రీఫండ్ కోసం పంపిన QR కోడ్‌ను స్కాన్ చేయవద్దు.",
                    "వెంటనే కుటుంబ సభ్యులతో మాట్లాడండి.",
                ],
            },
            "bn": {
                "headline": "টাকা পাওয়ার জন্য কখনোই UPI PIN দেবেন না",
                "banner": "UPI PIN শুধুমাত্র টাকা পাঠানোর জন্য, রিফান্ড বা পুরস্কার পাওয়ার জন্য নয়।",
                "spoken_alert": "সাবধান! টাকা পাওয়ার জন্য কখনোই আপনার ইউ পি আই পিন দেবেন না বা কিউ আর কোড স্ক্যান করবেন না। পিন দিলে আপনার অ্যাকাউন্ট থেকে টাকা কেটে যাবে। এখনই বাতিল করুন।",
                "family_checklist": [
                    "অজানা কোনো UPI কালেক্ট অনুরোধ এখনই বাতিল করুন।",
                    "রিফান্ডের জন্য পাঠানো QR কোড স্ক্যান করবেন না।",
                    "পরিবারের সদস্যদের সাথে কথা বলুন।",
                ],
            },
        },
    },
    "remote_screen_share": {
        "scenario_key": "remote_screen_share",
        "risk_level": "critical",
        "templates": {
            "en": {
                "headline": "DO NOT Share Your Screen or Install AnyDesk / QuickSupport",
                "banner": "Screen sharing lets scammers see your SMS OTPs and empty your bank account.",
                "spoken_alert": "Danger! Do not share your phone screen and do not install AnyDesk or QuickSupport. Scammers can see your bank password and OTP. Hang up the call and turn off mobile data immediately.",
                "family_checklist": [
                    "Hang up the call and switch on Airplane Mode right away.",
                    "Never read out a 9-digit screen-share code to any caller.",
                    "Uninstall AnyDesk, QuickSupport, or RustDesk immediately.",
                ],
            },
            "hi": {
                "headline": "अपनी स्क्रीन शेयर न करें और AnyDesk ऐप इंस्टॉल न करें",
                "banner": "स्क्रीन शेयर करने से ठग आपके SMS OTP देख सकते हैं और बैंक खाता खाली कर सकते हैं।",
                "spoken_alert": "खतरा! अपनी फोन स्क्रीन शेयर न करें और एनीडेस्क या क्विकसपोर्ट ऐप इंस्टॉल न करें। ठग आपके ओटीपी देख सकते हैं। अभी फोन काटें और मोबाइल डेटा बंद करें।",
                "family_checklist": [
                    "फोन काटें और तुरंत एयरप्लेन मोड चालू करें।",
                    "किसी भी कॉलर को 9 अंकों का स्क्रीन कोड न बताएं।",
                    "AnyDesk या QuickSupport ऐप तुरंत अनइंस्टॉल करें।",
                ],
            },
            "mr": {
                "headline": "स्क्रीन शेअर करू नका आणि AnyDesk ॲप इन्स्टॉल करू नका",
                "banner": "स्क्रीन शेअर केल्यास फसवणूक करणारे तुमचे SMS OTP पाहू शकतात.",
                "spoken_alert": "धोका! तुमची फोन स्क्रीन शेअर करू नका आणि एनीडेस्क किंवा क्विकसपोर्ट ॲप इन्स्टॉल करू नका. आत्ताच फोन ठेवा आणि मोबाईल डेटा बंद करा.",
                "family_checklist": [
                    "फोन ठेवा आणि ताबडतोब एअरप्लेन मोड चालू करा.",
                    "कोणालाही 9 अंकी स्क्रीन कोड सांगू नका.",
                    "AnyDesk किंवा QuickSupport ॲप ताबडतोब काढून टाका.",
                ],
            },
            "ta": {
                "headline": "திரையைப் பகிராதீர்கள்; AnyDesk செயலியை நிறுவாதீர்கள்",
                "banner": "திரையைப் பகிர்ந்தால் மோசடியாளர்கள் உங்கள் வங்கி OTP-ஐப் பார்க்க முடியும்.",
                "spoken_alert": "ஆபத்து! உங்கள் தொலைபேசி திரையைப் பகிராதீர்கள் மற்றும் எனிடெஸ்க் செயலியை நிறுவாதீர்கள். உடனே அழைப்பைத் துண்டித்து இணையத்தை அணைக்கவும்.",
                "family_checklist": [
                    "அழைப்பைத் துண்டித்து உடனே ஏர்பிளேன் மோடை இயக்கவும்.",
                    "9 இலக்க குறியீட்டை யாரிடமும் சொல்லாதீர்கள்.",
                    "AnyDesk செயலியை உடனே நீக்கவும்.",
                ],
            },
            "te": {
                "headline": "మీ స్క్రీన్ షేర్ చేయవద్దు; AnyDesk యాప్ ఇన్‌స్టాల్ చేయవద్దు",
                "banner": "స్క్రీన్ షేర్ చేస్తే మోసగాళ్లు మీ బ్యాంక్ OTP లను చూడగలరు.",
                "spoken_alert": "ప్రమాదం! మీ ఫోన్ స్క్రీన్ షేర్ చేయవద్దు మరియు ఎనీడెస్క్ యాప్ ఇన్‌స్టాల్ చేయవద్దు. వెంటనే కాల్ కట్ చేసి మొబైల్ డేటా ఆఫ్ చేయండి.",
                "family_checklist": [
                    "కాల్ కట్ చేసి వెంటనే ఎయిర్‌ప్లేన్ మోడ్ ఆన్ చేయండి.",
                    "9 అంకెల స్క్రీన్ కోడ్ ఎవరికీ చెప్పవద్దు.",
                    "AnyDesk యాప్‌ను వెంటనే అన్‌ఇన్‌స్టాల్ చేయండి.",
                ],
            },
            "bn": {
                "headline": "স্ক্রিন শেয়ার করবেন না এবং AnyDesk অ্যাপ ইনস্টল করবেন না",
                "banner": "স্ক্রিন শেয়ার করলে প্রতারকরা আপনার SMS OTP দেখতে পাবে।",
                "spoken_alert": "বিপদ! আপনার ফোনের স্ক্রিন শেয়ার করবেন না এবং এনিডেস্ক অ্যাপ ইনস্টল করবেন না। এখনই ফোন কাটুন এবং মোবাইল ডেটা বন্ধ করুন।",
                "family_checklist": [
                    "ফোন কেটে এখনই এয়ারপ্লেন মোড চালু করুন।",
                    "কাউকে ৯ সংখ্যার স্ক্রিন কোড বলবেন না।",
                    "AnyDesk অ্যাপ এখনই আনইনস্টল করুন।",
                ],
            },
        },
    },
}


class _SafeFormatDict(dict):
    def __init__(self, values: dict[str, str], missing: list[str]) -> None:
        super().__init__(values)
        self._missing = missing

    def __missing__(self, key: str) -> str:
        if key not in self._missing:
            self._missing.append(key)
        return "{" + key + "}"


def extract_placeholders(text: str) -> set[str]:
    """Extract format placeholder field names and raise ValueError on malformed braces."""
    placeholders: set[str] = set()
    formatter = Formatter()
    for _, field_name, _, _ in formatter.parse(text):
        if field_name is not None:
            if not field_name or not field_name.isidentifier():
                raise ValueError(f"Invalid placeholder '{{{field_name}}}' in template")
            placeholders.add(field_name)
    return placeholders


def _collect_template_placeholders(template: dict) -> set[str]:
    found: set[str] = set()
    for field in ("headline", "banner", "spoken_alert"):
        val = template.get(field)
        if isinstance(val, str):
            found.update(extract_placeholders(val))
    checklist = template.get("family_checklist")
    if isinstance(checklist, list):
        for item in checklist:
            if isinstance(item, str):
                found.update(extract_placeholders(item))
    return found


def validate_template_entry(
    template: dict,
    *,
    required_fields: tuple[str, ...] = REQUIRED_TEMPLATE_FIELDS,
    expected_placeholders: set[str] | None = None,
) -> list[str]:
    """Validate required fields, format syntax, and optional placeholder parity."""
    errors: list[str] = []
    if not isinstance(template, dict):
        return ["Template must be a dictionary"]

    for field in required_fields:
        if field not in template:
            errors.append(f"Missing required field '{field}'")
            continue
        value = template[field]
        if field == "family_checklist":
            if not isinstance(value, list) or not value:
                errors.append("Field 'family_checklist' must be a non-empty list")
                continue
            for idx, item in enumerate(value):
                if not isinstance(item, str) or not item.strip():
                    errors.append(f"Checklist item {idx} must be a non-empty string")
                    continue
                try:
                    extract_placeholders(item)
                except ValueError as exc:
                    errors.append(f"Checklist item {idx}: {exc}")
        else:
            if not isinstance(value, str) or not value.strip():
                errors.append(f"Field '{field}' must be a non-empty string")
                continue
            try:
                extract_placeholders(value)
            except ValueError as exc:
                errors.append(f"Field '{field}': {exc}")

    if expected_placeholders is not None and not errors:
        actual = _collect_template_placeholders(template)
        missing = sorted(expected_placeholders - actual)
        extra = sorted(actual - expected_placeholders)
        if missing:
            errors.append(f"Missing placeholders: {', '.join(missing)}")
        if extra:
            errors.append(f"Unexpected placeholders: {', '.join(extra)}")

    return errors


def validate_all_templates(
    advisories: dict | None = None,
    supported_languages: dict | None = None,
) -> dict:
    """Validate every scenario/locale template and enforce placeholder parity with English."""
    target_advisories = advisories if advisories is not None else VERNACULAR_ADVISORIES
    target_languages = supported_languages if supported_languages is not None else SUPPORTED_LANGUAGES

    errors: list[dict] = []
    placeholder_map: dict[str, list[str]] = {}

    for scenario_key, group in target_advisories.items():
        templates = group.get("templates", {}) if isinstance(group, dict) else {}
        base_template = templates.get(FALLBACK_LANGUAGE)
        base_errors = validate_template_entry(base_template)
        if base_errors:
            errors.append(
                {
                    "scenario": scenario_key,
                    "lang": FALLBACK_LANGUAGE,
                    "errors": base_errors,
                }
            )
            expected_placeholders: set[str] | None = None
        else:
            expected_placeholders = _collect_template_placeholders(base_template)
            placeholder_map[scenario_key] = sorted(expected_placeholders)

        for lang_code in target_languages:
            if lang_code == FALLBACK_LANGUAGE:
                continue
            tpl = templates.get(lang_code)
            if tpl is None:
                errors.append(
                    {
                        "scenario": scenario_key,
                        "lang": lang_code,
                        "errors": [f"Missing template for locale '{lang_code}'"],
                    }
                )
                continue
            tpl_errors = validate_template_entry(
                tpl, expected_placeholders=expected_placeholders
            )
            if tpl_errors:
                errors.append(
                    {
                        "scenario": scenario_key,
                        "lang": lang_code,
                        "errors": tpl_errors,
                    }
                )

    return {
        "valid": len(errors) == 0,
        "fallback_language": FALLBACK_LANGUAGE,
        "scenarios_checked": len(target_advisories),
        "languages_checked": len(target_languages),
        "errors": errors,
        "placeholder_map": placeholder_map,
    }


def _interpolate_safely(text: str, safe_values: dict[str, str], missing: list[str]) -> str:
    return text.format_map(_SafeFormatDict(safe_values, missing))


def render_template_safely(
    template: dict,
    variables: dict | None = None,
) -> tuple[dict, list[str]]:
    """Render a vernacular template with HTML-escaped user variables and missing-key tracking."""
    safe_values = {
        str(k): escape(str(v), quote=True)
        for k, v in (variables or {}).items()
    }
    missing: list[str] = []
    rendered = {
        "headline": _interpolate_safely(template["headline"], safe_values, missing),
        "banner": _interpolate_safely(template["banner"], safe_values, missing),
        "spoken_alert": _interpolate_safely(template["spoken_alert"], safe_values, missing),
        "family_checklist": [
            _interpolate_safely(item, safe_values, missing)
            for item in template["family_checklist"]
        ],
    }
    return rendered, missing


def resolve_vernacular_advisory(
    scenario: str,
    lang: str = FALLBACK_LANGUAGE,
    variables: dict | None = None,
    *,
    advisories: dict | None = None,
    supported_languages: dict | None = None,
) -> dict:
    """Resolve and safely render a vernacular advisory with deterministic English fallback."""
    target_advisories = advisories if advisories is not None else VERNACULAR_ADVISORIES
    target_languages = supported_languages if supported_languages is not None else SUPPORTED_LANGUAGES

    sc_key = (scenario or "digital_arrest").strip().lower()
    requested_lang = (lang or FALLBACK_LANGUAGE).strip().lower()

    advisory_group = target_advisories.get(sc_key)
    if not advisory_group:
        raise KeyError(
            f"Unknown advisory scenario '{sc_key}'. Available: {', '.join(target_advisories.keys())}"
        )

    templates = advisory_group.get("templates", {})
    base_template = templates.get(FALLBACK_LANGUAGE)
    base_placeholders = (
        _collect_template_placeholders(base_template)
        if base_template and not validate_template_entry(base_template)
        else None
    )

    fallback_used = False
    fallback_reason: str | None = None
    active_lang = requested_lang

    if requested_lang not in target_languages:
        active_lang = FALLBACK_LANGUAGE
        fallback_used = True
        fallback_reason = "unsupported_language"
    else:
        candidate = templates.get(requested_lang)
        if candidate is None:
            active_lang = FALLBACK_LANGUAGE
            fallback_used = True
            fallback_reason = "missing_template"
        else:
            tpl_errors = validate_template_entry(
                candidate, expected_placeholders=base_placeholders
            )
            if tpl_errors:
                active_lang = FALLBACK_LANGUAGE
                fallback_used = True
                fallback_reason = "invalid_template"

    selected_template = templates[active_lang]
    rendered, missing_vars = render_template_safely(selected_template, variables=variables)

    return {
        "scenario_key": sc_key,
        "risk_level": advisory_group["risk_level"],
        "requested_language": requested_lang,
        "fallback_used": fallback_used,
        "fallback_reason": fallback_reason,
        "missing_variables": missing_vars,
        "language": {
            "code": active_lang,
            **target_languages[active_lang],
        },
        "advisory": rendered,
    }