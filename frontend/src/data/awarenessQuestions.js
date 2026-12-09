export const awarenessQuestions = [
  {
    id: 1,
    category: "Digital Arrest",
    scenario: "Someone calls claiming to be a police officer. They say your Aadhaar is linked to a crime and you must stay on a video call for verification.",
    question: "What should you do?",
    options: [
      "Stay on the call and follow their instructions",
      "Transfer money to prove your innocence",
      "End the call and independently contact the official authorities",
      "Share your Aadhaar OTP"
    ],
    answer: 2,
    explanation: "There is no legitimate process called digital arrest. Criminals impersonate law enforcement to frighten people and steal money.",
    safetyTip: "Never transfer money because of threats from callers claiming to be police or government officials. Verify independently."
  },
  {
    id: 2,
    category: "UPI Fraud",
    scenario: "A buyer sends you a QR code and says you must scan it and enter your UPI PIN to receive payment.",
    question: "What is the safest response?",
    options: [
      "Scan the code and enter your PIN",
      "Never enter your UPI PIN to receive money",
      "Share your UPI PIN with the buyer",
      "Install the app recommended by the buyer"
    ],
    answer: 1,
    explanation: "A UPI PIN authorizes payments from your account. You do not need to enter it to receive money.",
    safetyTip: "Never scan an unknown payment QR code or enter your UPI PIN to receive money. Check your bank balance directly."
  },
  {
    id: 3,
    category: "Fake KYC",
    scenario: "You receive an SMS stating that your bank account will be blocked today unless you update KYC through a shortened link.",
    question: "What should you do?",
    options: [
      "Open the link immediately",
      "Enter your banking credentials",
      "Forward the link to friends",
      "Use the bank's official app or verified contact details"
    ],
    answer: 3,
    explanation: "Fraudsters use urgent KYC messages and fake websites to steal banking credentials and OTPs.",
    safetyTip: "Never update KYC through unsolicited links. Contact your bank using its official app, website, or verified phone number."
  },
  {
    id: 4,
    category: "OTP Theft",
    scenario: "A caller claims to be from customer support and asks you to share an OTP to cancel a suspicious transaction.",
    question: "Which action protects your account?",
    options: [
      "Share the OTP if the caller knows your name",
      "Share only the first half of the OTP",
      "Never disclose the OTP and contact your bank independently",
      "Send a screenshot of the message"
    ],
    answer: 2,
    explanation: "An OTP can authorize login, payments, or account changes. Genuine support staff should not ask you to disclose it.",
    safetyTip: "Never share OTPs, passwords, or PINs with anyone, even someone claiming to represent your bank."
  },
  {
    id: 5,
    category: "Phishing",
    scenario: "An email says you have won a large prize and must sign in using a link to claim it.",
    question: "How should you verify the message?",
    options: [
      "Check the sender and independently visit the official website",
      "Enter your password through the email link",
      "Pay the processing fee",
      "Reply with your bank details"
    ],
    answer: 0,
    explanation: "Unexpected prize messages often use fake links and payment demands to steal information or money.",
    safetyTip: "Avoid unexpected prize links and never pay fees to claim an unverified reward."
  },
  {
    id: 6,
    category: "Job Fraud",
    scenario: "A recruiter offers a work-from-home job with unusually high pay but demands a registration fee before the interview.",
    question: "What is the best response?",
    options: [
      "Pay the fee to secure the position",
      "Share identity documents immediately",
      "Borrow money to pay the recruiter",
      "Verify the company and refuse suspicious upfront payments"
    ],
    answer: 3,
    explanation: "Fake recruiters frequently demand registration, training, or security fees for nonexistent jobs.",
    safetyTip: "Verify vacancies through official company channels. Be suspicious of guaranteed jobs that require advance payments."
  },
  {
    id: 7,
    category: "Remote Access Fraud",
    scenario: "A person claiming to be technical support asks you to install a remote-access application to fix a banking problem.",
    question: "What should you do?",
    options: [
      "Install it and share the access code",
      "Refuse remote access and contact official support",
      "Open your banking application during the session",
      "Share your screen and OTP"
    ],
    answer: 1,
    explanation: "Remote-access tools can allow criminals to view sensitive information and manipulate your device.",
    safetyTip: "Never grant remote access to unknown callers, especially while using banking or payment applications."
  },
  {
    id: 8,
    category: "Investment Fraud",
    scenario: "A social media group promises guaranteed daily returns if you invest in a secret trading scheme.",
    question: "Which warning sign is most important?",
    options: [
      "The group has many members",
      "The messages contain charts",
      "Guaranteed high returns with little or no risk",
      "The administrator shares motivational quotes"
    ],
    answer: 2,
    explanation: "Guaranteed high returns and pressure to invest quickly are common warning signs of investment fraud.",
    safetyTip: "Research investment platforms independently and verify financial intermediaries through official regulatory sources."
  },
  {
    id: 9,
    category: "Identity Theft",
    scenario: "A stranger asks for your Aadhaar details, PAN information, and a selfie over an unofficial messaging account to provide a discount.",
    question: "What is the safest approach?",
    options: [
      "Share everything to get the discount",
      "Send only your Aadhaar number",
      "Share the documents in a public group",
      "Do not share sensitive documents without verifying the organization and purpose"
    ],
    answer: 3,
    explanation: "Identity documents and selfies can be misused for impersonation, fraudulent accounts, or unauthorized verification.",
    safetyTip: "Share identity documents only when necessary with verified organizations. Use permitted masked-document options where appropriate."
  },
  {
    id: 10,
    category: "Reporting Cybercrime",
    scenario: "You accidentally transfer money to a fraudster through UPI and realize the mistake shortly afterward.",
    question: "What should you do first?",
    options: [
      "Immediately contact your bank and report the transaction through official cybercrime channels",
      "Wait several days",
      "Delete all transaction messages",
      "Pay the fraudster again to recover your money"
    ],
    answer: 0,
    explanation: "Quick reporting may help authorities and financial institutions take action. Preserve transaction IDs, messages, and other evidence.",
    safetyTip: "Contact your bank immediately and report financial cyber fraud through India's official cybercrime helpline 1930 or cybercrime.gov.in."
  }
];

export const QUIZ_CATEGORIES = [...new Set(awarenessQuestions.map((question) => question.category))];
