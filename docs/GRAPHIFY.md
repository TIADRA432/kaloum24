# Graphify pour Kaloum24

> Mis à jour le 2026-11-21 : le graphe couvre désormais **la V1 (Flask, racine) et la V2 (Wagtail/Django, `v2/site/`)**. Les migrations, statiques compilés, dépendances npm et fichiers de données de la V2 sont exclus (`.graphifyignore`). Vérifié : 1 091 nœuds, 2 145 relations, 101 communautés (apps `presse`, `prix`, `vie_site`, `meteo`, `pulaar`, `init_kaloum24`… présentes). Aucune clé, aucun appel d'IA.

Graphify est une dépendance de développement, séparée du serveur Flask et
épinglée dans `requirements-graphify.txt`.

```bash
python -m pip install -r requirements-graphify.txt
python scripts/build_graph.py --output .graphify-ci
graphify query "checkout subscription webhook" --graph .graphify-ci/graphify-out/graph.json
```

Le workflow `.github/workflows/graphify.yml` reconstruit le graphe à chaque
push, pull request et lancement manuel. Il publie un artefact
`graphify-<SHA>` conservé 30 jours : graphe interactif HTML, JSON, rapport,
diagnostics et provenance du commit. Ouvrir GitHub → Actions → Graphify →
exécution concernée → Artifacts. Télécharger et décompresser ; ouvrir
`graph.html` dans un navigateur. Les artefacts privés exigent une connexion.
Un second job exécute les tests fonctionnels existants sous Linux.

Les résultats sont attachés à chaque exécution, sans commit automatique du
bot et sans boucle de génération. Le job a seulement `contents: read` et ne
reçoit aucune clé de l'application. Les versions d'Actions suivent les
versions majeures officielles ; la version de Graphify est fixe.

## Rapport d'impact des PR

Sur chaque PR, `scripts/impact_graph.py` ajoute au résumé de l'exécution la liste des
fichiers et tests qui dépendent du code modifié. Gratuit, sans IA et sans quota.
Ce n'est pas une relecture : il ne juge pas le code, il montre où regarder.

## Couverture et limites

La CI analyse le code par AST sans LLM. Elle ne lance pas Flask, ne contacte
pas Stripe/Meta et ne constitue pas un audit de sécurité. Une modification
d'un document déclenche aussi le job mais son sens n'est pas réinterprété.
Les fichiers tiers sous `static/vendor/` sont exclus. Graphify applique aussi
ses filtres de fichiers sensibles ; consulter `provenance.json` pour les omissions.

L'audit initial ajoute une extraction sémantique des documents, gabarits et
visuels avec la compétence Graphify. Ce graphe complet est disponible localement
dans `graphify-out/`. Pour le reproduire, relancer cette compétence ; ne pas
réutiliser une ancienne extraction sémantique après modification des sources.

Un graphe non orienté fusionne certaines relations entre les mêmes nœuds.
`diagnostics.json` expose les pertes et références sans cible résolue ; ne pas
interpréter l'absence d'une arête comme une preuve d'absence de dépendance.
La provenance signale les modifications locales non commitées.

Un dossier de sortie neuf permet les reconstructions après suppression de
code : Graphify refuse par défaut d'écraser un graphe plus grand. En CI, chaque
checkout est neuf. Localement, choisir un autre `--output` pour ce cas.

Références : [setup-python](https://github.com/actions/setup-python),
[upload-artifact](https://github.com/actions/upload-artifact).
