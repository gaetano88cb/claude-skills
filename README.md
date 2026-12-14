# claude-skills

Raccolta delle mie skill per Claude. Ogni skill vive in una cartella propria, con dentro il suo `SKILL.md` (le istruzioni per Claude) e un `README.md` (la descrizione per chi legge).

## Struttura

```
claude-skills/
├── README.md              ← questo file
└── <nome-skill>/
    ├── SKILL.md           ← istruzioni della skill (obbligatorio)
    ├── README.md          ← descrizione e uso
    └── ...                ← eventuali script, riferimenti, risorse
```

Il nome della cartella coincide con il campo `name` nel frontmatter di `SKILL.md`.

## Skill

| Skill | Descrizione |
|---|---|
| [concorsi-inpa](concorsi-inpa/) | Scarica ogni mattina i concorsi aperti da inPA per la regione scelta e li sincronizza nella pagina Concorsi inPA; gestione dell'elenco anche in chat. |

## Aggiungere una nuova skill

1. Crea una cartella `nome-skill/` (minuscole e trattini).
2. Mettici dentro `SKILL.md` con il frontmatter `name` e `description`.
3. Aggiungi un `README.md` e una riga nella tabella qui sopra.
