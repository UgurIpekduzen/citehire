"""Every text of the simulated job site, in Turkish and in English.

One dictionary for each language, the same keys in both (a test checks), and
no text written by hand in a page. The language of a request is the `lang`
in the address, else the `lang` cookie, else Turkish. The posting itself is
shown as the API keeps it, in the language it was written in: it is not
translated.

What it does not do: translate a posting, or hold the texts of the CiteHire
application (the simulation has its own and shares nothing with it).
"""

import json
from collections.abc import Mapping

LANGS = ("tr", "en")
DEFAULT = "tr"
COOKIE = "lang"

TR = {
    "site": "İlan Pano",
    "banner": (
        "Bu bir simülasyondur; CiteHire'ın ana uygulamasının parçası "
        "değildir. İlanlar ve başvurular örnek veridir."
    ),
    "footer": "Simülasyon · CiteHire'ın ana uygulamasının parçası değildir",
    "nav_jobs": "İlanlar",
    "nav_withdraw": "Başvurumu geri çek",
    "lang_label": "Dil",
    "theme_to_dark": "Karanlık temaya geçin",
    "theme_to_light": "Açık temaya geçin",
    "title_jobs": "İlanlar",
    "hero_title": "Size uygun işi bulun",
    "hero_sub": "Yayındaki ilanlara bakın, CV'nizi yükleyerek başvurun.",
    "search_label": "İlan ara",
    "search_placeholder": "İlan ara (ör. backend, satış)",
    "card_meta": "Tam zamanlı · Uzaktan/Hibrit · Simülasyon",
    "card_button": "İlana bak ve başvur",
    "no_jobs": "Şu an yayında ilan yok.",
    "list_down": "İlanlar şu an alınamıyor. Biraz sonra yeniden deneyin.",
    "no_match": "Aramanızla eşleşen ilan yok.",
    "back_all": "← Tüm ilanlar",
    "apply_title": "Bu ilana başvur",
    "file_title": "CV'niz",
    "drop_title": "CV dosyanızı buraya bırakın",
    "drop_or": "ya da",
    "drop_choose": "bilgisayarınızdan seçin",
    "drop_types": "PDF, PNG veya JPEG",
    "file_help": (
        "En fazla 10 MB ve 5 sayfa. Her sayfa yerel bir okuma modeliyle "
        "okunur, birkaç saniye sürer."
    ),
    "file_remove": "Kaldır",
    "consent": (
        "CV'min yerel olarak okunmasını ve değerlendirilmesini kabul ediyorum."
    ),
    "notice_title": "Aydınlatma metni",
    "notice_data": (
        "Hangi veriler: CV dosyanız ve CV'nizde yazan ad, e-posta, telefon "
        "ve bağlantılar."
    ),
    "notice_use": (
        "Nasıl işlenir: CV'niz yerel bir okuma modeliyle okunur; kimlik "
        "bilgileriniz CV'nizden ayrılıp şifreli ayrı bir depoda tutulur. "
        "Değerlendirmede yalnızca kimliksiz içerik kullanılır."
    ),
    "notice_identity": (
        "Kimlik bilgileriniz yalnızca bir insan onayladıktan sonra, örneğin "
        "bir görüşme daveti için açılır."
    ),
    "notice_keep": (
        "Ne kadar kalır: Bu simülasyonda bir saklama süresi tanımlı "
        "değildir; verileriniz siz geri çekene kadar demo veritabanında "
        "kalır."
    ),
    "notice_withdraw": (
        "Geri çekme: Başvuru kodunuzla başvurunuzu istediğiniz zaman geri "
        "çekebilir ve verilerinizin silinmesini isteyebilirsiniz. Silinen "
        "veri geri getirilemez."
    ),
    "notice_sample": (
        "Bu metin simülasyon için yazılmış bir örnektir; hukuki bir metin "
        "değildir."
    ),
    "apply_button": "Başvur",
    "receipt_title": "Başvurunuz alındı",
    "receipt_code": "Başvuru kodunuz:",
    "receipt_note": (
        "Bu kodu saklayın: başvurunuzu geri çekmek için gerekir. Bu sitede "
        "size e-posta gönderilmez."
    ),
    "withdraw_title": "Başvurumu geri çek",
    "withdraw_note": (
        "Geri çekmek, CV'nizin, kimlik bilgilerinizin ve bu kodla bağlı tüm "
        "başvurularınızın silinmesi demektir."
    ),
    "withdraw_code": "Başvuru kodu",
    "withdraw_button": "Geri çek",
    "gone_title": "İlan bulunamadı",
    "gone_text": "Bu ilan bulunamadı ya da artık yayında değil.",
    "down_title": "Ulaşılamadı",
    "down_text": "İlan hizmetine ulaşılamadı. Biraz sonra yeniden deneyin.",
    "back_jobs": "İlanlara dön",
    "m_received": "Başvurunuz alındı.",
    "m_no_consent": "Başvurmak için onam kutusunu işaretlemelisiniz.",
    "m_no_code": "Bu kodla açık bir başvuru bulunamadı.",
    "m_withdrawn": "Başvurunuz geri çekildi; verileriniz silindi.",
    "m_again": (
        "Bu ilana daha önce başvurmuştunuz; ilk başvurunuzun kodu geçerli."
    ),
    "m_withdraw_failed": "Başvurunuz şu an geri çekilemedi. Yeniden deneyin.",
    "r_413": "Dosya çok büyük ya da CV çok uzun (en fazla 10 MB ve 5 sayfa).",
    "r_415": "Bu dosya türü desteklenmiyor. PDF, PNG veya JPEG yükleyin.",
    "r_422": "Dosya okunamadı: bozuk, parolalı ya da içinde metin yok.",
    "r_503": (
        "Okuma hizmeti şu an yanıt vermiyor. Biraz sonra yeniden deneyin."
    ),
    "r_409": "Şu an yeni başvuru alınamıyor.",
    "r_other": "Başvurunuz alınamadı. Biraz sonra yeniden deneyin.",
    "js_no_file": "Önce bir CV dosyası seçin.",
    "js_no_consent": "Başvurmak için onam kutusunu işaretleyin.",
    "js_no_code": "Başvuru kodunu yazın.",
    "js_network": "Sunucuya ulaşılamadı. Biraz sonra yeniden deneyin.",
    "js_type": "Bu dosya türü desteklenmiyor. PDF, PNG veya JPEG seçin.",
    "js_big": "Dosya çok büyük (en fazla 10 MB).",
    "js_reading": "CV’niz okunuyor… {seconds} sn",
}

EN = {
    "site": "Job Board",
    "banner": (
        "This is a simulation; it is not a part of the CiteHire "
        "application. The postings and applications are sample data."
    ),
    "footer": "Simulation · not a part of the CiteHire application",
    "nav_jobs": "Jobs",
    "nav_withdraw": "Withdraw my application",
    "lang_label": "Language",
    "theme_to_dark": "Switch to the dark theme",
    "theme_to_light": "Switch to the light theme",
    "title_jobs": "Jobs",
    "hero_title": "Find the job that suits you",
    "hero_sub": "Look at the open postings and apply by uploading your CV.",
    "search_label": "Search jobs",
    "search_placeholder": "Search jobs (e.g. backend, sales)",
    "card_meta": "Full time · Remote/Hybrid · Simulation",
    "card_button": "View the job and apply",
    "no_jobs": "There are no open postings now.",
    "list_down": "The postings cannot be loaded now. Try again in a moment.",
    "no_match": "No posting matches your search.",
    "back_all": "← All jobs",
    "apply_title": "Apply for this job",
    "file_title": "Your CV",
    "drop_title": "Drop your CV file here",
    "drop_or": "or",
    "drop_choose": "choose it from your computer",
    "drop_types": "PDF, PNG or JPEG",
    "file_help": (
        "At most 10 MB and 5 pages. Every page is read by a local reading "
        "model and takes a few seconds."
    ),
    "file_remove": "Remove",
    "consent": "I agree that my CV is read and evaluated locally.",
    "notice_title": "Privacy notice",
    "notice_data": (
        "Which data: your CV file and the name, e-mail, phone and links "
        "written in it."
    ),
    "notice_use": (
        "How it is used: your CV is read by a local reading model; your "
        "identity details are separated from your CV and kept in a separate "
        "encrypted store. Only the content without identity is used in the "
        "evaluation."
    ),
    "notice_identity": (
        "Your identity details are opened only after a person approves, for "
        "example for an interview invitation."
    ),
    "notice_keep": (
        "How long: this simulation has no retention period; your data stays "
        "in the demo database until you withdraw."
    ),
    "notice_withdraw": (
        "Withdrawal: with your application code you can withdraw your "
        "application at any time and ask for your data to be erased. Erased "
        "data cannot be brought back."
    ),
    "notice_sample": (
        "This text is a sample written for the simulation; it is not a legal "
        "text."
    ),
    "apply_button": "Apply",
    "receipt_title": "Your application was received",
    "receipt_code": "Your application code:",
    "receipt_note": (
        "Keep this code: you need it to withdraw your application. This "
        "site sends you no e-mail."
    ),
    "withdraw_title": "Withdraw my application",
    "withdraw_note": (
        "Withdrawing means your CV, your identity details and every "
        "application linked to this code are erased."
    ),
    "withdraw_code": "Application code",
    "withdraw_button": "Withdraw",
    "gone_title": "Posting not found",
    "gone_text": "This posting was not found or is no longer open.",
    "down_title": "Unavailable",
    "down_text": (
        "The posting service cannot be reached. Try again in a moment."
    ),
    "back_jobs": "Back to the jobs",
    "m_received": "Your application was received.",
    "m_no_consent": "You must tick the consent box to apply.",
    "m_no_code": "No open application was found for this code.",
    "m_withdrawn": "Your application was withdrawn; your data was erased.",
    "m_again": (
        "You had already applied to this job; the code of your first "
        "application still works."
    ),
    "m_withdraw_failed": (
        "Your application could not be withdrawn now. Try again."
    ),
    "r_413": (
        "The file is too big or the CV is too long (at most 10 MB and "
        "5 pages)."
    ),
    "r_415": "This file type is not supported. Upload a PDF, PNG or JPEG.",
    "r_422": (
        "The file could not be read: it is broken, protected or has no text."
    ),
    "r_503": (
        "The reading service is not answering now. Try again in a moment."
    ),
    "r_409": "New applications cannot be taken now.",
    "r_other": ("Your application could not be taken. Try again in a moment."),
    "js_no_file": "Choose a CV file first.",
    "js_no_consent": "Tick the consent box to apply.",
    "js_no_code": "Type the application code.",
    "js_network": "The server cannot be reached. Try again in a moment.",
    "js_type": "This file type is not supported. Choose a PDF, PNG or JPEG.",
    "js_big": "The file is too big (at most 10 MB).",
    "js_reading": "Reading your CV… {seconds} s",
}

TEXTS: Mapping[str, Mapping[str, str]] = {"tr": TR, "en": EN}


def pick(requested: str | None) -> str:
    """Return a language the site has; Turkish for anything else."""
    return requested if requested in LANGS else DEFAULT


def t(lang: str, key: str) -> str:
    """Return the text of a key in a language."""
    return TEXTS[pick(lang)][key]


def script_json(lang: str) -> str:
    """Return the texts the page's script needs, as JSON safe in a page.

    The data block is not a script (its type is `application/json`), so the
    content security policy that allows only the site's own scripts leaves it
    alone; a `<` is written as an escape so the block cannot be closed early.
    """
    keys = {k: v for k, v in TEXTS[pick(lang)].items() if k.startswith("js_")}
    return json.dumps(keys, ensure_ascii=False).replace("<", "\\u003c")
