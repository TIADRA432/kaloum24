# Plan — Cours de pulaar sur Kaloum24

> Rédigé le 2026-12-16 à partir du dossier « Module Pulaar Halum24 » et de `seed_diallo_1992.json` (Gemini / Antigravity). « Go » du propriétaire le 2026-12-16, avec les trois choix par défaut du §10. **Pilote en ligne depuis le 2026-12-16 (§12). Le cours suit désormais la progression d'un livre de 33 leçons (§13) ; les leçons 2 à 12 sont écrites (§14). Tout est en brouillon, invisible au public.**
> Règles du projet inchangées : provenance obligatoire, « IA ≠ autorité linguistique », aucune traduction pulaar inventée.

## 1. En bref

- **Le parcours est bon, l'intégration technique proposée ne l'est pas.** Le dossier ignore que le dictionnaire occupe déjà `/pulaar/` et les tables `pulaar_*`. Appliqué tel quel, il entre en collision avec le site en production.
- **Les règles du moteur sont incomplètes.** Codées à la lettre, elles donnent 53 bonnes formes sur 79. Elles produisent par exemple *ɓiltaa* au lieu de *ɓilataa*.
- **La terminologie dite « authentique » ne l'est qu'en partie.** Sur 22 termes, 4 sont ceux du ministère guinéen de l'Éducation.
- **Proposition** : un pilote de 3 leçons, sans compte ni moteur public, avec des formes attestées et ta voix.

## 2. Ce qu'on garde

- La progression sons → verbe simple → dérivatifs → conjugaison → phonologie (23 leçons ; le dossier en annonce 22).
- La boucle d'une leçon : écouter, comprendre, manipuler, s'exercer, se tester.
- La fiche à deux niveaux « Apprenant » / « Linguiste ».
- Les exercices « forme impossible » avec l'explication de l'erreur.
- Les données structurées du seed : 32 phonèmes, 12 dérivatifs, 21 cases d'aspect, 31 racines, avec les pages de la thèse.

## 3. Adaptation technique

| Dossier | Dans Kaloum24 | Pourquoi |
|---|---|---|
| App `halum_pulaar` à la racine | `v2/site/kaloum24_v2/cours` | convention du dépôt |
| URL `/pulaar/` | `/pulaar/cours/`, déclarée avant `/pulaar/` dans `urls.py` | `/pulaar/` est le dictionnaire en ligne |
| Tables `pulaar_*` | `cours_*` | 25 tables `pulaar_*` existent déjà |
| `VerbRoot`, `DerivativeAffix`, `AspectParadigm`, `AudioAsset` | `PulaarRoot`, `PulaarVerbalExtension`, `PulaarVoice`, `PulaarConjugation`, `PulaarAudio`, complétées (rang, voix admises, transitivité) | elles existent, sont vides et attendent une source citée. Remplies une fois, elles servent au cours **et** aux fiches du dictionnaire |
| `ArrayField` | `JSONField` seulement | les tests tournent sur SQLite |
| DRF ou Django Ninja | vues JSON Django | aucune dépendance à ajouter pour quelques routes |
| `SUPABASE_SERVICE_KEY` sur Render, bucket `pulaar-audio`, URL signées | bucket `media` et variables `AWS_*` actuels | cette clé contourne toute la sécurité RLS ; `media` accepte déjà l'audio |
| `update_or_create` à chaque déploiement | import unique, puis modification dans l'admin | sinon chaque déploiement efface les corrections des lexicographes |
| Seed dans `fixtures/` | import par l'admin, hors dépôt | dépôt public, droits de la thèse non établis |
| Progression, séries, cartes liées au compte | stockées dans le navigateur en version 1 | aucun compte lecteur n'existe (chantier C1 non construit) |
| SM-2 avec J+1, 3, 7, 15 | paliers fixes 1, 3, 7, 15 | ce ne sont pas les intervalles de SM-2 (1, 6, 15, 38 avec un facteur de 2,5) |
| Certificat, modules verrouillés à 80 % | score conseillé, sans verrou ni certificat | un certificat suppose un contenu validé et une autorité |

Deux points à ne pas oublier :
- le pilote n'ajoute aucune migration à l'app `pulaar` : ses tables sont dans `cours/0001` ;
- l'identifiant de leçon `mase-daɗi` contient un *ɗ* : Django le refuse.

## 4. Moteur : résultats du banc d'essai

Script : `banc_moteur_pulaar.py`. Il compare les règles du §4.3 aux formes citées par le dossier et par le seed.

| Groupe | À la lettre | Avec les 3 conditions |
|---|---|---|
| Formes du dossier (leçons 3.3 à 4.1) | 7 / 16 | 16 / 16 |
| Paradigme de *ɓil-* | 12 / 19 | 19 / 19 |
| Infinitifs des phonèmes | 24 / 32 | 32 / 32 |
| Vecteurs du seed | 10 / 12 | 11 / 12 |
| **Total** | **53 / 79** | **78 / 79** |

**Conditions ajoutées** (la 1 est confirmée ; les 2 et 3 restent à vérifier dans la thèse, chap. IV.3 et V) :
1. La voyelle qui suit immédiatement la racine ne tombe pas (*ɓilata*, pas *ɓilta*). **Confirmé** par les phrases du dictionnaire d'Oumar Bah (*arata* 6 fois, *nanataa*, *ɓurata*, *welataa*) et par le *Précis* d'Abdourahmane Diallo (*arata*, *hoolotaako*). Après un suffixe, elle tombe bien : *battintaa*, *moƴƴinta*, *teddintaa*, *winndirtee*.
2. La négation *aa* s'abrège devant *noo* (*ɓilanooki*).
3. La chute des voyelles s'applique avant l'abrègement des voix et l'ajout du *u* (*salagol*, pas *salgol*).

**Les deux « contradictions » signalées d'abord n'en sont pas** (vérifié le 2026-12-16 chez Oumar Bah) :
- *ɓilintaa* et *welnata* suivent la même règle. Ce qui change est propre à chaque racine : le causatif est *-in-* après *ɓil-*, *-n-* après *wel-*. À noter racine par racine.
- *ɗaan-* : la gémination du seed est juste au Fuuta Jaloo (*ɗanningol*, p. 106, renvoie à *ɗaanagol* « dormir »). C'est le vecteur *ɗaaninkinorgol* du seed qui est à revoir. Au Fuuta Tooro, Abuu Sih distingue *ɗaaninde* « faire dormir » et *ɗanninde* « emmener quelqu'un à l'étranger » : une même forme ne se transpose pas d'une variété à l'autre.

**Autres manques** :
- Aucun vecteur valide ne teste la négation ni le prétérit : les leçons 3.3 à 3.5 ne sont pas couvertes, alors que c'est là que les règles échouent.
- L'erratum n° 5 remplace un « ? » de l'auteur par « incompatible » (réciproque sur base intransitive). Ce n'est pas une coquille : c'est son jugement. Garder « douteux », et ne pas en faire une question notée.
- Le réciproque a deux formes, *-indir-* (*anndindir-*) et *-ondir-* (*jokkondiral*, Oumar Bah p. 221 ; 136 mots en *-ondir-* relevés en base). Le moteur ne connaît que la première, alors que le titre du module 2 emploie la seconde.

**Décision proposée** : le moteur reste un outil interne. Il propose, on compare à la source, tu valides. Le public ne voit que des formes attestées (source et page) ou validées par toi. Le « laboratoire » fonctionne donc sur une liste fermée. C'est déjà la règle de `PulaarConjugation` : aucun paradigme deviné.

## 5. Terminologie

La colonne « Ministère » vient de la terminologie *Lecture Pour Tous* (MEN Guinée, 2020), déjà en base (source 4).

| Français | Dossier | Ministère | Constat |
|---|---|---|---|
| nom, mot, racine, suffixe | innde, helmere, ɗaɗol, jokkere caggal | identiques | à garder |
| verbe | gollal | baɗal | *gollal* a ce sens chez Oumar Bah (p. 160) **et** Abuu Sih : le terme de Gemini est mieux attesté que celui du ministère. À choisir |
| adjectif | ciftinoowal | sifaa | terme du dossier non trouvé |
| affixe | jokkere | jokkel | *jokkere* = jointure chez Abuu Sih |
| radical | tuugnorgal | — | en base : appui, personne de confiance |
| consonne | maasngo | alkulal muumal | confirmé par Oumar Bah (p. 10) ; terme du dossier non trouvé |
| voyelle | masal | laaɓngal | Oumar Bah : *alkulal laaɓungal* (p. 10). *Masal* désigne le signe des voyelles en écriture arabe (p. 286) |
| syllabe | taƴre helmere | hijjere | — |
| accompli / inaccompli | timmuɗo / timmaani | timmal ; *baastimmal* cité en exemple | termes du dossier non trouvés |
| négation | yeddere | jeddal | terme du dossier non trouvé |
| impératif | yamirde | jamirgol, jamiral | *yamirde* est le verbe « ordonner » |
| marque de classe | maantoode dummbunnde | maande fedde innde | terme du dossier non trouvé |
| voix, épenthèse, noms des dérivatifs | daande gollal, naatnal, waɗnoore… | — | à créer par toi, ou à laisser en français |

« Non trouvé » veut dire absent de nos sources, pas faux. **Par défaut** : le terme du ministère quand il existe, sinon le français.

À corriger aussi : *dabbe* → *daɓɓe* (leçon 0.1), *daanin-* → *ɗaanin-* (leçon 2.1), « Fuuta Jalon » → « Fuuta Jaloo ».

## 6. Source, variété, droits

- **Variété** : l'auteur dit décrire d'abord son propre parler, puis celui de Tougué. Le cours est donc un cours de **pular du Fuuta Jaloo**, pas de « pulaar standardisé ». Le mode « STD » par défaut n'a d'ailleurs aucune forme dans le seed.
- **Colonne Fuuta Tooro** : 18 des 32 exemples se retrouvent dans le dictionnaire d'Abuu Sih, 14 non. N'afficher que les formes attestées.
- **Droits** : thèse de 1992 (Université Mohammed V, Rabat), aucune licence vue. Les règles de grammaire se citent et se réexpliquent avec nos mots et nos exemples. Pour reprendre des tableaux ou des séries d'exemples, demander l'accord de l'auteur. La source entre en « à vérifier », comme les autres. Je ne suis pas juriste.
- **Onglet « Linguiste »** : un résumé avec renvoi à la page, pas la copie de la formalisation.

## 7. Pour qui ?

Le dossier ne le dit pas, et c'est la question qui change tout. Dans ce parcours, le premier dialogue arrive au module 5, après la phonologie : un débutant abandonnera avant. En revanche, il convient à **quelqu'un qui parle déjà pulaar et veut le lire, l'écrire et le comprendre**. C'est aussi le public qui peut ensuite enrichir le dictionnaire.

**Par défaut** : ce public-là. Un cours pour débutants serait un autre parcours, qui commence par les salutations.

## 8. Lots

| Lot | Contenu | Terminé quand |
|---|---|---|
| **L0 Données** | seed corrigé (§9), conditions du §4 vérifiées dans la thèse, termes choisis | vecteur *ɗaaninkinorgol* tranché ; conditions 2 et 3 sourcées |
| **L1 Pilote** (construit, voir §12) | 3 leçons : voyelles, *ɓ ɗ ƴ '*, les trois voix ; 48 mots à valider et enregistrer | les 3 leçons se font sur un téléphone, score et reprise compris ; chaque forme a une source ou ta validation |
| **L2** | reste des modules 0 et 1 (5 leçons) | 5 personnes ont fini le pilote et leurs retours sont traités |
| **L3** | modules 2 et 3, laboratoire sur liste fermée | chapitres III et IV relus dans le texte |
| **L4** | modules 4 et 5 ; comptes et révisions synchronisées si C1 est fait | — |

**L'audio est le vrai goulot** : zéro enregistrement en base aujourd'hui, aucune voix de synthèse pulaar fiable, et le module 0 ne fonctionne pas sans lui.

## 9. Corrections demandées à Gemini pour le seed

1. Remplacer `mase-daɗi` par un identifiant sans *ɗ* ; corriger *dabbe* en *daɓɓe*.
2. `ɗaan` : garder `GEMIN_SHORTEN` ; corriger le vecteur *ɗaaninkinorgol* ou donner sa page.
3. Noter pour chaque racine la forme de son causatif (*-in-* ou *-n-*).
4. Ajouter la condition 1 du §4 (confirmée). Donner les pages pour les conditions 2 et 3 et l'ordre des règles, ou les réfuter.
5. Préciser quand une obstruante finale devient *y* (*ɓilay*) et quand on ajoute *u* (*dogu*).
6. Ajouter des vecteurs pour la négation et le prétérit aux trois voix ; le seed ne contient aucune donnée sur ces deux marques.
7. Erratum n° 5 : remettre « ? ».
8. Remplacer les termes du §5 ; marquer `[Livre]`, `[Adapté]` ou `[Gemini]` sur chaque libellé pulaar, comme pour les fiches du dictionnaire.
9. `ɓuuɓ` : le sens est bon (Oumar Bah, p. 66 : « se mouiller, être humide, frais »), mais le verbe est intransitif ; le seed le dit transitif.
10. Utiliser une seule clé pour la forme attendue (`expected_pg`), au lieu de deux.
11. Corriger « 22 leçons » en 23.

## 10. Décisions du propriétaire

**Réponse le 2026-12-16 : « GO », donc les trois choix par défaut.**

1. **Public** : locuteurs qui veulent lire et écrire *(défaut)*, ou débutants ?
2. **Termes** : ceux du ministère *(défaut)*, ou ceux de Gemini ?
3. **Voix** : enregistres-tu toi-même les 40 mots du pilote *(défaut)*, ou quelqu'un d'autre ?

## 11. Limites de cette vérification

- De la thèse, je n'ai pu lire que le début, jusqu'à la page 61 (texte numérisé très abîmé, fichier trop lourd pour le connecteur). Les chapitres III à V, d'où viennent les règles, **n'ont pas été relus**.
- Le banc teste la cohérence du dossier avec lui-même, pas la justesse du pulaar.
- Le découpage des formes en morphèmes est le mien.

## 12. Le pilote (2026-12-16)

App `kaloum24_v2/cours`, adresse `/pulaar/cours/`, tables `cours_*`. 48 mots : 42 attestés chez Oumar Bah, 6 chez Abdourahmane Diallo, avec la page. Sens rédigés par nous ; aucune phrase ni tableau repris.

**Règles tenues par le code**
- Une leçon ne peut être publiée que si **tous** ses mots sont validés par une personne. Un mot signalé comme faux remet ses leçons en brouillon.
- Tant que rien n'est publié, le public reçoit une page 404 et le lien « Cours » n'apparaît pas.
- Le laboratoire ne montre que des formes attestées ; une case vide le dit.
- `init_cours` crée les leçons une seule fois et n'écrase jamais une correction.
- Une voix n'est diffusée qu'avec l'accord de la personne (case obligatoire).

**Pages** : accueil, leçon pas à pas (comparer, règle, laboratoire, exercices), révision (1, 3, 7, 15 jours), **Studio** (`/pulaar/cours/studio/`, équipe seulement). Le Studio sert à valider et à enregistrer les mots au téléphone : le son est coupé de ses silences, équilibré et converti en WAV mono (environ 50 Ko par mot). Garder un enregistrement valide le mot. La progression du lecteur reste dans son navigateur.

**Vérifié** : 347 tests du site (dont 26 nouveaux), build et tests du cours sur PostgreSQL 16, parcours complet dans Chrome en format téléphone avec un micro simulé, aucun débordement à 320, 390 et 1 280 px.
**Première séance réelle** (2026-12-16, propriétaire, Chrome sur iPhone) : 8 mots enregistrés ; la voyelle longue y dure environ 3 fois la brève (2,8 à 3,7, lu sur le spectrogramme). Défaut trouvé : le Studio coupait le début des *f* (trop faibles pour le seuil) ; corrigé, le découpage remonte maintenant jusqu'au début de la consonne.
**48 mots enregistrés et validés par le propriétaire** (2026-12-16, 21:31 UTC). Aucun son saturé, *ɓ ɗ ƴ* bien distincts de *b d y*, les trois leçons rejouées en visiteur sur une copie locale : 11 sur 11 dans chacune. À refaire si possible, sans bloquer : *fetere, feetere, finugol, fiinugol, foofugol*, enregistrés avant la correction du Studio.
**Pas vérifié** : Android, l'application Safari.

**Pour ouvrir au public** : passer les 48 mots au Studio, puis publier chaque leçon dans l'admin (« Cours de pulaar », « Leçons »).

## 13. Le livre aux 33 leçons (2026-12-17, accord du propriétaire)

Le propriétaire signale que le cours doit compter « près de 35 leçons », d'après un livre de son Drive. Le seul qui corresponde en pular du Fuuta Jaloo : **Abdourahmane Diallo, *Précis de grammaire et de lexique du peul du Fouta Djallon*, ILCAA, Tokyo, 2015**, 33 leçons, 416 pages.

- **Structure d'une leçon du livre** : texte ou dialogue de la vie courante, grammaire, exercices, vocabulaire. Trois niveaux : leçons 1 à 12, 13 à 22, 23 à 33.
- **Ce qui change** : le cours part maintenant des salutations et de la vie courante, donc il s'ouvre aussi aux débutants. Le plan en 23 leçons du §2 (thèse de M. S. Diallo) devient une partie « Aller plus loin ».
- **Droits** : « All rights reserved ». Les points de grammaire se réexpliquent avec nos mots et la page citée. Les dialogues, textes, traductions et exercices **ne se recopient pas** sans accord écrit de l'éditeur.

## 14. Niveau 1 : leçons 2 à 12 (nuit du 2026-12-16 au 17)

Le propriétaire a demandé d'avancer pendant la nuit ; il corrige le lendemain. **Tout est en brouillon, invisible au public.**

| Livre | Leçon du cours | Adresse (`/pulaar/cours/lecon/…/`) |
|---|---|---|
| 1 | Voyelles brèves et longues ; Les lettres à crochet et l'apostrophe *(pilote)* | `voyelles-breves-et-longues`, `lettres-a-crochet-et-apostrophe` |
| 2 | Saluer et dire son nom | `saluer-et-dire-son-nom` |
| 3 | Prendre des nouvelles | `prendre-des-nouvelles` |
| 4 | Recevoir quelqu'un | `recevoir-quelqu-un` |
| 5 | Dire ce que tu cherches | `dire-ce-que-tu-cherches` |
| 6 | Compter et discuter un prix | `compter-et-discuter-un-prix` |
| 7 | Avoir et partager | `avoir-et-partager` |
| 8 | Raconter ce qui s'est passé ; Les trois voix du verbe *(pilote)* | `raconter-ce-qui-s-est-passe`, `les-trois-voix-du-verbe` |
| 9 | Les jours et les projets | `les-jours-et-les-projets` |
| 10 | L'heure et la journée | `l-heure-et-la-journee` |
| 11 | Vouloir, pouvoir, devoir | `vouloir-pouvoir-devoir` |
| 12 | Les métiers | `les-metiers` |

**328 fiches nouvelles** : 189 mots et 139 phrases.
- Chaque **mot** cite l'ouvrage et la page où il est attesté. Les pages ont été contrôlées une par une par un script contre le texte des deux ouvrages.
- Chaque **phrase** est écrite pour le cours par l'IA, sur une tournure attestée dont la page est notée (« modèle : Diallo p. 7 »). Elle ne cite jamais un livre comme source, et **reste à valider** par le propriétaire.
- **14 phrases contiennent une forme conjuguée qui n'a été relevée telle quelle dans aucun des deux ouvrages** : elles portent « (forme construite) » et sont à vérifier en premier. Ce sont *ɗaɓɓataa, jannguɗaa, ɗuytee, waɗuɗaa, soodaali, saaƴii, yewtii, jooɗaaki, nodday, finataa, finata, sulmoto, yejjitude, wakkiloto*.
- Une première version de quatre dialogues (leçons 2, 3, 5 et 6) suivait de trop près ceux du livre : ils ont été réécrits. Deux phrases courantes restent identiques à des exemples du livre : *Kori ɓeynguure nden no e jam?* (p. 12) et *Ko honɗun woni golle maa?* (p. 62).

**L'outil**
- Bloc « dialogue » : écoute ligne par ligne ou en entier, bouton « Cacher le français ».
- Deux exercices de plus : trouver la bonne réponse à une phrase, remettre les mots dans l'ordre.
- **Relecture** (`/pulaar/cours/studio/lecon/<adresse>/`) : toute la leçon sur une page, « Juste » ou « Corriger » par ligne, puis « Tout le reste est juste ». Une phrase se réécrit sur place ; pour un mot, seul le sens se corrige (sa forme est liée à une page).
- Une phrase corrigée est validée, et l'ancienne voix est retirée. Un exercice devenu impossible après une correction est masqué.
- Le Studio accepte 12 secondes pour une phrase, 6 pour un mot, et range les fiches par leçon.
- Données : `cours/data/niveau1.json`, chargé par `init_cours` après `pilote.json`. Une leçon déjà créée n'est jamais modifiée.

**État au 2026-12-17, 3 h UTC** : PR n° 20 ouverte, contrôles GitHub verts, mise à jour répétée sur PostgreSQL 16 à partir de l'état de la production (48 mots validés, 48 voix et un titre corrigé conservés). **Pas encore fusionnée ni en ligne** : la fusion dans la branche de production attend le « go » du propriétaire.

**Leçons 13 à 22** : écrites sur la branche `agent/cours-niveau-2` (10 leçons, 127 mots, 125 phrases, dont 18 avec une forme construite), module « Expliquer et raconter ». Elles restent hors production exprès : les corrections du niveau 1 (orthographe, tournures préférées) leur seront appliquées avant de les montrer.

| Livre | Leçon | Livre | Leçon |
|---|---|---|---|
| 13 | Donner une consigne | 18 | Autrefois et maintenant |
| 14 | Trouver son chemin | 19 | Qui fait quoi ? |
| 15 | Se préparer pour un baptême | 20 | Ce qu'on est en train de faire |
| 16 | Comparer | 21 | Ce qui s'était passé |
| 17 | Dire où tu as mal | 22 | Choisir |

**Reste à faire** : « go » pour la PR n° 20, correction par le propriétaire, voix, publication ; puis niveau 2 ; puis leçons 23 à 33.

## 15. Avancement au 2026-12-22 (PR #35 à #40)

L'ensemble du parcours grammatical en **33 leçons** (*Précis*, A. Diallo 2015) est désormais intégré en brouillon et déployé sur Render + Supabase (`qlkeieckyhvpjmyzuwjk`) :

| PR | Commit | Contenu |
|---|---|---|
| **#35** | `24c6dc2` | Pont bidirectionnel `Cours ↔ Dictionnaire ↔ Racine` (`_attacher_dictionnaire`, bloc *« Dans le cours »* sur `terme.html`, zéro migration) |
| **#36** | `62c832c` | Exercices dynamiques `/pulaar/cours/entrainer/` tirés du dictionnaire (filtre par domaine `entry.domain` + `PulaarSenseDomain` ou par racine `?racine=<pk>-<slug>`, modes `mix`/`sens`/`mot`/`ecrire`, longueurs `5`/`10`/`15`, réutilise `K24Jeu`) |
| **#37** | `68e7921` | **Feccere 4** (`cours/data/niveau2.json`, module `maitriser-la-grammaire`, Jaŋɗe 13–22 : **10 leçons**, **96 nouveaux mots**, source `AD`/`K24`, zéro texte recopié) |
| **#38** | `dcefa6d` | **Feccere 5** (`cours/data/niveau3.json`, module `extensions-et-phrases`, Jaŋɗe 23–33 : **11 leçons**, **73 nouveaux mots**, extensions verbales et subordonnées) |
| **#39** | `c1c5175` | **Feccere 6** (`/pulaar/cours/memento/`, tableaux de synthèse : pronoms personnels, alternance consonantique, extensions verbales, idéophones, grands nombres) |
| **#40** | `acfc28c` | Recherche dictionnaire : rang `2` *« autre forme exacte »* placé avant *« contient »* (ex. `ndiyan` → `Ndiyam` en tête sur `/pulaar/` et `/pulaar/api/suggest/`) |

**État vérifié en production (`2026-12-22`)** :
- **Routes HTTP `200`** : `/pulaar/`, `/pulaar/racines/`, `/pulaar/api/suggest/?q=am`, `/pulaar/cours/entrainer/`, `/pulaar/cours/memento/`.
- **Supabase `cours_*`** : **4 modules** (`sons-et-ecriture` 2, `se-debrouiller` 12, `maitriser-la-grammaire` 10, `extensions-et-phrases` 11), **35 leçons** (toutes `brouillon`), **545 mots & phrases**, **271 exercices**.
- **Rapprochement Feccere 7 (*Kelmeendi Mawndi*)** : lecture seule (`1 379` entrées → `977` déjà présentes après normalisation `ny→ñ` et `-ugol/-agol/-egol/-irgol`, `402` absentes ; `source_id = 7` reste `to_check`). **9 variantes nasales Fuuta Jaloo** rattachées dans `pulaar_pulaarentryvariant` (`6158–6164` en `variant`, `6165–6166` en `agreement`).

**Orthographe** : `ɲ` harmonisé en **`ñ`** dans les lots `niveau2.json`, `niveau3.json` et le mémento pour cohérence avec le clavier virtuel de `jeu.js` et le dictionnaire.

**Reste à faire** :
- Redéployer Render pour mettre en ligne la PR **#40** (`acfc28c`).
- Relecture humaine, validation et enregistrement audio des leçons encore en `brouillon` au Studio avant publication.
- Resynchroniser le miroir Confluence (non accessible depuis cet environnement).
- Anciennes branches `origin/agent/cours-niveau-2` et `origin/agent/cours-niveau-3` à archiver/supprimer après arbitrage du propriétaire (non fusionnées dans `feat/kaloum24-v2-render`).
