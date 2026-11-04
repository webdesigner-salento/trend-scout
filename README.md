# Trend scout

Ogni giorno cerca su YouTube i video che stanno crescendo piu' in fretta sui tuoi temi
(Divi 5, Salento, DJ/mixer) e le ricerche in tendenza in Italia, e ti scrive un rapporto.
E' gratuito e gira da solo su GitHub Actions.

Il rapporto serve a trovare idee: cosa interessa, che formato funziona, quali titoli
attirano. I video poi li fai tu.

## Messa in funzione (una volta sola, circa 10 minuti)

1. **Crea il repository** su GitHub (per esempio `trend-scout`) e carica questi file
   mantenendo le cartelle (`scout.py`, `config.json`, `.github/workflows/scout.yml`).
2. **Chiave YouTube gratuita**:
   - vai su https://console.cloud.google.com e crea un progetto;
   - in "API e servizi" abilita **YouTube Data API v3**;
   - in "Credenziali" crea una **chiave API** e copiala.
3. **Salva la chiave nel repository**: Settings → Secrets and variables → Actions →
   New repository secret, nome `YOUTUBE_API_KEY`, valore la chiave.
4. **Primo avvio**: scheda Actions → "Trend scout" → Run workflow.
5. Dopo un minuto trovi il rapporto in `reports/latest.md` e come Issue nel repository.
   Da quel momento si aggiorna ogni mattina.

## Personalizzare

Apri `config.json`: puoi cambiare temi e parole di ricerca, quanti giorni guardare
(`days`), quanti video mostrare (`top_per_topic`) e le parole che evidenziano le
tendenze vicine ai tuoi temi (`watch_keywords`).

## Costi

Nessuno. Con 6 ricerche al giorno si usano circa 600 unita' della quota gratuita di
YouTube (10.000 al giorno).

## Provarlo senza chiave

    python3 scout.py --demo
