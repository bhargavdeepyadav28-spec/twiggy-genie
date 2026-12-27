"""Localise offline replies. Gemini writes its own language."""
import re

def style(text):
    if re.search(r"[\u0c00-\u0c7f]", text): return "te"
    if re.search(r"[\u0900-\u097f]", text): return "hi"
    t = text.lower()
    if re.search(r"\b(naaku|rendo|moodo|twaraga|thakkuva|naku|kavali|entha|enta|pettu|chey|cheyi|unnayi|unnaya|ekkada|rendu|moodu|dhi|vaddu|chupinchu)\b", t): return "rte"
    if re.search(r"\b(sabse|dusra|dusre|pehla|teesra|mujhe|chahiye|kya|kitna|kitne|mera|kahan|karo|daalo|dikhao|hata|hain?)\b", t): return "rhi"
    return "en"

# English pattern -> replacements in order: romanized Telugu, Telugu, Romanized Hindi, Hindi.
T = [
 (r"I have not shown that many dishes\.", "Anni options chupinchaledu. List lo okati enchukondi.", "అన్ని ఎంపికలు లేవు. జాబితాలో ఒకటి ఎంచుకోండి.", "Itne options nahi hain. List se chuniye.", "इतने विकल्प नहीं हैं। सूची से चुनें।"),
 (r"I have no other matching options here\.", "Ikkada inka alanti options levu.", "ఇక్కడ మరిన్ని ఎంపికలు లేవు.", "Yahan aur aise options nahi hain.", "यहाँ ऐसे और विकल्प नहीं हैं।"),
 (r"Other options:", "Inka konni:", "ఇతర ఎంపికలు:", "Aur vikalp:", "दूसरे विकल्प:"),
 (r"Your cart is empty, so there is no total yet\.", "Mee cart khaali ga undi.", "మీ కార్ట్ ఖాళీగా ఉంది.", "Aapka cart khaali hai.", "आपकी कार्ट खाली है।"),

 (r"Added (\d+) × (.+?)\. Cart total (₹[\d.]+)\.", r"\1 × \2 cart lo add chesanu. Cart total \3.", r"\1 × \2 కార్ట్‌లో చేర్చాను. మొత్తం \3.", r"\1 × \2 cart mein daal diya. Cart total \3.", r"\1 × \2 कार्ट में डाल दिया। कुल \3."),
 (r"Quantity (\d+)\. Say “add it to my cart” when ready\.", r"Quantity \1. Cart lo veyyalante “cart lo pettu” anandi.", r"సంఖ్య \1. కార్ట్‌లో వేయాలంటే “cart lo pettu” అనండి.", r"Quantity \1. Cart mein daalne ke liye “cart mein daalo” kahiye.", r"मात्रा \1। कार्ट में डालने के लिए “cart mein daalo” कहें।"),
 (r"(.+?) at (.+?): (₹[\d.]+), (\d+) min, rated ([\d.]+)", r"\1 (\2): price \3, \4 nimishalu, rating \5", r"\1 (\2): ధర \3, \4 నిమిషాలు, రేటింగ్ \5", r"\1 (\2): price \3, \4 minute, rating \5", r"\1 (\2): कीमत \3, \4 मिनट, रेटिंग \5"),
 (r"Order (\S+) has been cancelled\.", r"Order \1 cancel chesanu.", r"ఆర్డర్ \1 రద్దు చేశాను.", r"Order \1 cancel kar diya.", r"ऑर्डर \1 रद्द कर दिया।"),
 (r"Order \*\*(\S+)\*\* has been cancelled\.", r"Order \1 cancel chesanu.", r"ఆర్డర్ \1 రద్దు చేశాను.", r"Order \1 cancel kar diya.", r"ऑर्डर \1 रद्द कर दिया।"),
 (r"(Cheapest|Fastest|Highest rated) of the ones shown:", r"Chupinchina vaatilo \1:", r"చూపినవాటిలో \1:", r"Dikhaye gaye mein \1:", r"दिखाए गए में \1:"),
 (r"Your cart is (?:already |currently )?empty[^.?]*[.?]", "Mee cart khaaliga undi.", "మీ కార్ట్ ఖాళీగా ఉంది.", "Aapka cart khaali hai.", "आपका कार्ट खाली है।"),
 (r"Which dish\? Say first, second or third\.", "Ye dish? first, second leda third cheppandi.", "ఏ వంటకం? first, second లేదా third చెప్పండి.", "Kaunsi dish? first, second ya third boliye.", "कौन सी डिश? first, second या third कहें।"),
 (r"This price excludes delivery and GST\.", "Ee price lo delivery, GST levu.", "ఈ ధరలో డెలివరీ, GST లేవు.", "Is price mein delivery aur GST shamil nahi hai.", "इस कीमत में डिलीवरी और GST शामिल नहीं है।"),
 (r"Items (₹[\d.]+), delivery (₹[\d.]+), GST (₹[\d.]+)\. Total (₹[\d.]+)\.", r"Items \1, delivery \2, GST \3. Total \4.", r"వంటకాలు \1, డెలివరీ \2, GST \3. మొత్తం \4.", r"Items \1, delivery \2, GST \3. Kul \4.", r"आइटम \1, डिलीवरी \2, GST \3। कुल \4।"),
 (r"Review (₹[\d.]+), then say “confirm my order”\.", r"\1 order check cheyyandi, tarvata “confirm my order” anandi.", r"\1 ఆర్డర్ సరిచూసి “confirm my order” అనండి.", r"\1 ka order check karke “confirm my order” kahiye.", r"\1 का ऑर्डर जाँचकर “confirm my order” कहें।"),
 (r"Matches · (.+)", r"\1 lo unna options ivi:", r"\1 లో ఉన్న ఎంపికలు:", r"\1 mein ye options hain:", r"\1 में ये विकल्प हैं:"),
 (r"ఎంపికలు · (.+)", r"\1 lo unna options ivi:", r"\1 లో ఉన్న ఎంపికలు:", r"\1 mein ye options hain:", r"\1 में ये विकल्प हैं:"),
 (r"(?:Which one would you like\?|ఏది కావాలి\?)", "Meeku edi kavali?", "ఏది కావాలి?", "Aapko kaunsa chahiye?", "आपको कौन सा चाहिए?"),
 (r"Order \*\*(\S+)\*\* placed with \*\*(.+?)\*\*.*", r"Order \1 (\2) place ayyindi.", r"ఆర్డర్ \1 (\2) పెట్టబడింది.", r"Order \1 (\2) place ho gaya.", r"ऑर्डर \1 (\2) हो गया।"),
 (r"Order \*\*(\S+)\*\* from \*\*(.+?)\*\* is currently \*\*(\w+)\*\* \(ETA remaining: ~(\d+) min.*", r"Order \1 (\2): status \3, inka sumaru \4 nimishalu.", r"ఆర్డర్ \1 (\2): స్థితి \3, ఇంకా సుమారు \4 నిమిషాలు.", r"Order \1 (\2): status \3, lagbhag \4 minute baaki.", r"ऑर्डर \1 (\2): स्थिति \3, लगभग \4 मिनट बाकी।"),
]

def localise(reply, lang):
    if lang == "en": return reply
    i = ("rte", "te", "rhi", "hi").index(lang) + 1
    for row in T:
        reply = re.sub(row[0], row[i], reply)
    return reply
