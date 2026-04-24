import os
from datetime import datetime
import statistics
import psycopg2
from psycopg2.extras import RealDictCursorfrom flask import Flask, request, jsonify, render_template, send_from_directory
from flask_cors import CORS
import sqlite3
import os
from datetime import datetime
import statistics
DATABASE_URL = os.environ.get('DATABASE_URL', '')
app = Flask(__name__, static_folder='static', template_folder='templates')
CORS(app)

DB_PATH = 'santecam.db'

# ─────────────────────────────────────────
#  INITIALISATION DE LA BASE DE DONNÉES
# ─────────────────────────────────────────
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS cas (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            prenom          TEXT NOT NULL,
            nom             TEXT NOT NULL,
            age             INTEGER NOT NULL,
            sexe            TEXT NOT NULL,
            profession      TEXT,
            region          TEXT NOT NULL,
            ville           TEXT,
            maladie         TEXT NOT NULL,
            date_consult    TEXT NOT NULL,
            gravite         INTEGER DEFAULT 5,
            symptomes       TEXT,
            traitement      TEXT,
            hospitalisation TEXT,
            observations    TEXT,
            created_at      TEXT DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()

# ─────────────────────────────────────────
#  ROUTES PAGES
# ─────────────────────────────────────────
@app.route('/')
def index():
    return send_from_directory('.', 'index.html')

@app.route('/dashboard')
def dashboard():
    return send_from_directory('.', 'dashboard.html')

# ─────────────────────────────────────────
#  API — ENREGISTRER UN CAS
# ─────────────────────────────────────────
@app.route('/api/cas', methods=['POST'])
def ajouter_cas():
    data = request.get_json()

    # Validation côté serveur
    champs_requis = ['prenom', 'nom', 'age', 'sexe', 'region', 'maladie', 'dateConsult']
    for champ in champs_requis:
        if not data.get(champ):
            return jsonify({'success': False, 'message': f'Champ manquant : {champ}'}), 400

    try:
        age = int(data['age'])
        if not (0 <= age <= 120):
            return jsonify({'success': False, 'message': 'Âge invalide'}), 400
    except (ValueError, TypeError):
        return jsonify({'success': False, 'message': 'Âge doit être un nombre'}), 400

    # Convertir la liste de symptômes en chaîne
    symptomes = ', '.join(data.get('symptomes', [])) if isinstance(data.get('symptomes'), list) else ''

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        INSERT INTO cas
            (prenom, nom, age, sexe, profession, region, ville,
             maladie, date_consult, gravite, symptomes,
             traitement, hospitalisation, observations)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        data['prenom'].strip(),
        data['nom'].strip(),
        age,
        data['sexe'],
        data.get('profession', ''),
        data['region'],
        data.get('ville', ''),
        data['maladie'],
        data['dateConsult'],
        int(data.get('gravite', 5)),
        symptomes,
        data.get('traitement', ''),
        data.get('hospitalisation', ''),
        data.get('observations', '').strip()
    ))
    conn.commit()
    new_id = c.lastrowid
    conn.close()

    return jsonify({
        'success': True,
        'message': 'Cas enregistré avec succès',
        'id': new_id
    }), 201


# ─────────────────────────────────────────
#  API — LISTE DE TOUS LES CAS
# ─────────────────────────────────────────
@app.route('/api/cas', methods=['GET'])
def liste_cas():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute('SELECT * FROM cas ORDER BY created_at DESC')
    rows = [dict(row) for row in c.fetchall()]
    conn.close()
    return jsonify({'success': True, 'data': rows, 'total': len(rows)})


# ─────────────────────────────────────────
#  API — STATISTIQUES DESCRIPTIVES
# ─────────────────────────────────────────
@app.route('/api/stats', methods=['GET'])
def statistiques():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    # Total des cas
    c.execute('SELECT COUNT(*) as total FROM cas')
    total = c.fetchone()['total']

    if total == 0:
        conn.close()
        return jsonify({'success': True, 'total': 0, 'message': 'Aucune donnée'})

    # ── Statistiques sur l'âge
    c.execute('SELECT age FROM cas')
    ages = [row['age'] for row in c.fetchall()]
    stats_age = {
        'moyenne':  round(statistics.mean(ages), 1),
        'mediane':  round(statistics.median(ages), 1),
        'min':      min(ages),
        'max':      max(ages),
        'ecart_type': round(statistics.stdev(ages), 1) if len(ages) > 1 else 0
    }

    # ── Statistiques sur la gravité
    c.execute('SELECT gravite FROM cas')
    gravites = [row['gravite'] for row in c.fetchall()]
    stats_gravite = {
        'moyenne': round(statistics.mean(gravites), 1),
        'mediane': round(statistics.median(gravites), 1),
        'min':     min(gravites),
        'max':     max(gravites)
    }

    # ── Répartition par sexe
    c.execute('SELECT sexe, COUNT(*) as nb FROM cas GROUP BY sexe')
    repartition_sexe = {row['sexe']: row['nb'] for row in c.fetchall()}

    # ── Maladies les plus fréquentes
    c.execute('SELECT maladie, COUNT(*) as nb FROM cas GROUP BY maladie ORDER BY nb DESC LIMIT 10')
    maladies = [{'maladie': row['maladie'], 'nombre': row['nb']} for row in c.fetchall()]

    # ── Répartition par région
    c.execute('SELECT region, COUNT(*) as nb FROM cas GROUP BY region ORDER BY nb DESC')
    regions = [{'region': row['region'], 'nombre': row['nb']} for row in c.fetchall()]

    # ── Cas par mois (tendance temporelle)
    c.execute('''
        SELECT strftime('%Y-%m', date_consult) as mois, COUNT(*) as nb
        FROM cas
        GROUP BY mois
        ORDER BY mois
    ''')
    tendance = [{'mois': row['mois'], 'nombre': row['nb']} for row in c.fetchall()]

    # ── Répartition par tranche d'âge
    c.execute('''
        SELECT
            CASE
                WHEN age < 5   THEN '0-4 ans'
                WHEN age < 15  THEN '5-14 ans'
                WHEN age < 25  THEN '15-24 ans'
                WHEN age < 40  THEN '25-39 ans'
                WHEN age < 60  THEN '40-59 ans'
                ELSE '60+ ans'
            END as tranche,
            COUNT(*) as nb
        FROM cas
        GROUP BY tranche
        ORDER BY MIN(age)
    ''')
    tranches_age = [{'tranche': row['tranche'], 'nombre': row['nb']} for row in c.fetchall()]

    # ── Taux d'hospitalisation
    c.execute("SELECT COUNT(*) as nb FROM cas WHERE hospitalisation = 'Oui'")
    hospitalises = c.fetchone()['nb']
    taux_hospit = round((hospitalises / total) * 100, 1) if total > 0 else 0

    # ── Cas aujourd'hui
    aujourd_hui = datetime.now().strftime('%Y-%m-%d')
    c.execute('SELECT COUNT(*) as nb FROM cas WHERE date_consult = ?', (aujourd_hui,))
    cas_aujourd_hui = c.fetchone()['nb']

    conn.close()

    return jsonify({
        'success':        True,
        'total':          total,
        'cas_aujourd_hui': cas_aujourd_hui,
        'stats_age':      stats_age,
        'stats_gravite':  stats_gravite,
        'repartition_sexe': repartition_sexe,
        'maladies':       maladies,
        'regions':        regions,
        'tendance':       tendance,
        'tranches_age':   tranches_age,
        'taux_hospit':    taux_hospit,
        'hospitalises':   hospitalises
    })


# ─────────────────────────────────────────
#  API — SUPPRIMER UN CAS (bonus)
# ─────────────────────────────────────────
@app.route('/api/cas/<int:cas_id>', methods=['DELETE'])
def supprimer_cas(cas_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('DELETE FROM cas WHERE id = ?', (cas_id,))
    conn.commit()
    conn.close()
    return jsonify({'success': True, 'message': f'Cas {cas_id} supprimé'})


# ─────────────────────────────────────────
#  LANCEMENT
# ─────────────────────────────────────────
if __name__ == '__main__':
    init_db()
    print("✅ Base de données initialisée")
    print("🚀 SantéCam démarré sur http://localhost:5000")
    app.run(debug=True, port=5000)
if __name__ == '__main__':
    init_db()
# Initialisation automatique au démarrage
init_db()

if __name__ == '__main__':
    init_db()
    print("✅ Base de données initialisée")
    print("🚀 SantéCam démarré sur http://localhost:5000")
    app.run(debug=True, port=5000)
