"""
Pusula Havalimanı İşletmeleri — ajanik kriz masası.

Kullanım:
    python main.py              # gerçek modellerle (Gemini + Groq)
    python main.py --offline    # anahtarsız deneme (model çağrılmaz)
    python main.py --check      # anahtarları ve modelleri test et
"""
import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

from company import Company                      # noqa: E402
from company.llm import LLMError, build_client   # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")     # Turkish characters on Windows


def check() -> int:
    ok = True
    for provider in ("gemini", "groq"):
        try:
            client = build_client(provider)
            answer = client.complete("Kısa yanıt ver.", "Sadece 'hazır' yaz.")
            print(f"[OK]   {client.describe():<40} -> {answer[:40]}")
        except LLMError as exc:
            ok = False
            print(f"[HATA] {provider}: {exc}")
    return 0 if ok else 1


def main() -> int:
    p = argparse.ArgumentParser(description="Pusula Havalimanı ajanik kriz masası")
    p.add_argument("--offline", action="store_true", help="model çağırmadan deneme koşusu")
    p.add_argument("--check", action="store_true", help="API anahtarlarını test et")
    p.add_argument("--scenario", default=str(ROOT / "data" / "sis_gecesi.json"))
    args = p.parse_args()

    if args.check:
        return check()
    try:
        company = Company(offline=args.offline)
        log_path = company.handle(Path(args.scenario))
    except LLMError as exc:
        print(f"\nHATA: {exc}\nİpucu: .env dosyasını kontrol edin veya --check ile test edin.")
        return 1
    print(f"\nKayıt dosyası: {log_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
