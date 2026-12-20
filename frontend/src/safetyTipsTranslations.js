const emergency = {
  "disconnect-now": [
    "कॉल तुरंत काट दें",
    "संदिग्ध कॉल काट दें। CBI या पुलिस अधिकारी बनकर बात करने वाले अनजान लोगों पर भरोसा न करें।",
    "कॉल काटें और किसी भी लिंक या निर्देश का पालन न करें।",
    "अभी (0 मिनट)",
    "कॉल काटें"
  ],
  "never-enter-pin": [
    "किसी के साथ UPI PIN साझा न करें",
    "UPI PIN केवल भुगतान करने के लिए दर्ज किया जाता है। पैसे प्राप्त करने के लिए PIN या QR स्कैन करने की जरूरत नहीं होती।",
    "किसी अनजान QR कोड को स्कैन न करें और अपना PIN किसी के साथ साझा न करें।",
    "तुरंत",
    "PIN सुरक्षित रखें"
  ],
  "block-and-freeze": [
    "बैंक खाते और कार्ड को ब्लॉक करें",
    "यदि कार्ड, CVV या बैंक की जानकारी साझा हो गई है, तो तुरंत बैंक से संपर्क करके खाते और कार्ड को सुरक्षित करें।",
    "बैंक के आधिकारिक नंबर पर संपर्क करें और खाते या कार्ड को ब्लॉक करवाएं।",
    "5 मिनट के भीतर",
    "खाता ब्लॉक करें"
  ],
  "call-1930": [
    "राष्ट्रीय हेल्पलाइन 1930 पर कॉल करें",
    "यदि आपके साथ वित्तीय धोखाधड़ी हुई है, तो तुरंत 1930 पर शिकायत दर्ज करें।",
    "शिकायत के लिए UTR नंबर, लेनदेन का विवरण और संदिग्ध UPI ID तैयार रखें।",
    "तुरंत (2-3 मिनट के भीतर)",
    "1930 पर कॉल करें"
  ],
  "preserve-evidence": [
    "सभी डिजिटल सबूत सुरक्षित रखें",
    "संदिग्ध कॉल, SMS, स्क्रीनशॉट और लेनदेन के रिकॉर्ड सुरक्षित रखें।",
    "संदेश, फोन नंबर, UTR और अन्य संबंधित जानकारी को न मिटाएं।",
    "शिकायत दर्ज करने से पहले",
    "सबूत सुरक्षित रखें"
  ]
};

const categories = {
  calls: {
    name: "कॉल और फोन धोखाधड़ी",
    shortName: "कॉल",
    summary: "नकली अधिकारी, धमकी भरी कॉल और फोन पर होने वाली धोखाधड़ी से बचें।",
    rules: [
      ["किसी अनजान कॉलर को OTP या निजी जानकारी न दें।", "धोखेबाज पुलिस या सरकारी अधिकारी बनकर जानकारी मांग सकते हैं।"],
      ["किसी के कहने पर स्क्रीन शेयरिंग ऐप इंस्टॉल न करें।", "ऐसे ऐप से धोखेबाज आपके फोन और निजी जानकारी तक पहुंच सकते हैं।"]
    ],
    tips: [
      "CBI, पुलिस या बैंक अधिकारी बनकर आने वाली संदिग्ध कॉल पर भरोसा न करें।",
      "अनजान नंबर से आए निर्देशों पर पैसे ट्रांसफर न करें।",
      "किसी भी IVR कॉल पर अपना OTP या PIN साझा न करें।",
      "संदिग्ध कॉल और नंबर की शिकायत आधिकारिक माध्यम से करें।"
    ]
  },
  messages: {
    name: "SMS और मैसेज धोखाधड़ी",
    shortName: "मैसेज",
    summary: "फर्जी SMS, APK फाइल और संदिग्ध लिंक से होने वाली धोखाधड़ी से बचें।",
    rules: [
      ["अनजान SMS में दिए गए लिंक पर क्लिक न करें।", "फर्जी लिंक आपको नकली वेबसाइट पर ले जाकर OTP या बैंक जानकारी चुरा सकते हैं।"],
      ["WhatsApp या Telegram पर मिली अनजान APK फाइल इंस्टॉल न करें।", "नकली APK आपके फोन का डेटा और निजी जानकारी चुरा सकती है।"]
    ],
    tips: [
      "संदिग्ध SMS में दिए गए लिंक को खोलने से बचें।",
      "URL की वर्तनी और वेबसाइट का आधिकारिक डोमेन जांचें।",
      "अनजान स्रोतों से आए ऐप या फाइल डाउनलोड न करें।",
      "संदिग्ध SMS की शिकायत 1909 या आधिकारिक Chakshu सेवा पर करें।"
    ]
  },
  payments: {
    name: "भुगतान और UPI धोखाधड़ी",
    shortName: "भुगतान",
    summary: "फर्जी QR कोड, भुगतान अनुरोध और अनधिकृत लेनदेन से सुरक्षित रहें।",
    rules: [
      ["पैसे प्राप्त करने के लिए UPI PIN दर्ज न करें।", "UPI PIN दर्ज करने से आपके खाते से पैसे कट सकते हैं।"],
      ["अनजान व्यक्ति के कहने पर AnyDesk या TeamViewer इंस्टॉल न करें।", "रिमोट एक्सेस ऐप से कोई दूसरा व्यक्ति आपके फोन को नियंत्रित कर सकता है।"]
    ],
    tips: [
      "भुगतान करने से पहले UPI प्राप्तकर्ता का नाम जांचें।",
      "पैसे भेजने से पहले राशि और प्राप्तकर्ता की पुष्टि करें।",
      "संदिग्ध लेनदेन होने पर तुरंत बैंक से संपर्क करें।",
      "ऑनलाइन मार्केटप्लेस पर अनजान QR कोड स्कैन न करें।"
    ]
  },
  accounts: {
    name: "खाता और पहचान सुरक्षा",
    shortName: "खाता",
    summary: "बैंक खाते, निजी जानकारी और SIM स्वैप धोखाधड़ी से सुरक्षित रहें।",
    rules: [
      ["किसी के साथ OTP या पासवर्ड साझा न करें।", "धोखेबाज OTP का उपयोग आपके खाते तक पहुंचने के लिए कर सकते हैं।"],
      ["फोन का नेटवर्क अचानक बंद हो जाए तो अपने मोबाइल ऑपरेटर से संपर्क करें।", "यह SIM स्वैप धोखाधड़ी का संकेत हो सकता है।"]
    ],
    tips: [
      "अपने बैंक और ईमेल खातों पर टू-फैक्टर ऑथेंटिकेशन चालू रखें।",
      "हर खाते के लिए मजबूत और अलग पासवर्ड बनाएं।",
      "आधिकारिक UIDAI वेबसाइट या mAadhaar ऐप से ही आधार सेवाएं इस्तेमाल करें।",
      "SIM PIN और फोन लॉक का उपयोग करें।"
    ]
  },
  reporting: {
    name: "शिकायत और आधिकारिक सहायता",
    shortName: "शिकायत",
    summary: "1930 हेल्पलाइन और आधिकारिक साइबर अपराध पोर्टल के माध्यम से शिकायत दर्ज करें।",
    rules: [
      ["वित्तीय धोखाधड़ी होने पर तुरंत 1930 पर कॉल करें।", "जल्दी शिकायत करने से संदिग्ध लेनदेन को रोकने में मदद मिल सकती है।"],
      ["साइबर अपराध की शिकायत cybercrime.gov.in पर दर्ज करें।", "आधिकारिक पोर्टल आपकी शिकायत संबंधित अधिकारियों तक पहुंचाता है।"]
    ],
    tips: [
      "शिकायत दर्ज करते समय सही जानकारी और सबूत दें।",
      "UTR नंबर और लेनदेन का विवरण सुरक्षित रखें।",
      "सभी डिजिटल सबूत सुरक्षित स्थान पर रखें।",
      "संदिग्ध संचार की शिकायत आधिकारिक Chakshu सेवा पर करें।"
    ]
  }
};

export function translateEmergencyActions(actions, language = "en") {
  if (language !== "hi") return actions;

  return actions.map((item) => {
    const values = emergency[item.id];
    if (!values) return item;

    return {
      ...item,
      title: values[0] ?? item.title,
      description: values[1] ?? item.description,
      actionGuidance: values[2] ?? item.actionGuidance,
      timeframe: values[3] ?? item.timeframe,
      actionVerb: values[4] ?? item.actionVerb
    };
  });
}

export function translateSafetyCategories(categoriesData, language = "en") {
  if (language !== "hi") return categoriesData;

  return Object.fromEntries(
    Object.entries(categoriesData).map(([id, category]) => {
      const translated = categories[id];
      if (!translated) return [id, category];

      return [id, {
        ...category,
        name: translated.name ?? category.name,
        shortName: translated.shortName ?? category.shortName,
        summary: translated.summary ?? category.summary,
        immediateActions: (category.immediateActions ?? []).map((action, index) => ({
          ...action,
          rule: translated.rules?.[index]?.[0] ?? action.rule,
          why: translated.rules?.[index]?.[1] ?? action.why
        })),
        preventionTips: (category.preventionTips ?? []).map(
          (tip, index) => translated.tips?.[index] ?? tip
        )
      }];
    })
  );
}

const directoryTranslations = {
  "helpline-1930": {
    title: "राष्ट्रीय साइबर अपराध हेल्पलाइन (1930)",
    organization: "गृह मंत्रालय और भारतीय साइबर अपराध समन्वय केंद्र (I4C)",
    timing: "24 घंटे, सप्ताह के सभी दिन",
    badge: "प्राथमिक आपातकालीन हेल्पलाइन",
    description: "यह नागरिक वित्तीय साइबर धोखाधड़ी रिपोर्टिंग प्रणाली संचालित करती है और संबंधित बैंकों तथा कानून प्रवर्तन एजेंसियों के साथ शिकायतों पर कार्रवाई में मदद करती है।",
    actionLabel: "अभी 1930 पर कॉल करें"
  },
  "portal-cybercrime": {
    title: "राष्ट्रीय साइबर अपराध रिपोर्टिंग पोर्टल",
    organization: "भारत सरकार",
    timing: "ऑनलाइन 24/7 पोर्टल",
    badge: "आधिकारिक शिकायत पोर्टल",
    description: "वित्तीय धोखाधड़ी, डिजिटल गिरफ्तारी, पहचान की चोरी और अन्य साइबर अपराधों की शिकायत यहां दर्ज करें।",
    actionLabel: "पोर्टल पर जाएं"
  },
  "chakshu-sancharsaathi": {
    title: "चक्षु और संचार साथी पोर्टल",
    organization: "दूरसंचार विभाग (DoT)",
    timing: "ऑनलाइन 24/7 पोर्टल",
    badge: "दूरसंचार धोखाधड़ी सहायता",
    description: "संदिग्ध कॉलर, फर्जी SMS और WhatsApp धोखाधड़ी की रिपोर्ट करें। खोए या चोरी हुए मोबाइल फोन को ब्लॉक करने की सुविधा भी उपलब्ध है।",
    actionLabel: "चक्षु पर शिकायत करें"
  },
  "rbi-sachet": {
    title: "RBI सचेत पोर्टल",
    organization: "भारतीय रिजर्व बैंक",
    timing: "नियामक पोर्टल",
    badge: "अवैध जमा और ऐप",
    description: "अनधिकृत वित्तीय संस्थाओं, अवैध ऋण ऐप, फर्जी निवेश योजनाओं और संदिग्ध वित्तीय गतिविधियों की शिकायत RBI को करें।",
    actionLabel: "RBI सचेत पर जाएं"
  },
  "police-112": {
    title: "राष्ट्रीय आपातकालीन प्रतिक्रिया प्रणाली (112)",
    organization: "गृह मंत्रालय",
    timing: "पूरे भारत में 24/7 आपातकालीन सेवा",
    badge: "पुलिस आपातकालीन सहायता",
    description: "तत्काल पुलिस सहायता, शारीरिक उत्पीड़न, जान से मारने की धमकी या किसी अन्य आपातकालीन स्थिति में 112 पर संपर्क करें।",
    actionLabel: "112 पर कॉल करें"
  }
};

export function translateReportingDirectory(directory, language = "en") {
  if (language !== "hi") return directory;

  return directory.map((item) => ({
    ...item,
    ...(directoryTranslations[item.id] ?? {})
  }));
}
export function getSafetyTipLabel(key, language = "en") {
  const labels = {
    emergency: ["Emergency Response Guidance", "आपातकालीन सहायता मार्गदर्शन"],
    heading: ["Quick Safety Action & Emergency Scanning", "त्वरित सुरक्षा उपाय और आपातकालीन सहायता"],
    intro: ["If you or someone nearby is currently on a suspicious call or noticed unauthorized transactions,", "यदि आप या आपके आसपास कोई संदिग्ध कॉल या अनधिकृत लेनदेन देख रहा है,"],
    sos: ["Immediate Actions (If Under Active Threat Right Now)", "तत्काल कदम (यदि अभी खतरा है)"],
    instructions: ["Execute these high-priority containment steps in order before dealing with paperwork.", "अन्य कार्यों से पहले इन महत्वपूर्ण सुरक्षा कदमों को क्रम से पूरा करें।"],
    completed: ["Actions Completed", "पूरे किए गए कदम"],
    all: ["All Categories", "सभी श्रेणियां"],
    directory: ["Trusted Directory", "विश्वसनीय संपर्क सूची"],
    search: ["Search tips (e.g. UPI, SIM, OTP)...", "सुझाव खोजें (जैसे UPI, SIM, OTP)..."],
    domain: ["Domain Safety Guidance", "विभिन्न क्षेत्रों में सुरक्षा मार्गदर्शन"],
    domainDesc: ["Specific protocols for calls, messages, payments, accounts, and official reporting.", "कॉल, संदेश, भुगतान, खातों और आधिकारिक शिकायत के लिए सुरक्षा निर्देश।"],
    checklist: ["Checklist", "जांच सूची"],
    guardrails: ["Immediate Action Guardrails", "तत्काल सुरक्षा निर्देश"],
    prevention: ["General Prevention & Cyber Hygiene", "सामान्य बचाव और साइबर सुरक्षा"],
    tips: ["tips", "सुझाव"],
    why: ["Why:", "क्यों:"],
    done: ["Done", "पूरा हुआ"],
    mark: ["Mark Done", "पूरा चिह्नित करें"]
  };

  const value = labels[key];
  return value ? value[language === "hi" ? 1 : 0] : key;
}