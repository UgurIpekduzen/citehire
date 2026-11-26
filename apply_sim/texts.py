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
    "nav_saved": "Kaydedilenler",
    "nav_applications": "Başvurularım",
    "filter_label": "Filtreler",
    "filter_work": "Çalışma şekli",
    "filter_city": "Şehir",
    "filter_level": "Seviye",
    "filter_all": "Hepsi",
    "sort_label": "Sırala",
    "sort_new": "En yeni",
    "sort_old": "En eski",
    "sort_title": "Başlığa göre",
    "work_office": "Ofisten",
    "work_hybrid": "Hibrit",
    "work_remote": "Uzaktan",
    "level_junior": "Başlangıç",
    "level_mid": "Orta seviye",
    "level_senior": "Kıdemli",
    "posted": "{n} gün önce",
    "posted_one": "Dün",
    "pager_label": "Sayfalar",
    "js_prev": "Önceki",
    "js_next": "Sonraki",
    "js_page": "Sayfa {n}",
    "full_time": "Tam zamanlı",
    "recent_title": "Son baktığım ilanlar",
    "saved_title": "Kaydedilenler",
    "saved_sub": "Bu liste yalnızca bu tarayıcıda tutulur.",
    "apps_title": "Başvurularım",
    "apps_sub": (
        "Bu liste yalnızca bu tarayıcıda tutulur; başvurunuzun durumunu "
        "göstermez."
    ),
    "similar_title": "Benzer ilanlar",
    "company_title": "Açık ilanlar",
    "company_none": "Bu şirketin açık ilanı yok.",
    "loading": "Yükleniyor",
    "js_save": "İlanı kaydet",
    "js_saved": "Kaydedildi",
    "js_share": "Bağlantıyı kopyala",
    "js_copied": "Bağlantı kopyalandı",
    "js_copy_failed": "Bağlantı kopyalanamadı",
    "js_count": "{n} ilan bulundu",
    "js_read_more": "Devamını oku",
    "js_read_less": "Daha az göster",
    "js_remove": "Kaldır",
    "js_saved_empty": (
        'Henüz kaydedilmiş ilan yok. Bir ilanda "İlanı kaydet" '
        "düğmesine basın."
    ),
    "js_apps_empty": "Bu tarayıcıdan henüz başvuru yapmadınız.",
    "js_applied_chip": "Başvuruldu",
    "js_applied_on": "Başvuruldu · {date}",
    "js_applied_note": (
        "Bu ilana bu tarayıcıdan zaten başvurdunuz. Yeniden başvurursanız "
        "aynı başvuru olarak sayılır."
    ),
    "lang_label": "Dil",
    "theme_to_dark": "Karanlık temaya geçin",
    "theme_to_light": "Açık temaya geçin",
    "title_jobs": "İlanlar",
    "hero_title": "Size uygun işi bulun",
    "hero_sub": "Yayındaki ilanlara bakın, CV'nizi yükleyerek başvurun.",
    "search_label": "İlan ara",
    "search_placeholder": "İlan ya da şirket ara (ör. backend, satış)",
    "card_button": "İlana bak ve başvur",
    "no_jobs": "Şu an yayında ilan yok.",
    "list_down": "İlanlar şu an alınamıyor. Biraz sonra yeniden deneyin.",
    "no_match": "Aramanızla eşleşen ilan yok.",
    "back_all": "← Tüm ilanlar",
    "apply_title": "Bu ilana başvur",
    "who_name": "Ad soyad",
    "who_email": "E-posta",
    "who_phone": "Telefon (isteğe bağlı)",
    "who_code": "Ülke kodu",
    "m_no_name": "Başvurmak için adınızı ve e-posta adresinizi yazın.",
    "js_no_name": "Adınızı ve e-posta adresinizi yazın.",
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
        "Hangi veriler: formda yazdığınız ad, e-posta ve telefon, CV "
        "dosyanız ve CV'nizde yazan iletişim bilgileri ve bağlantılar."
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
        "Ne kadar kalır: Bu simülasyonda bir saklama süresi tanımlı değildir; "
        "verileriniz demo veritabanında kalır."
    ),
    "notice_withdraw": (
        "Geri çekme: Verilerinizin silinmesini işe alım ekibine yazarak "
        "isteyebilirsiniz; silinen veri geri getirilemez."
    ),
    "notice_sample": (
        "Bu metin simülasyon için yazılmış bir örnektir; hukuki bir metin "
        "değildir."
    ),
    "apply_button": "Başvur",
    "receipt_title": "Başvurunuz alındı",
    "receipt_note": (
        "Başvurunuz için teşekkürler. Bu sitede size e-posta gönderilmez."
    ),
    "gone_title": "İlan bulunamadı",
    "gone_text": "Bu ilan bulunamadı ya da artık yayında değil.",
    "down_title": "Ulaşılamadı",
    "down_text": "İlan hizmetine ulaşılamadı. Biraz sonra yeniden deneyin.",
    "back_jobs": "İlanlara dön",
    "m_received": "Başvurunuz alındı.",
    "m_no_consent": "Başvurmak için onam kutusunu işaretlemelisiniz.",
    "m_again": "Bu ilana daha önce başvurmuştunuz.",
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
    "nav_saved": "Saved jobs",
    "nav_applications": "My applications",
    "filter_label": "Filters",
    "filter_work": "Work style",
    "filter_city": "City",
    "filter_level": "Level",
    "filter_all": "All",
    "sort_label": "Sort by",
    "sort_new": "Newest",
    "sort_old": "Oldest",
    "sort_title": "Title",
    "work_office": "On site",
    "work_hybrid": "Hybrid",
    "work_remote": "Remote",
    "level_junior": "Entry level",
    "level_mid": "Mid level",
    "level_senior": "Senior",
    "posted": "{n} days ago",
    "posted_one": "Yesterday",
    "pager_label": "Pages",
    "js_prev": "Previous",
    "js_next": "Next",
    "js_page": "Page {n}",
    "full_time": "Full time",
    "recent_title": "Recently viewed",
    "saved_title": "Saved jobs",
    "saved_sub": "This list is kept only in this browser.",
    "apps_title": "My applications",
    "apps_sub": (
        "This list is kept only in this browser; it does not show the state "
        "of your application."
    ),
    "similar_title": "Similar jobs",
    "company_title": "Open jobs",
    "company_none": "This company has no open jobs.",
    "loading": "Loading",
    "js_save": "Save job",
    "js_saved": "Saved",
    "js_share": "Copy link",
    "js_copied": "Link copied",
    "js_copy_failed": "The link could not be copied",
    "js_count": "{n} jobs found",
    "js_read_more": "Read more",
    "js_read_less": "Show less",
    "js_remove": "Remove",
    "js_saved_empty": ('No saved jobs yet. Press "Save job" on a posting.'),
    "js_apps_empty": "You have not applied from this browser yet.",
    "js_applied_chip": "Applied",
    "js_applied_on": "Applied · {date}",
    "js_applied_note": (
        "You already applied to this job from this browser. Applying again "
        "counts as the same application."
    ),
    "lang_label": "Language",
    "theme_to_dark": "Switch to the dark theme",
    "theme_to_light": "Switch to the light theme",
    "title_jobs": "Jobs",
    "hero_title": "Find the job that suits you",
    "hero_sub": "Look at the open postings and apply by uploading your CV.",
    "search_label": "Search jobs",
    "search_placeholder": "Search jobs or companies (e.g. backend, sales)",
    "card_button": "View the job and apply",
    "no_jobs": "There are no open postings now.",
    "list_down": "The postings cannot be loaded now. Try again in a moment.",
    "no_match": "No posting matches your search.",
    "back_all": "← All jobs",
    "apply_title": "Apply for this job",
    "who_name": "Full name",
    "who_email": "Email",
    "who_phone": "Phone (optional)",
    "who_code": "Country code",
    "m_no_name": "Write your name and e-mail address to apply.",
    "js_no_name": "Write your name and e-mail address.",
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
        "Which data: the name, e-mail and phone you type in the form, your "
        "CV file and the contact details and links written in it."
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
        "in the demo database."
    ),
    "notice_withdraw": (
        "Withdrawal: you can ask the hiring team to erase your data by "
        "writing to them; erased data cannot be brought back."
    ),
    "notice_sample": (
        "This text is a sample written for the simulation; it is not a legal "
        "text."
    ),
    "apply_button": "Apply",
    "receipt_title": "Your application was received",
    "receipt_note": ("Thank you for applying. This site sends you no e-mail."),
    "gone_title": "Posting not found",
    "gone_text": "This posting was not found or is no longer open.",
    "down_title": "Unavailable",
    "down_text": (
        "The posting service cannot be reached. Try again in a moment."
    ),
    "back_jobs": "Back to the jobs",
    "m_received": "Your application was received.",
    "m_no_consent": "You must tick the consent box to apply.",
    "m_again": "You had already applied to this job.",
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
