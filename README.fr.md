# setup-claude-advisor

[English](README.md) · **Français**

Un petit kit qui installe une façon de travailler **orchestrateur + sous-agents** avec Claude Code
dans n'importe quel projet logiciel : service web, bibliothèque, chaîne de données, outil en ligne
de commande, application mobile. La session principale planifie, délègue à des sous-agents, relit
elle-même chaque rendu, le passe dans un arbre propre, le pose, surveille le quota d'usage et
tient l'état du projet par écrit. Chaque sous-agent fait un lot dans son propre arbre git
(worktree) et rend un patch avec ses notes.

## La méthode en une page

1. **Rôles.** Un orchestrateur (la session principale) planifie, écrit les consignes, délègue,
   relit, pose et parle à l'utilisateur. Les sous-agents (modèle toujours nommé, un maximum
   réglable) travaillent dans leur propre arbre, ne lancent pas de sous-agent et ne posent
   jamais : ils rendent des fichiers.
2. **Consignes (briefs).** Courtes et autonomes : le but et pourquoi, ce qui est su ou écarté, les
   fichiers à lire, le périmètre exact et ce qui en sort, les tests d'abord (entrées hostiles
   comprises), le contrat de rendu, quand s'arrêter et le dire.
3. **Rendu.** Un dossier par lot : notes (fait, preuves, pas fait, doutes), un patch contre un
   commit de base nommé, la liste des fichiers, les sommes de contrôle, un message de commit,
   l'entrée de journal. « Corrigé, non sondé » se dit tel quel.
4. **Porte, puis pose.** L'orchestrateur applique le patch dans un arbre propre à la tête
   actuelle, compare la liste, lance la suite entière (les sous-agents ne lancent que des sondes
   filtrées) et ne pose qu'au vert. Un lot rouge repart, il n'est jamais posé. Les fichiers d'une
   autre session ne sont jamais commités. Les documents d'état bougent dans le même commit.
5. **Compte rendu honnête.** Testé ou seulement écrit ; un rouge rapporté avec sa sortie ; un
   compteur qui baisse se dit ; `date` avant d'écrire une heure.
6. **Quota.** Une jauge avant tout lancement : une ligne de budget, linéaire jusqu'à la
   réinitialisation hebdomadaire, avec une cible choisie par l'utilisateur ; de 0 à N sous-agents
   selon elle ; pas de sondage en boucle ; un point périodique qui répond en une ligne quand rien
   n'a bougé ; le coût de chaque lot noté.
7. **Continuité.** Un fichier de relais (HANDOFF), une petite mémoire (un fait par fichier + un
   index), une liste de décisions (chaque question posée une fois), un registre,
   `/resume-project` et `/checkpoint-project`.
8. **Sécurité.** Pas de suppression en masse, pas de `sudo`, processus arrêtés par PID, secrets
   jamais affichés, actions tournées vers l'extérieur confirmées, une tâche lourde à la fois, le
   contenu des outils traité comme des données.
9. **But mesurable.** « Fini » se compte contre un registre explicite (prouvé / reporté avec sa
   raison / à faire), avec les chiffres à chaque étape.
10. **Parler à l'utilisateur.** Court, dans sa langue, lisible sur un téléphone : fait, preuves, à
    tester, questions.

Les raisons de chaque règle : [docs/method.md](docs/method.md) (en anglais). Un exemple complet sur
une petite API REST : [docs/example-rest-api.md](docs/example-rest-api.md).

## Démarrage rapide

```sh
git clone <ce dépôt> ~/setup-claude-advisor
python3 ~/setup-claude-advisor/install.py /chemin/du/projet --apply   # sans --apply : simulation
cd /chemin/du/projet && claude          # puis taper : /kickoff
```

Ou sans aucune commande : ouvrir Claude Code dans le projet et dire *« Lis
~/setup-claude-advisor/KICKOFF.md et installe ce projet. »*

`/kickoff` pose quelques questions (commandes de test et de compilation, définition de « fini »,
langue, nombre de sous-agents et leur modèle, cible de quota, contraintes), remplit
`.claude-advisor/config.json`, essaie les commandes une fois et propose les réglages (garde,
ligne d'état) que vous acceptez ou non.

## Ce qui est installé

| Dans le projet | Rôle |
|---|---|
| Un bloc dans `CLAUDE.md`, entre marqueurs | Les règles courtes, et l'import de `.claude-advisor/method.md` |
| `.claude/agents/worker.md`, `scout.md` | Le sous-agent (son propre arbre, pas de sous-agents) et un éclaireur en lecture seule |
| `.claude/skills/*/SKILL.md` | `/kickoff`, `/resume-project`, `/checkpoint-project`, `/quota`, `/write-brief`, `/land-lot`, `/check-in` |
| `.claude/hooks/advisor_guard.py` | Exemple de garde PreToolUse : bloque `rm`, `sudo`, `git clean`, les push forcés, l'écriture des chemins protégés |
| `.claude-advisor/config.json` | La configuration du projet ([référence des clés](template/dot-claude-advisor/config-reference.md)) |
| `.claude-advisor/method.md` | Les règles complètes, importées par `CLAUDE.md` |
| `.claude-advisor/templates/` | Consigne, notes de rendu, entrée de relais, entrée de changelog |
| `decisions.md`, `ledger.md`, `memory/INDEX.md`, `HANDOFF.md` | L'état du projet : créés une fois, jamais écrasés |
| `.claude-advisor/tools/` | Jauge de quota, relevé par la ligne d'état, coût des lots, porte, pose, « machine libre ? » |
| `.claude-advisor/settings*.example.json` | Les réglages que `/kickoff` propose de fusionner (jamais en silence) |

L'installateur est idempotent, en simulation par défaut, n'écrit que dans le projet cible, refuse
tout chemin qui en sortirait (`..`, liens symboliques) et ne remplace jamais un fichier sans copie
datée. Les fichiers propres au projet (configuration, relais, registre, décisions, mémoire) sont
créés une fois puis laissés tels quels. Les copies (`NOM.bak-AAAAMMJJ-HHMMSS`) restent à côté du fichier
qu'elles sauvent : relisez-les, ne les commitez pas, supprimez-les vous-même ensuite.

## L'adapter

- **Commandes, modèles, limites** : `.claude-advisor/config.json`. Relancer `/kickoff` pour changer
  les réponses.
- **Règles** : modifier `.claude-advisor/method.md` (une réinstallation le remplace après copie :
  gardez les règles propres au projet dans votre partie de `CLAUDE.md`, hors des marqueurs).
- **Source du quota** : `statusline` (abonnement claude.ai ; la ligne d'état reçoit
  `rate_limits`), `manual` (vous tapez le pourcentage hebdomadaire affiché par `/usage`) ou `none`.
- **Garde** : `advisor_guard.py` est un exemple ; ajoutez vos règles ou utilisez des règles
  d'interdiction dans les permissions.
- **Sans git ?** La porte et la pose ont besoin de git ; le reste fonctionne sans.

## Ce qu'il ne fait PAS

- Il ne tourne pas tout seul : pas de démon, pas de cron. Le point périodique ne tourne que par
  `/loop` dans une session ouverte.
- Il ne touche à rien hors du projet : ni réglages utilisateur, ni plugins, ni hooks globaux.
- Il ne commite ni ne pousse l'installation : vous la relisez d'abord.
- Ce n'est pas un bac à sable. La garde et les règles réduisent le risque d'erreur ; ce qui protège
  vraiment le projet, ce sont les permissions, l'isolation par worktree et votre relecture.
- Il ne rend pas solide une suite de tests faible : la porte vaut ce que vaut `commands.test`.

## Limites

- Les formats de Claude Code changent d'une version à l'autre. Chacun a été vérifié dans la
  documentation officielle à la date indiquée dans
  [docs/claude-code-formats.md](docs/claude-code-formats.md) ; revérifiez si quelque chose ne se
  charge pas.
- Le coût des lots lit les transcriptions des sous-agents à un emplacement interne de Claude Code
  qui peut changer ; il ne mesure alors que les points de quota.
- La jauge conseille, elle n'impose rien, et le pourcentage hebdomadaire couvre toutes vos
  sessions sur le compte, pas seulement ce projet.
- Testé sous Linux avec Python 3 ; les outils n'utilisent que la bibliothèque standard. Windows
  sans WSL n'est pas testé.

## Tests

```sh
python3 -m unittest discover -s tests -v
```

Rien à installer. Les tests construisent des projets jetables dans un dossier temporaire (ou sous
`$ADVISOR_TEST_TMP`, conservés pour inspection) et couvrent l'installateur lancé deux fois, les
chemins hostiles, les refus de la porte et de la pose, la garde et le calcul du quota.

## Licence

MIT : voir [LICENSE](LICENSE). Utilisez-le, modifiez-le, partagez-le.
