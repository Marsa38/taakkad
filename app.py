import re
from urllib.parse import urlparse
import streamlit as st
from rapidfuzz import fuzz

# ---------- 1) تطبيع النص العربي ----------
def normalize(text):
    text = re.sub(r"[\u064B-\u0652\u0640]", "", text)       # التشكيل والتطويل
    text = re.sub("[إأآ]", "ا", text)                        # توحيد الألف
    text = text.replace("ة", "ه").replace("ى", "ي")
    text = text.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    return text.lower()

# ---------- 2) قواعد النص الموزونة ----------
RULES = [
    ("يطلب رمز التحقق أو بيانات سرية", 40,
     ["رمز التحقق", "otp", "كلمة المرور", "الرقم السري", "رقم البطاقة", "cvv", "الرمز السري"]),
    ("أسلوب استعجال وتهديد", 20,
     ["خلال ساعة", "خلال 24 ساعة", "سيتم إيقاف", "سيتم تعليق", "سيتم حظر", "آخر فرصة", "فوراً", "عاجل"]),
    ("جائزة أو مبلغ مجاني", 20,
     ["ربحت", "مبروك", "جائزة", "استرداد", "مبلغ مستحق"]),
    ("يذكر جهة رسمية (قد يكون انتحال)", 10,
     ["أبشر", "نفاذ", "توكلنا", "ناجز", "البنك", "الراجحي", "الأهلي", "stc", "وزارة", "الداخلية"]),
    ("يطلب منك الضغط أو تحديث بياناتك", 10,
     ["اضغط", "انقر", "حدّث بياناتك", "حدث بياناتك"]),
]

def check_text(text):
    t = normalize(text)
    score, reasons = 0, []
    sensitive = False
    for reason, weight, words in RULES:
        if any(normalize(w) in t for w in words):
            score += weight
            reasons.append(reason)
            if weight == 40:
                sensitive = True
    return score, reasons, sensitive

# ---------- 3) فحص الروابط ----------
OFFICIAL = ["absher.sa", "moi.gov.sa", "nafath.sa", "tawakkalna.sa", "najiz.sa",
            "alrajhibank.com.sa", "alahli.com", "stc.com.sa", "spl.com.sa", "sama.gov.sa"]
SHORTENERS = ["bit.ly", "tinyurl.com", "t.co", "cutt.ly", "rb.gy", "is.gd"]
BAD_TLDS = ["xyz", "top", "click", "link", "icu", "cfd", "online", "site"]

URL_RE = re.compile(r"(?:https?://|www\.)\S+|\b[\w-]+(?:\.[\w-]+)*\.(?:com|net|xyz|top|link|click|icu|site|online|sa)\b\S*", re.I)

def find_urls(text):
    return URL_RE.findall(text)

def get_host(url):
    if not url.startswith("http"):
        url = "http://" + url
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host

def is_official(host):
    return any(host == d or host.endswith("." + d) for d in OFFICIAL)

def check_url(url):
    host = get_host(url)
    score, reasons = 0, []
    if is_official(host):
        return 0, [], host
    tokens = re.split(r"[.\-]", host)
    for d in OFFICIAL:
        brand = d.split(".")[0]
        for tok in tokens:
            if tok == brand or (len(tok) >= 4 and fuzz.ratio(tok, brand) >= 80):
                score += 50
                reasons.append(f"الرابط ({host}) يقلّد موقع رسمي ({d})")
                break
        else:
            continue
        break
    if host in SHORTENERS:
        score += 15; reasons.append("رابط مختصر يخفي الوجهة الحقيقية")
    if host.split(".")[-1] in BAD_TLDS:
        score += 15; reasons.append("امتداد دومين مشبوه يستخدمه المحتالون كثيراً")
    if host.startswith("xn--") or ".xn--" in host:
        score += 25; reasons.append("دومين فيه حروف مموّهة (Punycode)")
    if re.fullmatch(r"[\d.]+", host):
        score += 20; reasons.append("الرابط عبارة عن رقم IP وليس اسم موقع")
    if host.count("-") >= 2:
        score += 10; reasons.append("الدومين فيه شرطات كثيرة")
    return score, reasons, host

# ---------- 4) دمج النتائج ----------
def analyze(text):
    score, reasons, sensitive = check_text(text)
    lookalike = False
    hosts = []
    for url in find_urls(text):
        s, r, host = check_url(url)
        hosts.append(host)
        score += s
        reasons += r
        if any("يقلّد" in x for x in r):
            lookalike = True
    if sensitive and lookalike:          # قاعدة تجاوز
        score = max(score, 90)
    score = min(score, 100)
    verdict = "خطر" if score >= 60 else "مشكوك" if score >= 30 else "آمن"
    return verdict, score, reasons, hosts

ADVICE = {
    "خطر": ["لا تضغط على أي رابط", "لا ترسل أي رمز أو بيانات", "احذف الرسالة وبلّغ الجهة الرسمية"],
    "مشكوك": ["لا تضغط على الرابط", "تواصل مع الجهة من تطبيقها أو رقمها الرسمي للتأكد"],
    "آمن": ["لم نجد علامات احتيال واضحة، لكن ابقَ حذراً ولا تشارك رموز التحقق مع أحد"],
}

# ---------- 5) الواجهة ----------
st.markdown("<style>.stApp{direction:rtl;text-align:right}</style>", unsafe_allow_html=True)
st.title("تأكد 🛡️ هل الرسالة موثوقة؟")
text = st.text_area("الصق الرسالة هنا", height=150)

if st.button("افحص") and text.strip():
    verdict, score, reasons, hosts = analyze(text)
    box = {"خطر": st.error, "مشكوك": st.warning, "آمن": st.success}[verdict]
    box(f"النتيجة: {verdict} (درجة الخطورة {score}/100)")
    st.progress(score / 100)
    if reasons:
        st.write("**الأسباب:**")
        for r in reasons:
            st.write("-", r)
    st.write("**وش أسوي؟**")
    for a in ADVICE[verdict]:
        st.write("-", a)
    st.caption("هذي أداة مساعدة وليست حكماً نهائياً.")
    