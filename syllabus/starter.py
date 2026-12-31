"""The starter library: common syllabi, loaded unpublished by load_starter_syllabus.

Topic lines:    key | English | Hindi | minutes | level (b, i or a)
Template items: subject: key key!   ("!" marks a high priority)
Exam lists were checked on 31 December 2026. Exam boards change them, so compare a list
with the official notification before publishing it.
"""

from accounts.models import Level

from .library import read_library
from .models import Category, Priority

LEVELS = {"b": Level.BEGINNER, "i": Level.INTERMEDIATE, "a": Level.ADVANCED}

SUBJECTS = {
    "python": ("Python", "पाइथन"),
    "java": ("Java", "जावा"),
    "web": ("Web development", "वेब डेवलपमेंट"),
    "sql": ("SQL and databases", "SQL और डेटाबेस"),
    "dsa": ("Data structures and algorithms", "डेटा स्ट्रक्चर और एल्गोरिदम"),
    "computer": ("Computer awareness", "कंप्यूटर ज्ञान"),
    "quant": ("Quantitative aptitude", "गणित अभियोग्यता"),
    "reasoning": ("Reasoning", "तर्कशक्ति"),
    "english": ("English", "अंग्रेज़ी"),
    "gk": ("General awareness", "सामान्य ज्ञान"),
    "entrance-maths": ("Entrance mathematics", "प्रवेश परीक्षा गणित"),
    "maths-10": ("Class 10 Mathematics", "कक्षा 10 गणित"),
    "science-10": ("Class 10 Science", "कक्षा 10 विज्ञान"),
    "ssc": ("SSC exams", "SSC परीक्षाएँ"),
    "railway": ("Railway exams", "रेलवे परीक्षाएँ"),
    "banking": ("Banking exams", "बैंकिंग परीक्षाएँ"),
    "upsc": ("Civil services", "सिविल सेवा"),
    "mca": ("MCA entrance", "MCA प्रवेश परीक्षा"),
}

_TOPICS = {
    "python": """
intro | Introduction and setup | परिचय और सेटअप | 45 | b
variables | Variables and input | वेरिएबल और इनपुट | 45 | b
types | Data types and operators | डेटा टाइप और ऑपरेटर | 60 | b
conditions | Conditions | कंडीशन (if-else) | 60 | b
loops | Loops | लूप | 90 | b
strings | Strings | स्ट्रिंग | 60 | b
lists | Lists and tuples | लिस्ट और टपल | 90 | b
dicts | Dictionaries and sets | डिक्शनरी और सेट | 90 | b
functions | Functions | फ़ंक्शन | 90 | b
first-project | Small project | छोटा प्रोजेक्ट | 180 | b
files | Files | फ़ाइलें | 60 | i
errors | Errors and exceptions | एरर और एक्सेप्शन | 60 | i
modules | Modules and packages | मॉड्यूल और पैकेज | 60 | i
oop | Classes and objects | क्लास और ऑब्जेक्ट | 120 | i
inheritance | Inheritance and special methods | इनहेरिटेंस और स्पेशल मेथड | 120 | i
comprehensions | Comprehensions and generators | कॉम्प्रिहेंशन और जेनरेटर | 90 | i
testing | Testing | टेस्टिंग | 90 | i
apis | Working with web APIs | वेब API के साथ काम | 90 | i
decorators | Decorators and context managers | डेकोरेटर और कॉन्टेक्स्ट मैनेजर | 120 | a
typing | Type hints | टाइप हिंट | 60 | a
concurrency | Threads, processes and asyncio | थ्रेड, प्रोसेस और asyncio | 180 | a
databases | Working with databases | डेटाबेस के साथ काम | 120 | a
performance | Profiling and performance | प्रोफ़ाइलिंग और परफ़ॉर्मेंस | 90 | a
packaging | Packaging and deployment | पैकेजिंग और डिप्लॉयमेंट | 90 | a
""",
    "java": """
intro | Introduction and setup | परिचय और सेटअप | 60 | b
types | Variables, types and operators | वेरिएबल, टाइप और ऑपरेटर | 60 | b
conditions | Conditions | कंडीशन | 60 | b
loops | Loops | लूप | 90 | b
arrays | Arrays and strings | ऐरे और स्ट्रिंग | 90 | b
methods | Methods | मेथड | 60 | b
classes | Classes and objects | क्लास और ऑब्जेक्ट | 120 | b
inheritance | Inheritance and interfaces | इनहेरिटेंस और इंटरफ़ेस | 120 | b
exceptions | Exceptions | एक्सेप्शन | 60 | b
collections | Collections and generics | कलेक्शन और जेनेरिक्स | 120 | b
project | Small project | छोटा प्रोजेक्ट | 180 | b
""",
    "web": """
how-web-works | How the web works | वेब कैसे काम करता है | 45 | b
html | HTML pages and forms | HTML पेज और फ़ॉर्म | 120 | b
css | CSS basics | CSS की शुरुआत | 120 | b
layout | Flexbox and grid | फ़्लेक्सबॉक्स और ग्रिड | 120 | b
responsive | Responsive design | रिस्पॉन्सिव डिज़ाइन | 90 | b
js | JavaScript basics | जावास्क्रिप्ट की शुरुआत | 180 | b
dom | Changing pages with JavaScript | जावास्क्रिप्ट से पेज बदलना | 120 | b
fetch | Loading data from an API | API से डेटा लाना | 120 | b
git | Git and GitHub | Git और GitHub | 90 | b
project | Build and publish a website | वेबसाइट बनाकर पब्लिश करना | 240 | b
""",
    "sql": """
intro | Databases and tables | डेटाबेस और टेबल | 45 | b
select | Reading data with SELECT | SELECT से डेटा पढ़ना | 60 | b
filter | Filtering and sorting | फ़िल्टर और सॉर्ट | 60 | b
aggregate | Grouping and totals | ग्रुप और टोटल | 90 | b
joins | Joins | जॉइन | 120 | b
subqueries | Subqueries | सबक्वेरी | 90 | b
change | Adding, changing and deleting data | डेटा जोड़ना, बदलना और हटाना | 60 | b
design | Table design and keys | टेबल डिज़ाइन और की | 120 | b
indexes | Indexes and transactions | इंडेक्स और ट्रांज़ैक्शन | 90 | b
""",
    "dsa": """
complexity | Time and space complexity | टाइम और स्पेस कॉम्प्लेक्सिटी | 90 | i
arrays | Arrays and strings | ऐरे और स्ट्रिंग | 180 | i
recursion | Recursion | रिकर्शन | 120 | i
searching | Searching and sorting | सर्चिंग और सॉर्टिंग | 180 | i
linked-lists | Linked lists | लिंक्ड लिस्ट | 120 | i
stacks | Stacks and queues | स्टैक और क्यू | 120 | i
hashing | Hash tables | हैश टेबल | 120 | i
trees | Trees | ट्री | 180 | i
heaps | Heaps | हीप | 90 | i
graphs | Graphs | ग्राफ़ | 240 | i
greedy | Greedy algorithms | ग्रीडी एल्गोरिदम | 120 | i
dp | Dynamic programming | डायनेमिक प्रोग्रामिंग | 300 | i
""",
    "computer": """
hardware | Computer basics and hardware | कंप्यूटर की बुनियाद और हार्डवेयर | 90 | b
files | Windows, files and folders | विंडोज़, फ़ाइलें और फ़ोल्डर | 60 | b
typing | Typing practice | टाइपिंग अभ्यास | 300 | b
word | Writing documents | डॉक्यूमेंट बनाना | 120 | b
excel | Spreadsheets | स्प्रेडशीट | 240 | b
slides | Presentations | प्रेज़ेंटेशन | 90 | b
internet | Internet and email | इंटरनेट और ईमेल | 60 | b
safety | Online safety | ऑनलाइन सुरक्षा | 60 | b
representation | Data representation | डेटा का निरूपण | 120 | i
os | Software and operating systems | सॉफ़्टवेयर और ऑपरेटिंग सिस्टम | 120 | i
networks | Networks and the internet | नेटवर्क और इंटरनेट | 120 | i
dbms | Databases and programming concepts | डेटाबेस और प्रोग्रामिंग की अवधारणाएँ | 150 | i
""",
    "quant": """
numbers | Number system | संख्या पद्धति | 120 | b
simplification | Simplification, decimals and fractions | सरलीकरण, दशमलव और भिन्न | 90 | b
hcf-lcm | HCF and LCM | HCF और LCM | 60 | b
percentage | Percentage | प्रतिशत | 90 | b
ratio | Ratio and proportion | अनुपात और समानुपात | 90 | b
average | Average | औसत | 60 | b
profit-loss | Profit, loss and discount | लाभ, हानि और छूट | 120 | b
interest | Simple and compound interest | साधारण और चक्रवृद्धि ब्याज | 120 | b
mixture | Mixture and alligation | मिश्रण और एलिगेशन | 90 | b
partnership | Partnership | साझेदारी | 60 | b
time-work | Time and work, pipes | समय और कार्य, पाइप | 120 | b
speed | Time, speed and distance | समय, चाल और दूरी | 150 | b
algebra | Algebra | बीजगणित | 150 | b
quadratic | Linear and quadratic equations | रैखिक और द्विघात समीकरण | 90 | b
surds | Surds, indices and square roots | करणी, घातांक और वर्गमूल | 60 | b
geometry | Geometry | ज्यामिति | 240 | b
mensuration | Mensuration | क्षेत्रमिति | 180 | b
trigonometry | Trigonometry, heights and distances | त्रिकोणमिति, ऊँचाई और दूरी | 180 | b
data | Data interpretation | आँकड़ों की व्याख्या | 180 | b
statistics | Elementary statistics | प्रारंभिक सांख्यिकी | 90 | b
number-series | Number series | संख्या श्रृंखला | 60 | b
sufficiency | Data sufficiency | आँकड़ों की पर्याप्तता | 90 | b
""",
    "reasoning": """
analogy | Analogy | सादृश्यता | 60 | b
classification | Classification, similarities and differences | वर्गीकरण, समानता और अंतर | 60 | b
series | Number and letter series | संख्या और अक्षर श्रृंखला | 90 | b
coding | Coding and decoding | कोडिंग और डिकोडिंग | 90 | b
relations | Blood relations | रक्त संबंध | 60 | b
direction | Direction sense | दिशा ज्ञान | 60 | b
ranking | Order and ranking | क्रम और रैंकिंग | 60 | b
venn | Venn diagrams | वेन आरेख | 45 | b
syllogism | Syllogism | न्याय निगमन | 90 | b
inequality | Inequalities | असमानताएँ | 60 | b
seating | Seating arrangement | बैठक व्यवस्था | 180 | b
puzzles | Puzzles | पहेलियाँ | 180 | b
input-output | Input and output | इनपुट और आउटपुट | 90 | b
operations | Mathematical operations | गणितीय संक्रियाएँ | 45 | b
statements | Statements and conclusions | कथन और निष्कर्ष | 90 | b
figures | Figures, folding and visual patterns | आकृतियाँ, मोड़ना और दृश्य पैटर्न | 120 | b
analytical | Analytical reasoning and decision making | विश्लेषणात्मक तर्क और निर्णय लेना | 120 | b
""",
    "english": """
comprehension | Reading comprehension | गद्यांश समझना | 150 | b
grammar | Grammar essentials | ज़रूरी व्याकरण | 240 | b
errors | Error detection and correction | गलती पहचानना और सुधारना | 120 | b
blanks | Fill in the blanks and cloze test | रिक्त स्थान और क्लोज़ टेस्ट | 90 | b
jumbles | Sentence rearrangement | वाक्य क्रम | 90 | b
vocabulary | Vocabulary, synonyms and antonyms | शब्दावली, पर्यायवाची और विलोम | 180 | b
idioms | Idioms and one-word substitution | मुहावरे और एक शब्द | 90 | b
technical | Technical writing and usage | तकनीकी लेखन और प्रयोग | 60 | b
sounds | Sounds and pronunciation | ध्वनियाँ और उच्चारण | 90 | b
introductions | Greetings and introductions | अभिवादन और परिचय | 60 | b
simple-sentences | Simple sentences | सरल वाक्य | 120 | b
tenses | Tenses in daily use | रोज़मर्रा में काल का प्रयोग | 180 | b
questions | Asking and answering questions | सवाल पूछना और जवाब देना | 90 | b
daily | Everyday conversations | रोज़ की बातचीत | 180 | b
listening | Listening practice | सुनने का अभ्यास | 180 | b
phone | Phone calls and messages | फ़ोन कॉल और संदेश | 60 | b
interview | Job interviews | नौकरी का इंटरव्यू | 120 | b
""",
    "gk": """
current | Current affairs | समसामयिकी | 600 | b
early-history | Ancient and medieval history | प्राचीन और मध्यकालीन इतिहास | 300 | b
modern-history | Modern history and freedom movement | आधुनिक इतिहास और स्वतंत्रता आंदोलन | 300 | b
culture | Art, culture and literature | कला, संस्कृति और साहित्य | 180 | b
geography | Geography of India and the world | भारत और विश्व का भूगोल | 360 | b
polity | Polity and governance | राजव्यवस्था और शासन | 360 | b
economy | Economy and development | अर्थव्यवस्था और विकास | 300 | b
science | General science | सामान्य विज्ञान | 360 | b
environment | Environment and ecology | पर्यावरण और पारिस्थितिकी | 240 | b
technology | Science and technology news | विज्ञान और प्रौद्योगिकी | 120 | b
sports | Sports, awards and personalities | खेल, पुरस्कार और व्यक्तित्व | 90 | b
organisations | Indian and world organisations | भारतीय और विश्व संगठन | 90 | b
schemes | Government programmes | सरकारी योजनाएँ | 90 | b
""",
    "entrance-maths": """
sets | Set theory and logic | समुच्चय सिद्धांत और तर्क | 180 | i
algebra | Algebra | बीजगणित | 360 | i
coordinate | Coordinate geometry | निर्देशांक ज्यामिति | 300 | i
calculus | Calculus | कलन | 420 | i
trigonometry | Trigonometry | त्रिकोणमिति | 240 | i
probability | Probability and statistics | प्रायिकता और सांख्यिकी | 300 | i
""",
    "maths-10": """
real-numbers | Real numbers | वास्तविक संख्याएँ | 180 | b
polynomials | Polynomials | बहुपद | 180 | b
linear | Pair of linear equations | दो चर वाले रैखिक समीकरण युग्म | 240 | b
quadratic | Quadratic equations | द्विघात समीकरण | 240 | b
progressions | Arithmetic progressions | समांतर श्रेढ़ियाँ | 180 | b
triangles | Triangles | त्रिभुज | 240 | b
coordinate | Coordinate geometry | निर्देशांक ज्यामिति | 180 | b
trigonometry | Introduction to trigonometry | त्रिकोणमिति का परिचय | 240 | b
heights | Applications of trigonometry | त्रिकोणमिति के अनुप्रयोग | 150 | b
circles | Circles | वृत्त | 150 | b
circle-areas | Areas related to circles | वृत्तों से संबंधित क्षेत्रफल | 150 | b
solids | Surface areas and volumes | पृष्ठीय क्षेत्रफल और आयतन | 180 | b
statistics | Statistics | सांख्यिकी | 180 | b
probability | Probability | प्रायिकता | 120 | b
""",
    "science-10": """
reactions | Chemical reactions and equations | रासायनिक अभिक्रियाएँ और समीकरण | 180 | b
acids | Acids, bases and salts | अम्ल, क्षारक और लवण | 180 | b
metals | Metals and non-metals | धातु और अधातु | 180 | b
carbon | Carbon and its compounds | कार्बन और उसके यौगिक | 240 | b
life | Life processes | जैव प्रक्रम | 240 | b
control | Control and coordination | नियंत्रण और समन्वय | 180 | b
reproduction | How organisms reproduce | जीव जनन कैसे करते हैं | 180 | b
heredity | Heredity | आनुवंशिकता | 150 | b
light | Light: reflection and refraction | प्रकाश: परावर्तन और अपवर्तन | 240 | b
eye | The human eye and the colourful world | मानव नेत्र और रंगबिरंगा संसार | 120 | b
electricity | Electricity | विद्युत | 240 | b
magnetism | Magnetic effects of electric current | विद्युत धारा के चुंबकीय प्रभाव | 180 | b
environment | Our environment | हमारा पर्यावरण | 90 | b
""",
}


def _parse_topics(text):
    lines = []
    for line in text.strip().splitlines():
        key, title, title_hi, minutes, level = (part.strip() for part in line.split("|"))
        lines.append((key, title, title_hi, int(minutes), LEVELS[level]))
    return lines


TOPICS = {subject: _parse_topics(text) for subject, text in _TOPICS.items()}


CATEGORIES = {
    "ssc": Category.GOVERNMENT,
    "railway": Category.GOVERNMENT,
    "banking": Category.GOVERNMENT,
    "upsc": Category.GOVERNMENT,
    "mca": Category.ENTRANCE,
    "maths-10": Category.SCHOOL,
    "science-10": Category.SCHOOL,
    "english": Category.LANGUAGES,
    "computer": Category.SKILLS,
}
TO_CHECK = {Category.GOVERNMENT, Category.ENTRANCE, Category.SCHOOL}


def _template(slug, subject, titles, level, keywords, items, *, source="", in_order=False):
    parsed = []
    for line in items.strip().splitlines():
        topic_subject, keys = line.split(":")
        for key in keys.split():
            priority = Priority.HIGH if key.endswith("!") else Priority.MEDIUM
            parsed.append((f"{topic_subject.strip()}.{key.rstrip('!')}", priority))
    category = CATEGORIES.get(subject, Category.CODING)
    return {
        "slug": slug,
        "category": category,
        "needs_check": category in TO_CHECK,
        "subject": subject,
        "title": titles[0],
        "title_hi": titles[1],
        "level": LEVELS[level],
        "keywords": keywords,
        "source": source or "Written for StudyMate.",
        "items": parsed,
        "in_order": in_order,
    }


_CODING = "coding programming code developer software कोडिंग प्रोग्रामिंग "
_GOVERNMENT = "government govt sarkari naukri job सरकारी नौकरी competitive "
_SCHOOL = "class 10 10th tenth ten x board boards cbse ncert school matric कक्षा दसवीं दसवी बोर्ड "

TEMPLATES = [
    _template(
        "python-beginner",
        "python",
        ("Python for beginners", "शुरुआती लोगों के लिए पाइथन"),
        "b",
        _CODING + "python पायथन beginner basic",
        "python: intro variables types conditions! loops! strings lists! dicts functions! "
        "first-project",
        in_order=True,
    ),
    _template(
        "python-intermediate",
        "python",
        ("Python: next steps", "पाइथन: अगला कदम"),
        "i",
        _CODING + "python पायथन intermediate oop",
        "python: files errors! modules oop! inheritance comprehensions testing apis",
        in_order=True,
    ),
    _template(
        "python-advanced",
        "python",
        ("Advanced Python", "एडवांस पाइथन"),
        "a",
        _CODING + "python पायथन advanced",
        "python: decorators! typing concurrency! databases performance packaging",
        in_order=True,
    ),
    _template(
        "java-beginner",
        "java",
        ("Java for beginners", "शुरुआती लोगों के लिए जावा"),
        "b",
        _CODING + "java beginner basic",
        "java: intro types conditions loops! arrays methods classes! inheritance! exceptions "
        "collections project",
        in_order=True,
    ),
    _template(
        "web-development",
        "web",
        ("Web development for beginners", "शुरुआती लोगों के लिए वेब डेवलपमेंट"),
        "b",
        _CODING + "website frontend html css javascript js वेबसाइट",
        "web: how-web-works html! css! layout responsive js! dom fetch git project",
        in_order=True,
    ),
    _template(
        "sql",
        "sql",
        ("SQL for beginners", "शुरुआती लोगों के लिए SQL"),
        "b",
        _CODING + "sql mysql database dbms data डेटाबेस",
        "sql: intro select! filter aggregate joins! subqueries change design indexes",
        in_order=True,
    ),
    _template(
        "dsa",
        "dsa",
        ("Data structures and algorithms", "डेटा स्ट्रक्चर और एल्गोरिदम"),
        "i",
        _CODING + "dsa placement interview algorithm",
        "dsa: complexity arrays! recursion searching linked-lists stacks hashing! trees! heaps "
        "graphs! greedy dp!",
        in_order=True,
    ),
    _template(
        "computer-basics",
        "computer",
        ("Computer basics", "कंप्यूटर की बुनियादी जानकारी"),
        "b",
        "computer basic ccc ms office word excel powerpoint typing कंप्यूटर टाइपिंग",
        "computer: hardware files! typing word! excel! slides internet safety!",
    ),
    _template(
        "spoken-english",
        "english",
        ("Spoken English", "अंग्रेज़ी बोलना सीखें"),
        "b",
        "english spoken speaking bolna communication conversation language इंग्लिश अंग्रेजी बोलना",
        "english: sounds introductions simple-sentences! tenses! questions daily! listening! "
        "vocabulary phone interview",
    ),
    _template(
        "ssc-cgl-tier-1",
        "ssc",
        ("SSC CGL Tier 1", "SSC CGL टियर 1"),
        "i",
        _GOVERNMENT + "ssc cgl chsl staff selection commission एसएससी",
        """
quant: numbers simplification percentage! ratio! average surds profit-loss! interest mixture
quant: partnership time-work! speed! algebra! geometry! mensuration! trigonometry! data
reasoning: analogy classification series! coding! operations venn syllogism! statements figures!
english: grammar! errors! blanks vocabulary! idioms comprehension!
gk: current! early-history modern-history! culture geography! polity! economy science! environment
""",
        source="Indicative Tier-I syllabus on the SATHEE (IIT Kanpur) page, based on the 2025 SSC "
        "notification: https://satheessc.iitk.ac.in/sathee-ssc/ssc-exams/ssc-cgl/ssc-details/"
        "syllabus-of-exam. Compare with ssc.gov.in.",
    ),
    _template(
        "rrb-ntpc-cbt-1",
        "railway",
        ("RRB NTPC CBT 1", "RRB NTPC CBT 1"),
        "b",
        _GOVERNMENT + "railway railways rail rrb ntpc group रेलवे",
        """
quant: numbers simplification hcf-lcm percentage! ratio! mensuration time-work! speed! interest
quant: profit-loss! algebra geometry trigonometry statistics
reasoning: analogy series! coding! operations classification relations! analytical syllogism!
reasoning: venn puzzles! statements
gk: current! sports culture science! modern-history! geography! polity! technology organisations
gk: environment economy schemes
computer: hardware
""",
        source="Topic list at https://www.careerpower.in/rrb-ntpc-syllabus.html, a coaching site. "
        "Compare with the official RRB notification.",
    ),
    _template(
        "ibps-po-prelims",
        "banking",
        ("IBPS PO Prelims", "IBPS PO प्रीलिम्स"),
        "i",
        _GOVERNMENT + "bank banking ibps po sbi clerk बैंक बैंकिंग",
        """
quant: simplification! number-series! percentage ratio! average mixture partnership profit-loss
quant: interest! time-work! speed! quadratic! data! sufficiency
reasoning: inequality! syllogism! coding! relations direction ranking series seating! puzzles!
reasoning: input-output statements
english: comprehension! grammar errors! blanks! jumbles! vocabulary idioms
""",
        source="Compiled from past papers by https://www.ixambee.com/exams/ibps-po-syllabus. IBPS "
        "publishes the sections but no detailed topic list.",
    ),
    _template(
        "upsc-prelims",
        "upsc",
        ("UPSC Civil Services Prelims", "UPSC सिविल सेवा प्रीलिम्स"),
        "a",
        _GOVERNMENT + "upsc ias ips civil services prelims csat pcs यूपीएससी आईएएस सिविल सेवा",
        """
gk: early-history modern-history! culture geography! polity! economy! environment! science
gk: technology schemes organisations current!
english: comprehension
reasoning: analytical statements series
quant: numbers percentage ratio average speed data!
""",
        source="Prelims Paper I and CSAT outline at https://vajiramandravi.com/upsc-exam/?p=24845, "
        "split into study topics by StudyMate. Compare with upsc.gov.in.",
    ),
    _template(
        "nimcet",
        "mca",
        ("NIMCET (MCA entrance)", "NIMCET (MCA प्रवेश परीक्षा)"),
        "i",
        "mca nimcet entrance nit master computer applications एमसीए प्रवेश",
        """
entrance-maths: sets! algebra! coordinate! calculus! trigonometry probability!
reasoning: analytical! series coding relations seating! puzzles! syllogism figures
quant: data
computer: hardware representation! os networks dbms
dsa: arrays stacks trees graphs
english: vocabulary grammar comprehension technical
""",
        source="NIMCET 2026 outline at https://collegedunia.com/exams/nimcet/syllabus, split into "
        "study topics by StudyMate. Compare with the official NIMCET brochure.",
    ),
    _template(
        "class-10-maths",
        "maths-10",
        ("Class 10 Mathematics", "कक्षा 10 गणित"),
        "b",
        _SCHOOL + "maths math mathematics ganit गणित",
        "maths-10: real-numbers polynomials linear! quadratic! progressions triangles! coordinate "
        "trigonometry! heights circles circle-areas solids statistics! probability",
        source="Chapters of the NCERT Class 10 textbook (rationalised edition). "
        "Compare with the current book at ncert.nic.in.",
    ),
    _template(
        "class-10-science",
        "science-10",
        ("Class 10 Science", "कक्षा 10 विज्ञान"),
        "b",
        _SCHOOL + "science vigyan physics chemistry biology विज्ञान",
        "science-10: reactions! acids metals carbon! life! control reproduction heredity light! "
        "eye electricity! magnetism environment",
        source="Chapters of the NCERT Class 10 textbook (rationalised edition). "
        "Compare with the current book at ncert.nic.in.",
    ),
]

TEMPLATES += read_library(SUBJECTS, TOPICS)

# StudyMate is for adults, because of the terms of the AI provider. The school files stay, since
# entrance exams share their topics, but children's lists are not offered.
FOR_CHILDREN = {"navodaya-class-6-entrance-jnvst"}
TEMPLATES = [
    template
    for template in TEMPLATES
    if template["category"] != Category.SCHOOL and template["slug"] not in FOR_CHILDREN
]
