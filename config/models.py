from typing import List, Optional
from pydantic import BaseModel, Field, field_validator


class SearchRule(BaseModel):
    """Regola di ricerca configurabile per il monitoraggio su Vinted."""
    name: str = Field(..., description="Nome identificativo univoco della ricerca")
    keywords: List[str] = Field(default_factory=list, description="Parole chiave per la ricerca")
    exclude_keywords: List[str] = Field(default_factory=list, description="Parole da escludere nel titolo/descrizione")
    price_min: Optional[float] = Field(None, ge=0, description="Prezzo minimo in Euro")
    price_max: Optional[float] = Field(None, ge=0, description="Prezzo massimo in Euro")
    brand: Optional[str] = Field(None, description="Nome del brand filtrato")
    sizes: List[str] = Field(default_factory=list, description="Elenco di taglie accettate (es. '42', 'M')")
    conditions: List[str] = Field(default_factory=list, description="Condizioni accettate (es. 'Nuovo', 'Ottimo')")
    colors: List[str] = Field(default_factory=list, description="Colori accettati")
    order: str = Field(default="newest_first", description="Ordinamento degli annunci (default: newest_first)")
    check_interval_seconds: Optional[int] = Field(None, ge=5, description="Intervallo di controllo specifico per questa ricerca")
    enabled: bool = Field(default=True, description="Se la ricerca è attiva o sospesa")
    notify_on_startup: bool = Field(default=False, description="Se True, notifica subito gli annunci trovati al primo avvio")

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        clean = v.strip()
        if not clean:
            raise ValueError("Il nome della ricerca non può essere vuoto")
        return clean

    @property
    def query_text(self) -> str:
        """Restituisce la stringa di testo combinata per la ricerca Vinted, rimuovendo virgole o caratteri spuri."""
        # Unisce e pulisce le keyword rimuovendo virgole e doppi spazi
        raw = " ".join(self.keywords).replace(",", " ").strip()
        return " ".join(raw.split())


class BotSettings(BaseModel):
    """Impostazioni generali del bot."""
    default_interval_seconds: int = Field(default=60, ge=5, description="Intervallo predefinito tra controlli")
    jitter_seconds: int = Field(default=15, ge=0, description="Variazione casuale per evitare cicli prevedibili")
    rate_limit_delay_seconds: float = Field(default=3.0, ge=1.0, description="Attesa minima tra chiamate consecutive")
    database_path: str = Field(default="data/vinted_bot.db", description="Percorso del database SQLite")
    domain: str = Field(default="vinted.it", description="Dominio Vinted (default: vinted.it)")
    notify_on_startup: bool = Field(default=False, description="Se True, abilita le notifiche subito all'avvio per tutte le ricerche")


class AppConfig(BaseModel):
    """Configurazione globale caricata da config.yaml."""
    settings: BotSettings = Field(default_factory=BotSettings)
    searches: List[SearchRule] = Field(default_factory=list)

    @field_validator("searches")
    @classmethod
    def validate_unique_names(cls, searches: List[SearchRule]) -> List[SearchRule]:
        names = set()
        for s in searches:
            if s.name.lower() in names:
                raise ValueError(f"Nome ricerca duplicato trovato nel config: '{s.name}'")
            names.add(s.name.lower())
        return searches
