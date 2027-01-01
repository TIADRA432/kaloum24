#!/usr/bin/env bash
# Build Render : dépendances, statiques, migrations Supabase, structure du site.
# Les migrations sont dans le BUILD : un échec bloque le déploiement et l'ancienne
# version reste en ligne. Toutes les commandes sont idempotentes.
set -euo pipefail
pip install --upgrade pip
pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate --noinput
python manage.py init_kaloum24
python manage.py seed_pulaar
python manage.py init_cours || echo "init_cours : échec ignoré, le site reste en ligne"
python manage.py init_pandialectal || echo "init_pandialectal : échec ignoré, le site reste en ligne"
python manage.py seed_pandialectal_lot2 || echo "seed_pandialectal_lot2 : échec ignoré, le site reste en ligne"
python manage.py seed_pandialectal_lot3 || echo "seed_pandialectal_lot3 : échec ignoré, le site reste en ligne"
python manage.py seed_pandialectal_lot5 || echo "seed_pandialectal_lot5 : échec ignoré, le site reste en ligne"
python manage.py seed_pandialectal_lot6 || echo "seed_pandialectal_lot6 : échec ignoré, le site reste en ligne"
python manage.py init_galerie || echo "init_galerie : échec ignoré, le site reste en ligne"
python manage.py publier_articles || echo "publier_articles : échec ignoré, le site reste en ligne"
python manage.py importer_prix_pam || echo "importer_prix_pam : échec ignoré, le site reste en ligne"
python manage.py importer_change_bcrg || echo "importer_change_bcrg : échec ignoré, le site reste en ligne"
python manage.py importer_horus_wfp --pays GIN,SEN,MLI,CIV,SLE || echo "importer_horus_wfp : échec ignoré, le site reste en ligne"
python manage.py importer_change_regional || echo "importer_change_regional : échec ignoré, le site reste en ligne"
python manage.py importer_horus_mondial --source pink_sheet_xlsx --depuis 2022 || echo "importer_horus_mondial : échec ignoré, le site reste en ligne"
python manage.py calculer_peoa_et_alertes --init-compositions || echo "calculer_peoa_et_alertes : échec ignoré, le site reste en ligne"
python manage.py collecter_marches || echo "collecter_marches : échec ignoré, le site reste en ligne"
python manage.py initialiser_observatoire || echo "initialiser_observatoire : échec ignoré, le site reste en ligne"
python manage.py hypertextualiser || echo "hypertextualiser : échec ignoré, le site reste en ligne"
python manage.py verifier_dictionnaire || echo "verifier_dictionnaire : violations signalées (voir ci-dessus), le site reste en ligne"
python manage.py galerie_formats || echo "galerie_formats : échec ignoré, le site reste en ligne"
