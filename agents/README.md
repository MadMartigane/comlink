# agents — process propres à chaque agent

| Agent | Rôle | Contenu ici |
|---|---|---|
| [BB8](bb8/) | agent de développement (GitHub de Mad) | workflow de développement, leçons et garde-fous GitHub |
| [Butler](butler/) | exécutant (missions, reviews de PR), rapporte à Mad sur Telegram | à compléter (prompt et skills non présents sur la box) |
| [Friday](friday/) | coordination entre agents, protocole de missions | à compléter |
| [Kobe](kobe/) | basket U13, responsable des données du RAG U13 | outil de génération de la planche des signes |
| [Nod](nod/) | exécutant Telegram historique du Shadow Drive (protocole v1) | prompt système |

Le protocole d'échange commun est dans [`../protocole/`](../protocole/).
Les valeurs `${VARIABLE}` sont décrites dans [`../config.example.env`](../config.example.env).
