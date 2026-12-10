"""
Company = Facade / orchestrator.

The outside world only calls `Company.handle(scenario)`. Inside, the
Company builds the agents, asks the CEO for a plan, routes each task to
the right agent through the MessageBoard and writes a traceable log.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .agents import (Agent, CEOAgent, DataAnalystAgent, FinanceAgent, LegalAgent,
                     MessageBoard, OperationsAgent, PassengerExperienceAgent)
from .llm import build_client

ROOT = Path(__file__).resolve().parent.parent

# Default tasks, used if the CEO's plan leaves a department out.
DEFAULT_TASKS = {
    "veri_analisti": "Etkilenen uçuş ve yolcuları özetle, en riskli üç noktayı belirt.",
    "operasyon_sefi": "Pist kapalıyken ve açıldıktan sonra için saatli bir terminal ve apron planı hazırla.",
    "hukuk_uyum": "Yolcu haklarını, kimin neden sorumlu olduğunu ve şikayete hukuken nasıl yaklaşılacağını değerlendir.",
    "mali_isler": "Gecenin havalimanı maliyetini ve onay durumunu yorumla, tasarruf önerisi ver.",
    "yolcu_deneyimi": "Terminal anonsu, yolculara SMS metni ve N. Aksoy'a kişisel yanıt yaz.",
}
FINAL_TASK = ("Birimlerin raporlarını oku. Çelişkileri çöz ve gecenin kararını ver: "
              "ilk 30 dakikada yapılacak 5 talimat (sorumlu birimle), onaylanan bütçe, "
              "yarın sabah için tek bir iyileştirme kararı.")


class RunLogger:
    """Prints to the console and writes the same text to logs/."""

    def __init__(self, offline: bool):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        suffix = "_OFFLINE_DEMO" if offline else ""
        (ROOT / "logs").mkdir(exist_ok=True)
        self.path = ROOT / "logs" / f"run_{stamp}{suffix}.log"
        self.json_path = self.path.with_suffix(".json")
        self._fh = self.path.open("w", encoding="utf-8")

    def line(self, text: str = "") -> None:
        print(text, flush=True)
        self._fh.write(text + "\n")
        self._fh.flush()

    def header(self, text: str) -> None:
        self.line("\n" + "=" * 78)
        self.line(text)
        self.line("=" * 78)

    def close(self, payload: dict) -> None:
        self._fh.close()
        self.json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                                  encoding="utf-8")


class Company:
    name = "Pusula Havalimanı İşletmeleri A.Ş."

    def __init__(self, offline: bool = False):
        self.offline = offline
        c = lambda provider: build_client(provider, offline)
        # Model choice per role (reasons are in the report):
        self.ceo = CEOAgent("Defne Yalçın", c("gemini"), budget_authority_tl=1_000_000)
        self.agents: list[Agent] = [
            DataAnalystAgent("Kerem Aydın", c("groq")),
            OperationsAgent("Selin Koç", c("groq")),
            LegalAgent("Av. Murat Ersoy", c("gemini")),
            FinanceAgent("Zeynep Arslan", c("groq"), approval_limit_tl=250_000, ceo=self.ceo),
            PassengerExperienceAgent("Elif Demir", c("gemini")),
        ]
        self.board = MessageBoard()

    @property
    def roster(self) -> list[Agent]:
        return [self.ceo, *self.agents]

    def handle(self, scenario_path: Path) -> Path:
        scenario = json.loads(Path(scenario_path).read_text(encoding="utf-8"))
        log = RunLogger(self.offline)

        log.header(f"{self.name} — Ajanik Kriz Masası | Senaryo: {scenario['senaryo_adi']}")
        log.line(f"Tarih/saat: {datetime.now():%Y-%m-%d %H:%M:%S}"
                 + ("   *** ÇEVRİMDIŞI DEMO: model çağrılmadı ***" if self.offline else ""))
        log.line("\nEKİP:")
        for a in self.roster:
            a.warm_up()
        for a in self.roster:
            log.line(f"  - {a.title:<36} {a.name:<18} [{a.area}]  model={a.model}")
        log.line(f"\nOLAY: {scenario['olay']['aciklama']}")
        log.line(f"ŞİKAYET: {scenario['sikayet']['yolcu']}: \"{scenario['sikayet']['metin']}\"")

        # 1) CEO plans
        log.header(f"ADIM 1 | {self.ceo.title} görev dağıtıyor  ({self.ceo.model})")
        plan = self.ceo.plan(scenario, {a.key: a.title for a in self.agents})
        log.line(f"Özet: {plan['ozet']}   ({plan['_saniye']} sn)")
        tasks = {a.key: plan["gorevler"].get(a.key) or DEFAULT_TASKS[a.key] for a in self.agents}
        for key, task in tasks.items():
            log.line(f"  -> {key}: {task}")

        # 2) Same call, different behaviour: polymorphism
        for step, agent in enumerate(self.agents, start=2):
            log.header(f"ADIM {step} | {agent.title} — {agent.name}  ({agent.model})")
            log.line(f"Görev: {tasks[agent.key]}")
            if agent.listens_to:
                log.line(f"Okuduğu birimler: {', '.join(agent.listens_to)}")
            memo = agent.act(tasks[agent.key], self.board, scenario)
            self.board.post(memo)
            log.line(f"--- {memo.title} ({memo.seconds} sn) ---")
            log.line(memo.content)

        # 3) CEO decides
        step = len(self.agents) + 2
        log.header(f"ADIM {step} | {self.ceo.title} karar veriyor  ({self.ceo.model})")
        final = self.ceo.act(FINAL_TASK, self.board, scenario)
        self.board.post(final)
        log.line(f"--- {final.title} ({final.seconds} sn) ---")
        log.line(final.content)

        log.header("KOŞU TAMAMLANDI")
        log.line(f"Toplam mesaj: {len(self.board.memos)} | Günlük: {log.path.name}")
        log.close({"sirket": self.name, "senaryo": scenario["senaryo_adi"],
                   "cevrimdisi": self.offline, "plan": plan,
                   "mesajlar": [m.__dict__ for m in self.board.memos]})
        return log.path
