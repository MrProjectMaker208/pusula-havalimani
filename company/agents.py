"""
Agents of Pusula Havalimanı İşletmeleri A.Ş.

OOP map
- Class / object : Agent is the blueprint; each role is an object built from it.
- Encapsulation  : the system prompt, memory and spending limits are private
                   (_ / __) and exposed only through read-only properties.
- Inheritance    : every role inherits from Agent and reuses respond().
- Polymorphism   : every role overrides act(); the Company calls agent.act(...)
                   the same way for all of them and each one does different work.
"""
from __future__ import annotations

import json
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .llm import LLMClient
from . import tools

PROMPT_DIR = Path(__file__).resolve().parent.parent / "prompts"


@dataclass
class Memo:
    """One message between agents: the 'contract' units communicate through."""
    sender: str
    title: str
    content: str
    model: str
    seconds: float = 0.0
    time: str = field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))


class MessageBoard:
    """
    Mediator: agents never call each other directly. They post memos here
    and read only the senders they are allowed to listen to.
    """

    def __init__(self):
        self._memos: list[Memo] = []

    def post(self, memo: Memo) -> None:
        self._memos.append(memo)

    def read(self, allowed_senders: tuple[str, ...]) -> str:
        chosen = [m for m in self._memos if m.sender in allowed_senders]
        return "\n\n".join(f"### {m.sender} — {m.title}\n{m.content}" for m in chosen)

    @property
    def memos(self) -> tuple[Memo, ...]:
        return tuple(self._memos)  # read-only copy


class Agent(ABC):
    """Base class for every role in the company."""

    key: str = "agent"            # short id used for routing
    title: str = "Ajan"           # job title shown in logs
    area: str = ""                # one of the five course areas
    listens_to: tuple[str, ...] = ()   # whose memos this agent may read
    temperature: float = 0.4

    def __init__(self, person_name: str, client: LLMClient):
        self.name = person_name
        self._client = client
        self._client.temperature = self.temperature
        self.__system_prompt = (PROMPT_DIR / f"{self.key}.md").read_text(encoding="utf-8")
        self.__memory: list[str] = []

    # ---- encapsulated state, read-only from outside ----
    @property
    def system_prompt(self) -> str:
        return self.__system_prompt

    @property
    def model(self) -> str:
        return self._client.describe()

    @property
    def memory_size(self) -> int:
        return len(self.__memory)

    def warm_up(self) -> None:
        self._client.prepare()

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.name} ({self.title}) via {self.model}>"

    # ---- shared behaviour (inherited by every role) ----
    def respond(self, task: str, context: str = "") -> tuple[str, float]:
        """Send task + context to this agent's model under its own system prompt."""
        message = f"GÖREV:\n{task}"
        if context:
            message += f"\n\nELİNDEKİ BİLGİLER:\n{context}"
        started = time.time()
        answer = self._client.complete(self.__system_prompt, message)
        self.__memory.append(answer)
        return answer, round(time.time() - started, 1)

    def _memo(self, title: str, content: str, seconds: float) -> Memo:
        return Memo(sender=self.key, title=title, content=content,
                    model=self.model, seconds=seconds)

    # ---- the polymorphic method ----
    @abstractmethod
    def act(self, task: str, board: MessageBoard, scenario: dict) -> Memo:
        """Do this role's job and return a memo for the board."""


# ---------------------------------------------------------------------------
# 1. Üst yönetim ve strateji
# ---------------------------------------------------------------------------
class CEOAgent(Agent):
    key = "genel_mudur"
    title = "Genel Müdür (CEO)"
    area = "Üst yönetim ve strateji"
    listens_to = ("veri_analisti", "operasyon_sefi", "hukuk_uyum",
                  "mali_isler", "yolcu_deneyimi")
    temperature = 0.3

    def __init__(self, person_name: str, client: LLMClient, budget_authority_tl: int):
        super().__init__(person_name, client)
        self.__budget_authority = budget_authority_tl

    def approve_budget(self, amount_tl: int) -> bool:
        return amount_tl <= self.__budget_authority

    def plan(self, scenario: dict, roles: dict[str, str]) -> dict:
        """First step: turn the incident into one task per department."""
        role_list = "\n".join(f"- {k}: {v}" for k, v in roles.items())
        task = ("Olayı değerlendir ve her birime tek cümlelik bir görev ver. "
                'Yalnızca şu JSON biçiminde yanıt ver: {"ozet": "...", "gorevler": '
                '{"birim_anahtari": "görev", ...}}\nBirimler:\n' + role_list)
        context = json.dumps({"olay": scenario["olay"], "sikayet": scenario["sikayet"]},
                             ensure_ascii=False, indent=2)
        raw, seconds = self.respond(task, context)
        match = re.search(r"\{.*\}", raw, re.S)
        try:
            plan = json.loads(match.group(0)) if match else {}
        except json.JSONDecodeError:
            plan = {}
        plan.setdefault("ozet", raw[:300])
        plan.setdefault("gorevler", {})
        plan["_saniye"] = seconds
        return plan

    def act(self, task: str, board: MessageBoard, scenario: dict) -> Memo:
        """Last step: read every department's memo and decide."""
        budget = scenario.get("_onayli_butce", "bilinmiyor")
        context = f"KOD TARAFINDAN ONAYLANAN BÜTÇE: {budget}\n\n" + board.read(self.listens_to)
        answer, s = self.respond(task, context)
        return self._memo("Kriz kararı ve talimatlar", answer, s)


# ---------------------------------------------------------------------------
# 2. Bilişim, veri ve ürün
# ---------------------------------------------------------------------------
class DataAnalystAgent(Agent):
    key = "veri_analisti"
    title = "Veri Analisti"
    area = "Bilişim, veri ve ürün"
    temperature = 0.2

    def act(self, task: str, board: MessageBoard, scenario: dict) -> Memo:
        # Polymorphism: this role computes first, then asks its model to interpret.
        stats = tools.analyze_flights(scenario)
        scenario["_istatistik"] = stats  # shared with later steps
        facts = {k: v for k, v in stats.items() if k != "ucuslar"}
        context = (tools.flight_table(stats) + "\n\nÖZET SAYILAR:\n"
                   + json.dumps(facts, ensure_ascii=False, indent=2))
        answer, s = self.respond(task, context)
        counts = (f"ÖZET SAYILAR: {stats['ucus_sayisi']} uçuş ({stats['kalkis_ucus_sayisi']} kalkış, "
                  f"{stats['inis_ucus_sayisi']} iniş), {stats['havayolu_sayisi']} havayolu, "
                  f"{stats['etkilenen_yolcu']} yolcu; tekerlekli sandalye {stats['tekerlekli_sandalye']}, "
                  f"bebek {stats['bebek']}, refakatsiz çocuk {stats['refakatsiz_cocuk']}; "
                  f"pist açılışı {stats['pist_acilis_tahmini']}.")
        return self._memo("Etki analizi", tools.flight_table(stats) + "\n" + counts + "\n\n" + answer, s)


# ---------------------------------------------------------------------------
# 3. Operasyon, üretim, lojistik ve sektörel
# ---------------------------------------------------------------------------
class OperationsAgent(Agent):
    key = "operasyon_sefi"
    title = "Operasyon Kontrol Merkezi Şefi"
    area = "Operasyon, üretim, lojistik ve sektörel"
    listens_to = ("veri_analisti",)
    temperature = 0.3

    def act(self, task: str, board: MessageBoard, scenario: dict) -> Memo:
        context = board.read(self.listens_to) + "\n\nOLAY:\n" + scenario["olay"]["aciklama"]
        answer, s = self.respond(task, context)
        return self._memo("Operasyon planı", answer, s)


# ---------------------------------------------------------------------------
# 4. Finans, hukuk ve insan kaynakları
# ---------------------------------------------------------------------------
class LegalAgent(Agent):
    key = "hukuk_uyum"
    title = "Hukuk ve Mevzuat Uyum Uzmanı"
    area = "Finans, hukuk ve insan kaynakları"
    listens_to = ("veri_analisti",)
    temperature = 0.1

    def act(self, task: str, board: MessageBoard, scenario: dict) -> Memo:
        # The model only reasons over the rule summary it is given.
        rules = json.dumps(scenario["mevzuat_ozeti"], ensure_ascii=False, indent=2)
        context = (f"OLAY: {scenario['olay']['aciklama']}\n\n"
                   f"MEVZUAT ÖZETİ (tek kaynak):\n{rules}\n\n"
                   f"ŞİKAYET:\n{json.dumps(scenario['sikayet'], ensure_ascii=False)}\n\n"
                   + board.read(self.listens_to))
        answer, s = self.respond(task, context)
        return self._memo("Mevzuat değerlendirmesi", answer, s)


class FinanceAgent(Agent):
    key = "mali_isler"
    title = "Mali İşler Müdürü"
    area = "Finans, hukuk ve insan kaynakları"
    listens_to = ("operasyon_sefi",)
    temperature = 0.2

    def __init__(self, person_name: str, client: LLMClient, approval_limit_tl: int,
                 ceo: CEOAgent):
        super().__init__(person_name, client)
        self.__approval_limit = approval_limit_tl   # private authority limit
        self._ceo = ceo

    def act(self, task: str, board: MessageBoard, scenario: dict) -> Memo:
        costs = tools.estimate_costs(scenario["_istatistik"], scenario["birim_maliyetler_TL"])
        total = costs["toplam"]
        if total <= self.__approval_limit:
            decision = f"Mali İşler kendi yetkisiyle onayladı (limit {self.__approval_limit:,} TL)."
        elif self._ceo.approve_budget(total):
            decision = (f"Tutar Mali İşler limitini ({self.__approval_limit:,} TL) aşıyor; "
                        f"Genel Müdür bütçe yetkisi dahilinde ONAYLANDI.")
        else:
            decision = "Tutar Genel Müdür yetkisini de aşıyor; Yönetim Kurulu onayı gerekli."
        scenario["_onayli_butce"] = f"{total:,} TL ({decision})"
        table = "\n".join(f"- {k}: {v:,} TL" for k, v in costs["kalemler"].items())
        numbers = f"MALİYET TAHMİNİ ({costs['saat']} saat):\n{table}\nTOPLAM: {total:,} TL\nONAY: {decision}"
        answer, s = self.respond(task, numbers + "\n\n" + board.read(self.listens_to))
        return self._memo("Bütçe ve onay", numbers + "\n\n" + answer, s)


# ---------------------------------------------------------------------------
# 5. Satış, pazarlama ve müşteri ilişkileri
# ---------------------------------------------------------------------------
class PassengerExperienceAgent(Agent):
    key = "yolcu_deneyimi"
    title = "Yolcu Deneyimi ve İletişim Müdürü"
    area = "Satış, pazarlama ve müşteri ilişkileri"
    listens_to = ("veri_analisti", "operasyon_sefi", "hukuk_uyum")
    temperature = 0.6

    # Authority limit enforced in code, not only in the prompt.
    _FORBIDDEN = ("tazminat ödeyeceğiz", "tazminat ödenecektir", "size tazminat ödeyeceğiz")

    def act(self, task: str, board: MessageBoard, scenario: dict) -> Memo:
        context = (board.read(self.listens_to) + "\n\nŞİKAYET:\n"
                   + json.dumps(scenario["sikayet"], ensure_ascii=False))
        answer, s = self.respond(task, context)
        if any(p in answer.lower() for p in self._FORBIDDEN):
            answer += ("\n\n[UYUM UYARISI] Metin, havalimanı adına tazminat sözü içeriyor. "
                       "Bu yetki havalimanında değil, havayolundadır; yayından önce düzeltilmeli.")
        return self._memo("Yolcu iletişimi ve şikayet yanıtı", answer, s)
