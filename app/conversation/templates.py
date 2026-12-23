"""Everything the agent can say. Fixed wording means it can never invent a promise."""

from datetime import date

LANGUAGES = ("en", "hi", "hinglish", "ta")

_WEEKDAYS = {
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    "hi": ["सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"],
    "hinglish": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    "ta": ["திங்கள்", "செவ்வாய்", "புதன்", "வியாழன்", "வெள்ளி", "சனி", "ஞாயிறு"],
}
_MONTHS = {
    "en": "January February March April May June July August September October November December",
    "hi": "जनवरी फरवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर",
    "ta": "ஜனவரி பிப்ரவரி மார்ச் ஏப்ரல் மே ஜூன் ஜூலை ஆகஸ்ட் செப்டம்பர் அக்டோபர் நவம்பர் டிசம்பர்",
}
_MONTHS["hinglish"] = _MONTHS["en"]
_SLOTS = {
    "en": {"morning": "morning", "afternoon": "afternoon", "evening": "evening"},
    "hi": {"morning": "सुबह", "afternoon": "दोपहर", "evening": "शाम"},
    "hinglish": {"morning": "subah", "afternoon": "dopahar", "evening": "shaam"},
    "ta": {"morning": "காலை", "afternoon": "மதியம்", "evening": "மாலை"},
}

# Each entry: English, Hindi, Hinglish, Tamil.
_TEXT: dict[str, tuple[str, str, str, str]] = {
    "greeting": (
        "Hello {name}, this is Dellivery about your {brand} order.",
        "नमस्ते {name}, आपके {brand} ऑर्डर के बारे में Dellivery से संदेश है।",
        "Namaste {name}, aapke {brand} order ke baare mein Dellivery se message hai.",
        "வணக்கம் {name}, உங்கள் {brand} ஆர்டர் குறித்து Dellivery-யிலிருந்து தொடர்பு கொள்கிறோம்.",
    ),
    "stop_hint": (
        "Reply STOP to stop these messages.",
        "संदेश बंद करने के लिए STOP लिखें।",
        "Messages band karne ke liye STOP likhein.",
        "செய்திகளை நிறுத்த STOP என அனுப்பவும்.",
    ),
    "open_CUSTOMER_NOT_REACHABLE": (
        "Our courier could not reach you. Would you still like the order? If so, which day and time suits you: morning, afternoon or evening?",
        "हमारा कूरियर आप तक नहीं पहुँच सका। क्या आपको ऑर्डर चाहिए? अगर हाँ, तो किस दिन और किस समय: सुबह, दोपहर या शाम?",
        "Hamara courier aap tak nahi pahunch saka. Kya aapko order chahiye? Agar haan, toh kis din aur kis time: subah, dopahar ya shaam?",
        "எங்கள் கூரியரால் உங்களைத் தொடர்பு கொள்ள முடியவில்லை. ஆர்டர் வேண்டுமா? வேண்டும் என்றால் எந்த நாள், எந்த நேரம்: காலை, மதியம் அல்லது மாலை?",
    ),
    "open_ADDRESS_ISSUE": (
        "Our courier could not find your address. Please send the full address with house number, a landmark and the PIN code.",
        "हमारे कूरियर को आपका पता नहीं मिला। कृपया मकान नंबर, लैंडमार्क और पिनकोड के साथ पूरा पता भेजें।",
        "Hamare courier ko aapka address nahi mila. Please ghar ka number, landmark aur pincode ke saath poora address bhejein.",
        "எங்கள் கூரியரால் உங்கள் முகவரியைக் கண்டுபிடிக்க முடியவில்லை. வீட்டு எண், அடையாள இடம், பின்கோடு உடன் முழு முகவரியை அனுப்பவும்.",
    ),
    "open_COD_NOT_READY": (
        "Cash was not ready at delivery. Would you like to pay online instead, or keep cash and choose another day and time?",
        "डिलीवरी के समय नकद तैयार नहीं था। क्या आप ऑनलाइन भुगतान करना चाहेंगे, या नकद रखकर कोई और दिन और समय चुनेंगे?",
        "Delivery ke time cash ready nahi tha. Kya aap online pay karna chahenge, ya cash rakhkar koi aur din aur time chunenge?",
        "டெலிவரியின் போது பணம் தயாராக இல்லை. ஆன்லைனில் செலுத்த விரும்புகிறீர்களா, அல்லது பணமாகவே செலுத்த வேறு நாளும் நேரமும் வேண்டுமா?",
    ),
    "open_CUSTOMER_REFUSED": (
        "The delivery was not accepted. Would you like us to deliver it again, or return the order?",
        "डिलीवरी स्वीकार नहीं हुई। क्या हम इसे दोबारा भेजें, या ऑर्डर वापस कर दें?",
        "Delivery accept nahi hui. Kya hum ise dobara bhejein, ya order return kar dein?",
        "டெலிவரி ஏற்கப்படவில்லை. மீண்டும் டெலிவரி செய்யவா, அல்லது ஆர்டரைத் திருப்பி அனுப்பவா?",
    ),
    "open_FUTURE_DELIVERY_REQUESTED": (
        "You asked for delivery at another time. Which day and time suits you: morning, afternoon or evening?",
        "आपने किसी और समय डिलीवरी के लिए कहा था। कौन सा दिन और समय ठीक रहेगा: सुबह, दोपहर या शाम?",
        "Aapne kisi aur time delivery ke liye kaha tha. Kaunsa din aur time theek rahega: subah, dopahar ya shaam?",
        "வேறு நேரத்தில் டெலிவரி கேட்டிருந்தீர்கள். எந்த நாள், எந்த நேரம் வசதி: காலை, மதியம் அல்லது மாலை?",
    ),
    "open_OTHER": (
        "Your delivery could not be completed. Would you like another delivery day, an address correction, online payment, or a return?",
        "आपकी डिलीवरी पूरी नहीं हो सकी। क्या आप दूसरा दिन, पते में सुधार, ऑनलाइन भुगतान, या वापसी चाहते हैं?",
        "Aapki delivery poori nahi ho saki. Kya aap doosra din, address correction, online payment, ya return chahte hain?",
        "உங்கள் டெலிவரியை முடிக்க முடியவில்லை. வேறு நாள், முகவரி திருத்தம், ஆன்லைன் கட்டணம் அல்லது திருப்பி அனுப்புதல் வேண்டுமா?",
    ),
    "ask_day_and_slot": (
        "Which day and time should we request for delivery? Available: {days}; morning, afternoon or evening.",
        "डिलीवरी के लिए कौन सा दिन और समय रखें? उपलब्ध दिन: {days}; सुबह, दोपहर या शाम।",
        "Delivery ke liye kaunsa din aur time rakhein? Available: {days}; subah, dopahar ya shaam.",
        "டெலிவரிக்கு எந்த நாள், நேரம் வேண்டும்? கிடைக்கும் நாட்கள்: {days}; காலை, மதியம் அல்லது மாலை.",
    ),
    "ask_day": (
        "Which day suits you for a {slot} delivery? Available: {days}.",
        "{slot} की डिलीवरी के लिए कौन सा दिन ठीक रहेगा? उपलब्ध: {days}।",
        "{slot} ki delivery ke liye kaunsa din theek rahega? Available: {days}.",
        "{slot} டெலிவரிக்கு எந்த நாள் வசதி? கிடைக்கும் நாட்கள்: {days}.",
    ),
    "ask_slot": (
        "What time suits you on {day}: morning, afternoon or evening?",
        "{day} को कौन सा समय ठीक रहेगा: सुबह, दोपहर या शाम?",
        "{day} ko kaunsa time theek rahega: subah, dopahar ya shaam?",
        "{day} அன்று எந்த நேரம் வசதி: காலை, மதியம் அல்லது மாலை?",
    ),
    "bad_day": (
        "Sorry, we can only request delivery from today to 3 days ahead. Available: {days}. Which day and time suits you?",
        "माफ़ कीजिए, हम आज से 3 दिन आगे तक की ही डिलीवरी रख सकते हैं। उपलब्ध: {days}। कौन सा दिन और समय ठीक रहेगा?",
        "Sorry, hum aaj se 3 din aage tak ki hi delivery rakh sakte hain. Available: {days}. Kaunsa din aur time theek rahega?",
        "மன்னிக்கவும், இன்று முதல் 3 நாட்களுக்குள் மட்டுமே டெலிவரி கோர முடியும். கிடைக்கும் நாட்கள்: {days}. எந்த நாள், நேரம் வசதி?",
    ),
    "sunday": (
        "Sorry, we do not deliver on Sundays. Available: {days}. Which day suits you?",
        "माफ़ कीजिए, रविवार को डिलीवरी नहीं होती। उपलब्ध: {days}। कौन सा दिन ठीक रहेगा?",
        "Sorry, Sunday ko delivery nahi hoti. Available: {days}. Kaunsa din theek rahega?",
        "மன்னிக்கவும், ஞாயிற்றுக்கிழமை டெலிவரி இல்லை. கிடைக்கும் நாட்கள்: {days}. எந்த நாள் வசதி?",
    ),
    "slot_over": (
        "Sorry, that time has already passed today. Please choose a later time or another day: {days}.",
        "माफ़ कीजिए, आज वह समय निकल चुका है। कृपया बाद का समय या दूसरा दिन चुनें: {days}।",
        "Sorry, aaj woh time nikal chuka hai. Please baad ka time ya doosra din chunein: {days}.",
        "மன்னிக்கவும், இன்று அந்த நேரம் கடந்துவிட்டது. பிந்தைய நேரம் அல்லது வேறு நாளைத் தேர்வு செய்யவும்: {days}.",
    ),
    "confirm_reattempt": (
        "Shall I request delivery on {day}, {slot}? Please reply Yes to confirm.",
        "क्या मैं {day}, {slot} की डिलीवरी का अनुरोध करूँ? पुष्टि के लिए हाँ लिखें।",
        "Kya main {day}, {slot} ki delivery request karun? Confirm karne ke liye Haan likhein.",
        "{day}, {slot} டெலிவரிக்குக் கோரிக்கை வைக்கவா? உறுதி செய்ய ஆம் என அனுப்பவும்.",
    ),
    "done_reattempt": (
        "Done. Your delivery is booked for {day}, {slot}. Please keep your phone reachable.",
        "हो गया। आपकी डिलीवरी {day}, {slot} के लिए दर्ज हो गई है। कृपया फ़ोन चालू रखें।",
        "Ho gaya. Aapki delivery {day}, {slot} ke liye book ho gayi hai. Please phone on rakhein.",
        "முடிந்தது. உங்கள் டெலிவரி {day}, {slot} நேரத்திற்குப் பதிவு செய்யப்பட்டது. தொலைபேசியை அணுகும்படி வைத்திருக்கவும்.",
    ),
    "already_booked": (
        "Your delivery is already booked for {day}, {slot}.",
        "आपकी डिलीवरी पहले से {day}, {slot} के लिए दर्ज है।",
        "Aapki delivery pehle se {day}, {slot} ke liye book hai.",
        "உங்கள் டெலிவரி ஏற்கனவே {day}, {slot} நேரத்திற்குப் பதிவாகியுள்ளது.",
    ),
    "change_booking": (
        "To avoid a double booking, our team will check the change you asked for and reply here.",
        "दोहरी बुकिंग से बचने के लिए, आपका बदलाव हमारी टीम देखेगी और यहीं जवाब देगी।",
        "Double booking se bachne ke liye, aapka change hamari team dekhegi aur yahin reply karegi.",
        "இரட்டைப் பதிவைத் தவிர்க்க, நீங்கள் கேட்ட மாற்றத்தை எங்கள் குழு பார்த்து இங்கே பதிலளிக்கும்.",
    ),
    "ask_address": (
        "Please send the full address with house number, a landmark and the PIN code.",
        "कृपया मकान नंबर, लैंडमार्क और पिनकोड के साथ पूरा पता भेजें।",
        "Please ghar ka number, landmark aur pincode ke saath poora address bhejein.",
        "வீட்டு எண், அடையாள இடம், பின்கோடு உடன் முழு முகவரியை அனுப்பவும்.",
    ),
    "ask_line1": (
        "Please send the house number and street.",
        "कृपया मकान नंबर और गली या सड़क का नाम भेजें।",
        "Please ghar ka number aur street ka naam bhejein.",
        "வீட்டு எண்ணையும் தெருவையும் அனுப்பவும்.",
    ),
    "ask_landmark": (
        "Which landmark is nearby? If there is none, reply \"no landmark\".",
        "पास में कौन सा लैंडमार्क है? अगर नहीं है तो \"लैंडमार्क नहीं\" लिखें।",
        "Paas mein kaunsa landmark hai? Agar nahi hai toh \"landmark nahi\" likhein.",
        "அருகில் உள்ள அடையாள இடம் எது? இல்லை என்றால் \"லேண்ட்மார்க் இல்லை\" என அனுப்பவும்.",
    ),
    "ask_pincode": (
        "Please send the 6-digit PIN code.",
        "कृपया 6 अंकों का पिनकोड भेजें।",
        "Please 6 digit ka pincode bhejein.",
        "6 இலக்க பின்கோடை அனுப்பவும்.",
    ),
    "ask_city": (
        "Which city is this address in?",
        "यह पता किस शहर में है?",
        "Yeh address kis city mein hai?",
        "இந்த முகவரி எந்த நகரத்தில் உள்ளது?",
    ),
    "bad_pincode": (
        "The PIN code {pincode} is not valid. Please send the correct 6-digit PIN code.",
        "पिनकोड {pincode} सही नहीं है। कृपया 6 अंकों का सही पिनकोड भेजें।",
        "Pincode {pincode} sahi nahi hai. Please 6 digit ka sahi pincode bhejein.",
        "பின்கோடு {pincode} சரியானதல்ல. சரியான 6 இலக்க பின்கோடை அனுப்பவும்.",
    ),
    "not_serviceable": (
        "Sorry, we do not deliver to PIN code {pincode}. Please check it, or send another address.",
        "माफ़ कीजिए, हम पिनकोड {pincode} पर डिलीवरी नहीं करते। कृपया इसे जाँचें या दूसरा पता भेजें।",
        "Sorry, hum pincode {pincode} par delivery nahi karte. Please check karein ya doosra address bhejein.",
        "மன்னிக்கவும், பின்கோடு {pincode} பகுதிக்கு டெலிவரி இல்லை. சரிபார்க்கவும் அல்லது வேறு முகவரி அனுப்பவும்.",
    ),
    "confirm_address": (
        "Please check the address: {address}. Is this correct? Reply Yes to confirm.",
        "कृपया पता जाँचें: {address}। क्या यह सही है? पुष्टि के लिए हाँ लिखें।",
        "Please address check karein: {address}. Kya yeh sahi hai? Confirm karne ke liye Haan likhein.",
        "முகவரியைச் சரிபார்க்கவும்: {address}. இது சரியா? உறுதி செய்ய ஆம் என அனுப்பவும்.",
    ),
    "done_address": (
        "Your address is updated.",
        "आपका पता अपडेट हो गया है।",
        "Aapka address update ho gaya hai.",
        "உங்கள் முகவரி புதுப்பிக்கப்பட்டது.",
    ),
    "landmark_label": ("near {landmark}", "{landmark} के पास", "{landmark} ke paas", "{landmark} அருகில்"),
    "confirm_prepaid": (
        "Shall I switch this order from cash to online payment ({amount})? Please reply Yes to confirm.",
        "क्या मैं इस ऑर्डर को नकद से ऑनलाइन भुगतान ({amount}) में बदलूँ? पुष्टि के लिए हाँ लिखें।",
        "Kya main is order ko cash se online payment ({amount}) mein badal doon? Confirm karne ke liye Haan likhein.",
        "இந்த ஆர்டரைப் பணத்திலிருந்து ஆன்லைன் கட்டணத்திற்கு ({amount}) மாற்றவா? உறுதி செய்ய ஆம் என அனுப்பவும்.",
    ),
    "done_prepaid": (
        "Your order is switched to online payment. Payment link from Dellivery: {link}",
        "आपका ऑर्डर ऑनलाइन भुगतान में बदल गया है। Dellivery का भुगतान लिंक: {link}",
        "Aapka order online payment mein badal gaya hai. Dellivery ka payment link: {link}",
        "உங்கள் ஆர்டர் ஆன்லைன் கட்டணத்திற்கு மாற்றப்பட்டது. Dellivery கட்டண இணைப்பு: {link}",
    ),
    "done_prepaid_no_link": (
        "Your order is switched to online payment. Dellivery will send you the payment link.",
        "आपका ऑर्डर ऑनलाइन भुगतान में बदल गया है। Dellivery आपको भुगतान लिंक भेजेगा।",
        "Aapka order online payment mein badal gaya hai. Dellivery aapko payment link bhejega.",
        "உங்கள் ஆர்டர் ஆன்லைன் கட்டணத்திற்கு மாற்றப்பட்டது. Dellivery கட்டண இணைப்பை அனுப்பும்.",
    ),
    "already_prepaid": (
        "This order is already set to online payment.",
        "यह ऑर्डर पहले से ऑनलाइन भुगतान पर है।",
        "Yeh order pehle se online payment par hai.",
        "இந்த ஆர்டர் ஏற்கனவே ஆன்லைன் கட்டணத்தில் உள்ளது.",
    ),
    "confirm_rto": (
        "Shall I cancel the delivery and return this order to the seller? Please reply Yes to confirm.",
        "क्या मैं डिलीवरी रद्द करके यह ऑर्डर विक्रेता को वापस भेज दूँ? पुष्टि के लिए हाँ लिखें।",
        "Kya main delivery cancel karke yeh order seller ko return kar doon? Confirm karne ke liye Haan likhein.",
        "டெலிவரியை ரத்து செய்து இந்த ஆர்டரை விற்பனையாளருக்குத் திருப்பி அனுப்பவா? உறுதி செய்ய ஆம் என அனுப்பவும்.",
    ),
    "done_rto": (
        "Done. The order will be returned to the seller.",
        "हो गया। ऑर्डर विक्रेता को वापस भेजा जाएगा।",
        "Ho gaya. Order seller ko return kar diya jayega.",
        "முடிந்தது. ஆர்டர் விற்பனையாளருக்குத் திருப்பி அனுப்பப்படும்.",
    ),
    "already_rto": (
        "This order is already being returned to the seller. If that is a mistake, reply AGENT and our team will help.",
        "यह ऑर्डर पहले से विक्रेता को वापस भेजा जा रहा है। अगर यह गलती है, तो AGENT लिखें, हमारी टीम मदद करेगी।",
        "Yeh order pehle se seller ko return ho raha hai. Agar yeh galti hai, toh AGENT likhein, hamari team help karegi.",
        "இந்த ஆர்டர் ஏற்கனவே விற்பனையாளருக்குத் திரும்புகிறது. இது தவறு என்றால் AGENT என அனுப்பவும், எங்கள் குழு உதவும்.",
    ),
    "opted_out": (
        "You will not receive any more messages from us about this order.",
        "अब आपको इस ऑर्डर के बारे में हमारी ओर से कोई संदेश नहीं आएगा।",
        "Ab aapko is order ke baare mein hamari taraf se koi message nahi aayega.",
        "இந்த ஆர்டர் குறித்து இனி எங்களிடமிருந்து செய்திகள் வராது.",
    ),
    "stop_or_cancel": (
        "Do you want to return the order, or only stop these messages? Reply CANCEL to return the order, or STOP to stop messages.",
        "क्या आप ऑर्डर वापस करना चाहते हैं, या केवल संदेश बंद करना? ऑर्डर वापस करने के लिए CANCEL, संदेश बंद करने के लिए STOP लिखें।",
        "Kya aap order return karna chahte hain, ya sirf messages band karna? Order return ke liye CANCEL, messages band karne ke liye STOP likhein.",
        "ஆர்டரைத் திருப்பி அனுப்ப வேண்டுமா, அல்லது செய்திகளை மட்டும் நிறுத்தவா? திருப்பி அனுப்ப CANCEL, செய்திகளை நிறுத்த STOP என அனுப்பவும்.",
    ),
    "no_promise": (
        "I cannot offer or promise any refund or discount.",
        "मैं किसी रिफंड या छूट की पेशकश या वादा नहीं कर सकता।",
        "Main kisi refund ya discount ka offer ya promise nahi kar sakta.",
        "எந்த ரீஃபண்ட் அல்லது தள்ளுபடியையும் என்னால் வழங்கவோ உறுதியளிக்கவோ முடியாது.",
    ),
    "deliver_or_return": (
        "I can request another delivery or return the order. Which would you like?",
        "मैं दोबारा डिलीवरी का अनुरोध कर सकता हूँ या ऑर्डर वापस करा सकता हूँ। आप क्या चाहेंगे?",
        "Main dobara delivery request kar sakta hoon ya order return kara sakta hoon. Aap kya chahenge?",
        "மீண்டும் டெலிவரி கோரலாம் அல்லது ஆர்டரைத் திருப்பி அனுப்பலாம். எது வேண்டும்?",
    ),
    "abuse": (
        "I am sorry for the trouble. I will not take more of your time. If you need help with this order, reply AGENT and our team will assist you.",
        "परेशानी के लिए खेद है। मैं आपका और समय नहीं लूँगा। इस ऑर्डर में मदद चाहिए तो AGENT लिखें, हमारी टीम मदद करेगी।",
        "Pareshani ke liye sorry. Main aapka aur time nahi lunga. Is order mein help chahiye toh AGENT likhein, hamari team help karegi.",
        "சிரமத்திற்கு வருந்துகிறோம். உங்கள் நேரத்தை மேலும் எடுக்க மாட்டேன். இந்த ஆர்டருக்கு உதவி தேவைப்பட்டால் AGENT என அனுப்பவும், எங்கள் குழு உதவும்.",
    ),
    "handoff": (
        "I have passed this to our support team. They will reply here.",
        "मैंने यह हमारी सहायता टीम को भेज दिया है। वे यहीं जवाब देंगे।",
        "Maine yeh hamari support team ko bhej diya hai. Woh yahin reply karenge.",
        "இதை எங்கள் உதவிக் குழுவிடம் ஒப்படைத்துள்ளேன். அவர்கள் இங்கே பதிலளிப்பார்கள்.",
    ),
    "redirect": (
        "I can only help with this delivery.",
        "मैं केवल इस डिलीवरी में मदद कर सकता हूँ।",
        "Main sirf is delivery mein help kar sakta hoon.",
        "இந்த டெலிவரிக்கு மட்டுமே என்னால் உதவ முடியும்.",
    ),
    "reminder": (
        "A reminder about your order.",
        "आपके ऑर्डर के बारे में एक बार फिर याद दिला रहे हैं।",
        "Aapke order ke baare mein ek reminder.",
        "உங்கள் ஆர்டர் குறித்த ஒரு நினைவூட்டல்.",
    ),
    "what_to_change": (
        "No problem. What would you like to change?",
        "कोई बात नहीं। आप क्या बदलना चाहेंगे?",
        "Koi baat nahi. Aap kya change karna chahenge?",
        "பரவாயில்லை. எதை மாற்ற விரும்புகிறீர்கள்?",
    ),
    "thanks": (
        "Thank you.",
        "धन्यवाद।",
        "Dhanyavaad.",
        "நன்றி.",
    ),
    "anything_else": (
        "Reply here if you need anything else for this order.",
        "इस ऑर्डर के लिए कुछ और चाहिए तो यहीं लिखें।",
        "Is order ke liye kuch aur chahiye toh yahin likhein.",
        "இந்த ஆர்டருக்கு வேறு ஏதேனும் தேவைப்பட்டால் இங்கே அனுப்பவும்.",
    ),
    "not_sent": (
        "Our system is not responding right now, so I have not made any change. Please reply Yes again in a minute.",
        "हमारा सिस्टम अभी जवाब नहीं दे रहा, इसलिए कुछ नहीं बदला है। कृपया एक मिनट बाद फिर हाँ लिखें।",
        "Hamara system abhi respond nahi kar raha, isliye kuch change nahi hua hai. Please ek minute baad phir Haan likhein.",
        "எங்கள் அமைப்பு இப்போது பதிலளிக்கவில்லை, எனவே எதுவும் மாறவில்லை. ஒரு நிமிடம் கழித்து மீண்டும் ஆம் என அனுப்பவும்.",
    ),
    "try_again": (
        "Our system is not responding right now. Please send that again in a minute.",
        "हमारा सिस्टम अभी जवाब नहीं दे रहा। कृपया एक मिनट बाद फिर भेजें।",
        "Hamara system abhi respond nahi kar raha. Please ek minute baad phir bhejein.",
        "எங்கள் அமைப்பு இப்போது பதிலளிக்கவில்லை. ஒரு நிமிடம் கழித்து மீண்டும் அனுப்பவும்.",
    ),
    "write_unknown": (
        "I have noted your request, but our system has not confirmed it yet. Our team will check it.",
        "मैंने आपका अनुरोध लिख लिया है, पर सिस्टम से अभी पुष्टि नहीं मिली है। हमारी टीम इसे देखेगी।",
        "Maine aapki request note kar li hai, par system se abhi confirmation nahi mila hai. Hamari team ise check karegi.",
        "உங்கள் கோரிக்கையைக் குறித்துள்ளேன், ஆனால் அமைப்பு இன்னும் உறுதிப்படுத்தவில்லை. எங்கள் குழு சரிபார்க்கும்.",
    ),
}  # fmt: skip

_INDEX = {language: position for position, language in enumerate(LANGUAGES)}


def say(language: str, key: str, **values: str) -> str:
    text = _TEXT[key][_INDEX[language]]
    return text.format(**values) if values else text


def opening_key(reason_code: str) -> str:
    key = f"open_{reason_code}"
    return key if key in _TEXT else "open_OTHER"


def day_name(language: str, day: date) -> str:
    month = _MONTHS[language].split()[day.month - 1]
    return f"{_WEEKDAYS[language][day.weekday()]} {day.day} {month}"


def slot_name(language: str, slot: str) -> str:
    return _SLOTS[language][slot]
