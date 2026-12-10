# Pusula Havalimanı İşletmeleri A.Ş. — Ajanik Kriz Masası

**YBS316 Nesne Yönelimli Programlama · Ajanik Şirket Ödevi**
Öğrenci: `AD SOYAD` · No: `OGRENCI_NO` · Şube: `SUBE`
Kaynak kod: bu ZIP dosyası · Video: `VIDEO_BAGLANTISI` *(video dosya olarak yüklendiyse bu satır silinebilir)*

Pusula, hayali **Marmara Kıyı Havalimanı'nı (MKH)** işleten bir şirkettir. Bir kriz anında (sis, pist kapanışı, yolcu şikayeti) altı yapay zekâ ajanı bir kriz masası gibi çalışır. Genel Müdür görevleri dağıtır. Birimler kendi işini yapıp birbirine mesaj bırakır. Sonunda Genel Müdür karar verir.

## Ajanlar

| Ajan | Alan | Model |
|---|---|---|
| Genel Müdür (CEO) | Üst yönetim ve strateji | Gemini |
| Veri Analisti | Bilişim, veri ve ürün | Groq (GPT-OSS 120B) |
| Operasyon Kontrol Merkezi Şefi | Operasyon, lojistik | Groq (GPT-OSS 120B) |
| Hukuk ve Mevzuat Uyum Uzmanı | Finans, hukuk ve İK | Gemini |
| Mali İşler Müdürü | Finans, hukuk ve İK | Groq (GPT-OSS 120B) |
| Yolcu Deneyimi ve İletişim Müdürü | Satış, pazarlama, müşteri | Gemini |

Her ajanın sistem promptu `prompts/` klasöründedir.

## Kurulum

Python 3.10 veya üstü gerekir.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

API anahtarları (ikisi de ücretsiz):
1. Gemini: https://aistudio.google.com/apikey adresinden anahtar alın.
2. Groq: https://console.groq.com/keys adresinden anahtar alın.
3. `.env.example` dosyasını `.env` adıyla kopyalayın ve iki anahtarı yazın.

`.env` dosyası `.gitignore` içindedir ve teslim edilmez.

## Çalıştırma

```bash
python main.py --check      # iki sağlayıcıyı test eder
python main.py              # "Sis Gecesi" senaryosunu gerçek modellerle çalıştırır
python main.py --offline    # anahtarsız deneme (model çağrılmaz, yalnızca akışı gösterir)
```

Her koşu `logs/` klasörüne iki kayıt yazar: okunabilir bir `.log` ve tüm mesajları içeren bir `.json`. Çevrimdışı koşuların adında `OFFLINE_DEMO` yazar; teslim edilen kayıt gerçek bir koşudan alınmıştır.

## Proje yapısı

```
main.py                 giriş noktası
company/
  company.py            Company (Facade/orkestratör) + RunLogger
  agents.py             Agent temel sınıfı, 6 rol alt sınıfı, MessageBoard (Mediator)
  llm.py                LLMClient (Strategy): GeminiClient, GroqClient, OfflineClient
  tools.py              gecikme ve maliyet hesapları (Python, modelden bağımsız)
prompts/                her ajanın sistem promptu (.md)
data/sis_gecesi.json    senaryo: olay, 10 uçuş, şikayet, birim maliyetler, mevzuat özeti
logs/                   koşu kayıtları
```

## OOP nerede?

- **Sınıf ve nesne:** `Agent` bir kalıptır. Her rol bu kalıptan oluşturulmuş bir nesnedir.
- **Kapsülleme:** Sistem promptu, ajan hafızası, API anahtarları ve harcama limitleri gizli (`__`) alanlardadır. Dışarıdan yalnızca salt okunur `property` ile görülürler. Mali İşler'in 250.000 TL limiti kodda uygulanır, yalnızca promptta yazmaz.
- **Kalıtım:** Altı rol `Agent` sınıfından türer ve `respond()` metodunu ortak kullanır. `GeminiClient` ve `GroqClient` sınıfları `LLMClient` sınıfından türer.
- **Çok biçimlilik:** `Company`, her ajanı aynı biçimde `agent.act(gorev, pano, senaryo)` ile çağırır. Veri Analisti önce Python ile hesaplar. Mali İşler limit kontrolü yapar. Yolcu Deneyimi kendi metnini "tazminat sözü" için denetler.
- **Kalıplar:** Facade (`Company.handle`), Mediator (`MessageBoard`: ajanlar birbirini doğrudan çağırmaz), Strategy (`LLMClient`: sağlayıcı değişse de ajan değişmez).

## Yapay zekâ beyanı

Bu projenin kodu, promptları ve dokümantasyonu Claude (Anthropic) yardımıyla hazırlanmıştır. Ayrıntılar raporun "Yapay zekâ beyanı" bölümündedir.
