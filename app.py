from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import os
from datetime import datetime
import statistics

app = Flask(__name__)
CORS(app)

DATABASE_URL = os.environ.get('DATABASE_URL', '')

def get_db():
    if DATABASE_URL:
        import psycopg2
        from psycopg2.extras import RealDictCursor
        conn = psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)
        return conn, 'pg'
    else:
        import sqlite3
        conn = sqlite3.connect('santecam.db')
        conn.row_factory = sqlite3.Row
        return conn, 'sqlite'

def init_db():
    conn, db_type = get_db()
    c = conn.cursor()
    if db_type == 'pg':
        c.execute('''
            CREATE TABLE IF NOT EXISTS cas (
                id              SERIAL PRIMARY KEY,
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
                created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
    else:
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
    print("✅ Base de données initialisée")

init_db()

@app.route('/')
def index():
    return send_from_directory('.', 'index.html')

@app.route('/dashboard')
def dashboard():
    return send_from_directory('.', 'dashboard.html')

@app.route('/api/cas', methods=['POST'])
def ajouter_cas():
    data = request.get_json()
    champs_requis = ['prenom', 'nom', 'age', 'sexe', 'region', 'maladie', 'dateConsult']
    for champ in champs_requis:
        if not data.get(champ):
            return jsonify({'success': False, 'message': f'Champ manquant : {champ}'}), 400
    try:
        age = int(data['age'])
        if not (0 <= age <= 120):
            return jsonify({'success': False, 'message': 'Age invalide'}), 400
    except (ValueError, TypeError):
        return jsonify({'success': False, 'message': 'Age doit etre un nombre'}), 400

    symptomes = ', '.join(data.get('symptomes', [])) if isinstance(data.get('symptomes'), list) else ''
    conn, db_type = get_db()
    c = conn.cursor()
    if db_type == 'pg':
        c.execute('''INSERT INTO cas (prenom,nom,age,sexe,profession,region,ville,maladie,date_consult,gravite,symptomes,traitement,hospitalisation,observations)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id''',
            (data['prenom'].strip(),data['nom'].strip(),age,data['sexe'],data.get('profession',''),
             data['region'],data.get('ville',''),data['maladie'],data['dateConsult'],
             int(data.get('gravite',5)),symptomes,data.get('traitement',''),
             data.get('hospitalisation',''),data.get('observations','').strip()))
        new_id = c.fetchone()['id']
    else:
        c.execute('''INSERT INTO cas (prenom,nom,age,sexe,profession,region,ville,maladie,date_consult,gravite,symptomes,traitement,hospitalisation,observations)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
            (data['prenom'].strip(),data['nom'].strip(),age,data['sexe'],data.get('profession',''),
             data['region'],data.get('ville',''),data['maladie'],data['dateConsult'],
             int(data.get('gravite',5)),symptomes,data.get('traitement',''),
             data.get('hospitalisation',''),data.get('observations','').strip()))
        new_id = c.lastrowid
    conn.commit()
    conn.close()
    return jsonify({'success': True, 'message': 'Cas enregistre avec succes', 'id': new_id}), 201

@app.route('/api/cas', methods=['GET'])
def liste_cas():
    conn, db_type = get_db()
    c = conn.cursor()
    c.execute('SELECT * FROM cas ORDER BY created_at DESC')
    rows = [dict(row) for row in c.fetchall()]
    conn.close()
    return jsonify({'success': True, 'data': rows, 'total': len(rows)})

@app.route('/api/stats', methods=['GET'])
def statistiques():
    conn, db_type = get_db()
    c = conn.cursor()
    c.execute('SELECT COUNT(*) as total FROM cas')
    row = c.fetchone()
    total = row['total'] if db_type == 'pg' else row[0]
    if total == 0:
        conn.close()
        return jsonify({'success': True, 'total': 0})

    c.execute('SELECT age FROM cas')
    ages = [r['age'] if db_type == 'pg' else r[0] for r in c.fetchall()]
    stats_age = {'moyenne': round(statistics.mean(ages),1), 'mediane': round(statistics.median(ages),1),
                 'min': min(ages), 'max': max(ages),
                 'ecart_type': round(statistics.stdev(ages),1) if len(ages)>1 else 0}

    c.execute('SELECT gravite FROM cas')
    gravites = [r['gravite'] if db_type == 'pg' else r[0] for r in c.fetchall()]
    stats_gravite = {'moyenne': round(statistics.mean(gravites),1), 'mediane': round(statistics.median(gravites),1),
                     'min': min(gravites), 'max': max(gravites)}

    c.execute('SELECT sexe, COUNT(*) as nb FROM cas GROUP BY sexe')
    repartition_sexe = {(r['sexe'] if db_type=='pg' else r[0]): (r['nb'] if db_type=='pg' else r[1]) for r in c.fetchall()}

    c.execute('SELECT maladie, COUNT(*) as nb FROM cas GROUP BY maladie ORDER BY nb DESC LIMIT 10')
    maladies = [{'maladie': r['maladie'] if db_type=='pg' else r[0], 'nombre': r['nb'] if db_type=='pg' else r[1]} for r in c.fetchall()]

    c.execute('SELECT region, COUNT(*) as nb FROM cas GROUP BY region ORDER BY nb DESC')
    regions = [{'region': r['region'] if db_type=='pg' else r[0], 'nombre': r['nb'] if db_type=='pg' else r[1]} for r in c.fetchall()]

    if db_type == 'pg':
        c.execute("SELECT TO_CHAR(date_consult::date,'YYYY-MM') as mois, COUNT(*) as nb FROM cas GROUP BY mois ORDER BY mois")
    else:
        c.execute("SELECT strftime('%Y-%m',date_consult) as mois, COUNT(*) as nb FROM cas GROUP BY mois ORDER BY mois")
    tendance = [{'mois': r['mois'] if db_type=='pg' else r[0], 'nombre': r['nb'] if db_type=='pg' else r[1]} for r in c.fetchall()]

    c.execute("""SELECT CASE WHEN age<5 THEN '0-4 ans' WHEN age<15 THEN '5-14 ans' WHEN age<25 THEN '15-24 ans'
        WHEN age<40 THEN '25-39 ans' WHEN age<60 THEN '40-59 ans' ELSE '60+ ans' END as tranche,
        COUNT(*) as nb FROM cas GROUP BY tranche ORDER BY MIN(age)""")
    tranches_age = [{'tranche': r['tranche'] if db_type=='pg' else r[0], 'nombre': r['nb'] if db_type=='pg' else r[1]} for r in c.fetchall()]

    c.execute("SELECT COUNT(*) as nb FROM cas WHERE hospitalisation='Oui'")
    r = c.fetchone()
    hospitalises = r['nb'] if db_type=='pg' else r[0]

    aujourd_hui = datetime.now().strftime('%Y-%m-%d')
    if db_type == 'pg':
        c.execute('SELECT COUNT(*) as nb FROM cas WHERE date_consult=%s', (aujourd_hui,))
    else:
        c.execute('SELECT COUNT(*) as nb FROM cas WHERE date_consult=?', (aujourd_hui,))
    r = c.fetchone()
    cas_aujourd_hui = r['nb'] if db_type=='pg' else r[0]
    conn.close()

    return jsonify({'success':True,'total':total,'cas_aujourd_hui':cas_aujourd_hui,
        'stats_age':stats_age,'stats_gravite':stats_gravite,'repartition_sexe':repartition_sexe,
        'maladies':maladies,'regions':regions,'tendance':tendance,'tranches_age':tranches_age,
        'taux_hospit':round((hospitalises/total)*100,1),'hospitalises':hospitalises})

@app.route('/api/cas/<int:cas_id>', methods=['DELETE'])
def supprimer_cas(cas_id):
    conn, db_type = get_db()
    c = conn.cursor()
    if db_type == 'pg':
        c.execute('DELETE FROM cas WHERE id=%s', (cas_id,))
    else:
        c.execute('DELETE FROM cas WHERE id=?', (cas_id,))
    conn.commit()
    conn.close()
    return jsonify({'success': True})

if __name__ == '__main__':
    print("🚀 SantéCam démarré sur http://localhost:5000")
    app.run(debug=True, port=5000)
