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
9. **But mesurable.** « Fini » se compte contre un registre explicite (prouvé / à tester /
   reporté avec sa raison / à faire), avec les chiffres à chaque étape.
10. **Parler à l'utilisateur.** Court, dans sa langue, lisible sur un téléphone : fait, preuves, à
    tester, questions.
11. **Outils.** Les serveurs MCP, les skills et les outils en ligne de commande dont le projet
    dépend sont notés à la mise en route et vérifiés à chaque reprise. Un outil dédié plutôt que du shell improvisé ;
    un outil MCP qui écrit hors de la machine demande l'accord de l'utilisateur ; le moindre
    privilège ; ce qui figure sur la liste de confiance de l'utilisateur est installé sans
    demander, depuis sa source officielle, tout le reste seulement avec son accord ; une procédure faite trois fois à la main devient
    un script testé ou un skill.
12. **Tableau de suivi.** Une page à suivre depuis un téléphone (accueil, travail, avancement,
    décisions, à tester, quota), reconstruite à partir des fichiers d'état à chaque pose, publiée
    en page privée seulement avec l'accord de l'utilisateur ; il y répond (boutons, verdicts, boîte
    de message), et Claude lit ces réponses à chaque étape, les recopie dans la liste des décisions
    et répond sur la page.
13. **Étudier une application existante.** Pour comprendre ou reproduire une fonction d'un autre
    programme, en local : seulement avec le droit de l'analyser, sans contourner aucune
    protection, rien contre les serveurs d'autrui, la matière extraite gardée dans un seul dossier
    ignoré par git, le comportement reproduit et jamais le contenu, par une spécification écrite
    avec nos propres mots.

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
langue, nombre de sous-agents et leur modèle, cible de quota, contraintes, outils dont le projet
dépend, publication ou non du tableau de suivi), remplit
`.claude-advisor/config.json`, essaie les commandes une fois et propose les réglages (garde,
ligne d'état) que vous acceptez ou non.

## Ce qui est installé

| Dans le projet | Rôle |
|---|---|
| Un bloc dans `CLAUDE.md`, entre marqueurs | Les règles courtes, et l'import de `.claude-advisor/method.md` |
| `.claude/agents/worker.md`, `scout.md` | Le sous-agent (son propre arbre, pas de sous-agents) et un éclaireur en lecture seule |
| `.claude/skills/*/SKILL.md` | `/kickoff`, `/resume-project`, `/checkpoint-project`, `/quota`, `/write-brief`, `/land-lot`, `/check-in`, `/tracker`, `/study-feature` |
| `.claude/hooks/advisor_guard.py` | Exemple de garde PreToolUse : bloque `rm`, `sudo`, `git clean`, les push forcés, l'écriture des chemins protégés |
| `.claude-advisor/config.json` | La configuration du projet ([référence des clés](template/dot-claude-advisor/config-reference.md)) |
| `.claude-advisor/method.md` | Les règles complètes, importées par `CLAUDE.md` |
| `.claude-advisor/templates/` | Consigne, notes de rendu, entrée de relais, entrée de changelog, skill de projet |
| `decisions.md`, `ledger.md`, `memory/INDEX.md`, `HANDOFF.md` | L'état du projet : créés une fois, jamais écrasés |
| `.claude-advisor/tools/` | Jauge de quota, ligne d'état (et son relevé de quota), coût des lots, porte, pose, « machine libre ? », vérification des outils, tableau de suivi et lecture des réponses qui y sont données |
| `.claude-advisor/prices.json` | La table de prix de la ligne d'état (prix publics de l'API, datés, modifiables) |
| `.claude-advisor/settings*.example.json`, `mcp.example.json` | Les réglages et la déclaration d'un serveur MCP de projet que `/kickoff` propose (jamais fusionnés en silence) |

L'installateur est idempotent, en simulation par défaut, n'écrit que dans le projet cible, refuse
tout chemin qui en sortirait (`..`, liens symboliques) et ne remplace jamais un fichier sans copie
datée. Les fichiers propres au projet (configuration, relais, registre, décisions, mémoire) sont
créés une fois puis laissés tels quels. Les copies (`NOM.bak-AAAAMMJJ-HHMMSS`) restent à côté du fichier
qu'elles sauvent : relisez-les, ne les commitez pas, supprimez-les vous-même ensuite.

## Les outils, le tableau de suivi, la ligne d'état, l'étude d'une application

- **Outils** ([docs/tools.md](docs/tools.md), en anglais) : choisir serveurs MCP, skills et outils
  en ligne de commande selon le besoin, déclarer un serveur de projet dans `.mcp.json` avec ses
  secrets dans l'environnement, donner ou retirer des outils au sous-agent et à l'éclaireur, et
  savoir quand un script testé vaut mieux qu'un skill. La section `tools` de la configuration en
  fait la liste ; `/resume-project` signale chaque manque en une ligne. Un script peut vérifier
  les outils en ligne de commande ; seul Claude voit quels serveurs MCP et quels skills sa
  session a chargés.
- **Ligne d'état** ([docs/statusline.md](docs/statusline.md), en anglais) : une ligne en bas de
  Claude Code avec le modèle et l'effort, le contexte utilisé, le coût de la session et son
  rythme horaire, les jetons frais et la part relue du cache, la réflexion, la part des
  sous-agents, le temps qui reste au cache de prompt, la durée de la session et les limites sur
  5 heures et sur la semaine ; elle écrit aussi le relevé de quota dont la jauge a besoin.
  `/kickoff` la propose pour vos réglages personnels ; `--then` garde votre propre ligne ; la
  section `statusline.segments` de la configuration en retire des parties. Elle ne lit les
  transcriptions de la session qu'à partir de l'endroit où elle s'était arrêtée, dans un budget
  de temps et de taille : une longue session ne peut pas l'alourdir.
- **Tableau de suivi** ([docs/tracker.md](docs/tracker.md), en anglais) : `tracker_build.py`
  écrit une page HTML autonome (aucune requête externe, clair et sombre, largeur de téléphone) à
  partir de `HANDOFF.md`, du registre, des décisions et du dossier d'état ; il calcule les
  compteurs, montre une baisse, et refuse de déclarer la page propre si elle semble contenir une
  adresse e-mail, un chemin personnel ou une clé. `/tracker` la reconstruit après chaque pose et,
  une fois votre accord donné, la republie en page privée à la même adresse. Sur la page publiée,
  vous **répondez sans terminal** : un bouton par option et une note sur chaque décision ouverte,
  un verdict (`ok`, `so-so` ou `no`) sur chaque chose à tester, une boîte de message. Claude lit ce que
  vous avez enregistré à son étape suivante (chaque pose, chaque point périodique), le recopie dans
  `decisions.md`, l'applique et écrit sa réponse sur la page ; ce n'est pas une discussion en
  direct, et un choix qui publie, pousse, supprime ou envoie est d'abord confirmé en toutes lettres. Les questions
  sont posées « en mode décision » : contexte, options, avis de Claude, ce qui continue en
  attendant. Sans le petit stockage de la page (un fichier local, une offre qui ne l'a pas), la
  page est la version statique : répondez dans la conversation, par un commentaire sur la page ou
  dans `decisions.md`.
- **La liste de confiance** ([docs/tools.md](docs/tools.md#7-the-trusted-list-installed-without-asking), en anglais) :
  les outils auxquels l'utilisateur fait confiance, chacun avec sa source officielle et sa commande
  d'installation ; Claude les installe sans demander quand le projet en a besoin, et demande pour
  tout le reste.
- **Étudier une application existante** ([docs/study.md](docs/study.md), en anglais) :
  `/study-feature` mène de « j'aime comment ce programme le fait » à notre propre spécification,
  nos tests et notre code, avec REA (un serveur MCP d'analyse locale des binaires, des applications
  JavaScript/Electron, des assemblys .NET et des sites web). REA figure sur la liste de confiance
  livrée : quand le projet en a besoin, Claude l'installe avec la commande d'installation de REA
  et ne laisse qu'une chose à l'utilisateur, redémarrer Claude Code. Les règles d'abord : le droit d'analyser, aucune protection contournée, une
  salle blanche, le comportement et jamais le contenu.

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
- L'installeur ne touche à rien hors du projet et n'utilise pas le réseau : ni réglages
  utilisateur, ni plugins, ni hooks globaux. La seule exception a lieu pendant la session, et
  seulement si le projet en a besoin : un outil de la liste de confiance (REA, par exemple) est
  installé par sa propre commande, qui l'inscrit dans votre configuration Claude Code.
- Il ne commite ni ne pousse l'installation : vous la relisez d'abord.
- Il ne publie rien sans votre accord : le tableau de suivi reste un fichier local tant que vous
  n'avez pas dit oui, et il n'installe ni n'active aucun serveur MCP, plugin ou skill absent de
  votre liste de confiance.
- Ce n'est pas un bac à sable. La garde et les règles réduisent le risque d'erreur ; ce qui protège
  vraiment le projet, ce sont les permissions, l'isolation par worktree et votre relecture.
- Il ne rend pas solide une suite de tests faible : la porte vaut ce que vaut `commands.test`.

## Limites

- Les formats de Claude Code changent d'une version à l'autre. Chacun a été vérifié dans la
  documentation officielle à la date indiquée dans
  [docs/claude-code-formats.md](docs/claude-code-formats.md) ; revérifiez si quelque chose ne se
  charge pas.
- Le coût des lots et, dans la ligne d'état, les jetons, la part des sous-agents et le coût par
  modèle lisent les transcriptions, dont Claude Code dit que le format est interne ; s'il change,
  le coût des lots ne mesure plus que les points de quota et ces parties de la ligne
  disparaissent (le reste demeure). Les prix sont les prix publics, recopiés à la date indiquée
  dans `prices.json`.
- Publier le tableau de suivi demande les artifacts de Claude Code (une offre claude.ai qui les
  inclut, une session connectée) ; sans eux, la page reste un fichier local à ouvrir dans un
  navigateur. Répondre sur la page demande en plus le petit stockage de la page, qui dépend du
  compte et dont l'usage suit la référence propre à la session (pas la documentation publique) ;
  sans lui, la page est la version statique. Testé contre un stockage simulé, pas encore sur une
  page publiée.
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
chemins hostiles, les refus de la porte et de la pose, la garde, le calcul du quota, la
vérification des outils, le tableau de suivi (contenu hostile, sortie identique pour un même
état, aucune requête externe) et la ligne d'état (chaque partie, comptée une seule fois, lecture
incrémentale dans son budget, transcriptions et entrées hostiles).

## Licence

MIT : voir [LICENSE](LICENSE). Utilisez-le, modifiez-le, partagez-le.
