"""
Deterministic tools. Numbers are computed here in Python, not guessed by
a language model; the agents only interpret them.
"""
from __future__ import annotations

from datetime import datetime, timedelta


def _to_dt(date: str, hhmm: str, start: datetime) -> datetime:
    t = datetime.strptime(f"{date} {hhmm}", "%Y-%m-%d %H:%M")
    if t < start - timedelta(hours=2):  # after midnight -> next day
        t += timedelta(days=1)
    return t


def analyze_flights(scenario: dict) -> dict:
    """Estimate new times and delays once the runway reopens."""
    event = scenario["olay"]
    start = datetime.strptime(f"{event['tarih']} {event['baslangic']}", "%Y-%m-%d %H:%M")
    reopen = start + timedelta(minutes=event["tahmini_kapanis_dakika"])
    gap = timedelta(minutes=event["pist_acilinca_hareket_araligi_dakika"])

    flights = sorted(scenario["ucuslar"],
                     key=lambda f: _to_dt(event["tarih"], f["planlanan"], start))
    slot = reopen
    rows = []
    for f in flights:
        planned = _to_dt(event["tarih"], f["planlanan"], start)
        if planned < reopen:
            new_time, slot = slot, slot + gap
        else:
            new_time = max(planned, slot)
            slot = new_time + gap
        delay = int((new_time - planned).total_seconds() // 60)
        rows.append({**f, "yeni_saat": new_time.strftime("%H:%M"),
                     "gecikme_dk": delay, "uc_saat_ustu": delay >= 180})

    total = sum(r["yolcu"] for r in rows)
    return {
        "pist_acilis_tahmini": reopen.strftime("%H:%M"),
        "ucus_sayisi": len(rows),
        "kalkis_ucus_sayisi": sum(1 for r in rows if r["yon"] == "kalkis"),
        "inis_ucus_sayisi": sum(1 for r in rows if r["yon"] == "inis"),
        "havayolu_sayisi": len({r["havayolu"] for r in rows}),
        "en_kalabalik_ucus": max(rows, key=lambda r: r["yolcu"])["kod"],
        "etkilenen_yolcu": total,
        "kalkis_yolcu": sum(r["yolcu"] for r in rows if r["yon"] == "kalkis"),
        "inis_yolcu": sum(r["yolcu"] for r in rows if r["yon"] == "inis"),
        "tekerlekli_sandalye": sum(r["tekerlekli_sandalye"] for r in rows),
        "bebek": sum(r["bebek"] for r in rows),
        "refakatsiz_cocuk": sum(r["refakatsiz_cocuk"] for r in rows),
        "uc_saat_ustu_ucus": [r["kod"] for r in rows if r["uc_saat_ustu"]],
        "ortalama_gecikme_dk": round(sum(r["gecikme_dk"] for r in rows) / len(rows)),
        "ucuslar": rows,
    }


def flight_table(stats: dict) -> str:
    lines = ["Kod     | Yön    | Nokta            | Plan  | Yeni  | Gecikme | Yolcu",
             "--------+--------+------------------+-------+-------+---------+------"]
    for r in stats["ucuslar"]:
        lines.append(f"{r['kod']:<7} | {r['yon']:<6} | {r['nokta'][:16]:<16} | "
                     f"{r['planlanan']} | {r['yeni_saat']} | {r['gecikme_dk']:>4} dk | {r['yolcu']:>5}")
    return "\n".join(lines)


def estimate_costs(stats: dict, unit: dict) -> dict:
    """Airport-side costs of the night (not the airlines' costs)."""
    hours = max(1, round((stats["ortalama_gecikme_dk"] + 120) / 60))
    stranded = stats["kalkis_yolcu"]
    vulnerable = stats["tekerlekli_sandalye"] + stats["bebek"] + stats["refakatsiz_cocuk"]
    items = {
        "Personel fazla mesaisi": unit["personel_fazla_mesai_saat"] * unit["ek_personel_sayisi"] * hours,
        "Battaniye / portatif yatak (bekleyen yolcuların %30'u)": unit["battaniye_ve_portatif_yatak"] * round(stranded * 0.3),
        "Su ve atıştırmalık (hassas yolcu aileleri, 3 kişi)": unit["su_ve_atistirmalik_paketi"] * vulnerable * 3,
        "Ek otobüs seferleri (6 sefer)": unit["ek_otobus_seferi"] * 6,
        "Terminal ısıtma / aydınlatma": unit["terminal_isitma_aydinlatma_saat"] * hours,
    }
    return {"kalemler": items, "toplam": sum(items.values()), "saat": hours}
