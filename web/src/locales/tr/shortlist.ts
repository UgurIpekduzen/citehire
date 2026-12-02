export const shortlist = {
  'shortlist.title': 'Kısa Liste',
  'shortlist.intro':
    'Havuzdaki {total} adayın hepsine baktık. Her sonucun yanında, CV’den nedenini gösteren bir alıntı var.',
  'shortlist.introApplicants':
    'Havuzdaki {total} CV içinden {count} başvuranı gösteriyoruz. Her sonucun yanında, CV’den nedenini gösteren bir alıntı var.',
  'shortlist.top': 'İlk {count} Aday',
  'shortlist.scope.label': 'Hangi CV’ler gösterilsin',
  'shortlist.scope.all': 'Tüm CV’ler ({count})',
  'shortlist.scope.applicants': 'Başvuranlar ({count})',
  'shortlist.applied': 'Başvurdu',
  'shortlist.check.done': 'Yıl kararı verildi',
  'shortlist.check.chip': 'Yılı doğrulayın: {skills}',
  'shortlist.check.note': 'Bu gereksinim karşılanıyor görünüyor, ama istenen yıl konunun geçtiği cümlede ya da işlerde görünmüyor. Aday kartını açıp kontrol edin.',
  'shortlist.partly.chip': 'Eksik okundu',
  'shortlist.apart.chip': 'Tarih işinden ayrı',
  'shortlist.apart.note': 'Bu CV’de bir tarih hiçbir işin yanında durmuyor: kartta yılları kontrol edin, yıl isteyen bir gereksinim bilinmiyor görünebilir.',
  'shortlist.partly.note': 'Bu CV dosyası düzgün okunamadı: içeriği kontrol edin, skor dosyada olandan azına dayanabilir.',
  'shortlist.showAll': 'Tümünü gösterin ({total})',
  'shortlist.showTop': 'Yalnızca ilk {count} adayı gösterin',
  'shortlist.loading':
    'Adaylar değerlendiriliyor. İlk seferde her CV için model çalışır, bu bir dakika kadar sürebilir.',
  'shortlist.none.title': 'İlan Seçilmedi',
  'shortlist.none.text':
    'Kısa liste, gereksinimlerini onayladığınız bir ilana göre oluşur.',
  'shortlist.none.go': 'İlana gidin',
  'shortlist.emptyPool': 'Havuz boş. Önce CV ekleyin.',
  'shortlist.unapproved.title': 'Gereksinimler henüz onaylanmadı',
  'shortlist.unapproved.text':
    'Aşağıdaki sıralama çıkarılan listeye göre yapıldı. Onaylamak ya da düzeltmek için ilan ekranına dönün.',
  'shortlist.unapproved.go': 'İlana dönün',
  'shortlist.score': 'Skor {score}',
  'shortlist.required': 'Zorunlu {met}/{total}',
  'shortlist.unknown': '{count} belirsiz',
  'shortlist.met': 'Karşılanan: {skills}',
  'shortlist.noneMet': 'Hiçbir gereksinim için kanıt bulunamadı.',
  'shortlist.quote': '“{quote}” · {skill}',
  'shortlist.card': 'Kartı açın',
  'shortlist.card.label': '{pseudonym} kartını açın',
  'shortlist.refreshing': 'Önceki taramanın sonuçları gösteriliyor, güncelleniyor…',
  'shortlist.refreshFailed': 'Aşağıdaki sonuçlar önceki taramadan; yenilenemedi.',
  'shortlist.how.title': 'Yöntem',
  'shortlist.how.scan': 'Tarama · havuzda {count} aday',
  'shortlist.how.score':
    'Skorlama · {candidates} aday, {requirements} gereksinime göre puanlandı',
  'shortlist.how.evidence':
    'Kanıt · {claims} iddianın {quoted} tanesi CV’den alıntılı',
  'shortlist.how.time': '{seconds} saniye · verileriniz bilgisayarınızdan çıkmadı',
  'shortlist.how.weights':
    'Zorunlu gereksinimin ağırlığı {required}, tercih edilenin {preferred}.',
} as const
