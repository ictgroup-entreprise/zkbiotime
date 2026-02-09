"""
Student Attendance Sync Script
Synchronizes student punches from ZKBioTime to remote DB.
Tables: horaire_presence, prestation
"""
import mysql.connector
import re
from datetime import datetime, timedelta

# ─── CONFIG ──────────────────────────────────────────────────────────
LOCAL_DB_CONFIG = {
    'host': '127.0.0.1', 'port': 3306,
    'user': 'link2ictgroup', 'password': 'ictgroupuser123#',
    'database': 'db_zkbiotime'
}

REMOTE_DB_CONFIG = {
    'host': '217.154.9.31',
    'user': 'link2ictgroup', 'password': 'ictgroupuser123',
    'database': 'db_rdc_enf'
}

ID_ANNEE = 5  # Current academic year

STUDENT_PATTERN = re.compile(r'^ENF-\d{2}-\d+$')  # ENF-xx-xxxxx

# ─── HELPERS ─────────────────────────────────────────────────────────
def get_local_connection():
    return mysql.connector.connect(**LOCAL_DB_CONFIG)

def get_remote_connection():
    return mysql.connector.connect(**REMOTE_DB_CONFIG)

def parse_xhy(t_str):
    """Parse time string like '8h00' or '14h30' to timedelta."""
    try:
        parts = t_str.strip().split('h')
        return timedelta(hours=int(parts[0]), minutes=int(parts[1]))
    except:
        return None

def parse_date_dmy(d_str):
    """Parse date like '09-02-2026' (DD-MM-YYYY) to date object."""
    try:
        return datetime.strptime(d_str.strip(), '%d-%m-%Y').date()
    except:
        return None

def today_str_dmy():
    """Return today's date in DD-MM-YYYY format for horaire matching."""
    return datetime.now().strftime('%d-%m-%Y')

# ─── MAIN SYNC ───────────────────────────────────────────────────────
def sync_student_attendance():
    print(f"[{datetime.now()}] Starting Student Attendance Sync...")
    
    try:
        remote_conn = get_remote_connection()
        remote_cur = remote_conn.cursor(dictionary=True)
        local_conn = get_local_connection()
        local_cur = local_conn.cursor(dictionary=True)

        today = datetime.now().date()
        today_dmy = today_str_dmy()
        now_td = timedelta(hours=datetime.now().hour, minutes=datetime.now().minute,
                           seconds=datetime.now().second)

        # ── STEP 1: Fetch today's scheduled slots from horaire ──
        remote_cur.execute("""
            SELECT id_horaire, id_cours, date, debut, fin,
                   id_campus, id_faculte, id_departement, id_filiere, 
                   id_classe, jourSoir, groupe
            FROM horaire 
            WHERE date = %s
        """, (today_dmy,))
        slots = remote_cur.fetchall()
        print(f"  Found {len(slots)} scheduled slots for today ({today_dmy}).")

        if not slots:
            print("  No slots today. Done.")
            local_conn.close()
            remote_conn.close()
            return

        # ── STEP 2: Cache student matricules → id_etudiant ──
        remote_cur.execute("SELECT id_etudiant, matricule FROM etudiant")
        etudiant_map = {}  # matricule → id_etudiant
        for row in remote_cur.fetchall():
            if row['matricule']:
                etudiant_map[str(row['matricule']).strip()] = row['id_etudiant']
        print(f"  Cached {len(etudiant_map)} students.")

        # ── STEP 3: Cache ZK student punches for today ──
        # Get all student punches (ENF-xx-xxxxx) for today
        local_cur.execute("""
            SELECT e.emp_code, t.punch_time, t.terminal_sn
            FROM iclock_transaction t
            JOIN personnel_employee e ON t.emp_id = e.id
            WHERE DATE(t.punch_time) = %s
            ORDER BY t.punch_time ASC
        """, (today,))
        
        # Group punches by emp_code
        student_punches = {}  # emp_code → [(punch_time, terminal_sn), ...]
        for row in local_cur.fetchall():
            code = str(row['emp_code']).strip()
            if STUDENT_PATTERN.match(code):
                if code not in student_punches:
                    student_punches[code] = []
                student_punches[code].append((row['punch_time'], row['terminal_sn']))
        
        print(f"  Found punches for {len(student_punches)} students today.")

        presence_count = 0
        prestation_count = 0

        # ── STEP 4: Process each slot ──
        for slot in slots:
            h_id = slot['id_horaire']
            h_cours = slot['id_cours']
            h_debut = parse_xhy(slot['debut'])
            h_fin = parse_xhy(slot['fin'])
            
            if not h_debut or not h_fin:
                print(f"  SKIP slot {h_id}: invalid debut/fin ({slot['debut']}/{slot['fin']})")
                continue

            # Class keys for matching
            class_keys = {
                'id_campus': slot['id_campus'],
                'id_faculte': slot['id_faculte'],
                'id_departement': slot['id_departement'],
                'id_filiere': slot['id_filiere'],
                'id_classe': slot['id_classe'],
                'jourSoir': slot['jourSoir'] or '',
                'groupe': slot['groupe'] or ''
            }

            # ── STEP 4a: Find enrolled students for this class ──
            remote_cur.execute("""
                SELECT DISTINCT ei.id_etudiant, ei.isDelegue
                FROM etudiant_inscription ei
                WHERE ei.id_annee = %s
                  AND ei.id_campus = %s
                  AND ei.id_faculte = %s
                  AND ei.id_departement = %s
                  AND ei.id_filiere = %s
                  AND ei.id_classe = %s
                  AND ei.jourSoir = %s
                  AND ei.groupe = %s
            """, (ID_ANNEE,
                  class_keys['id_campus'], class_keys['id_faculte'],
                  class_keys['id_departement'], class_keys['id_filiere'],
                  class_keys['id_classe'], class_keys['jourSoir'],
                  class_keys['groupe']))
            
            enrolled = remote_cur.fetchall()
            if not enrolled:
                continue

            # Find delegue for prestation
            delegue_id = 0
            enrolled_ids = set()
            for e in enrolled:
                enrolled_ids.add(e['id_etudiant'])
                if e['isDelegue'] == 1 and delegue_id == 0:
                    delegue_id = e['id_etudiant']

            # ── STEP 4b: Get teacher from attribution_cours ──
            remote_cur.execute("""
                SELECT id_personnel FROM attribution_cours
                WHERE id_cours = %s
                  AND id_campus = %s AND id_faculte = %s
                  AND id_departement = %s AND id_filiere = %s
                  AND id_classe = %s AND jourSoir = %s AND groupe = %s
                  AND id_annee = %s
                LIMIT 1
            """, (h_cours,
                  class_keys['id_campus'], class_keys['id_faculte'],
                  class_keys['id_departement'], class_keys['id_filiere'],
                  class_keys['id_classe'], class_keys['jourSoir'],
                  class_keys['groupe'], ID_ANNEE))
            
            teacher_row = remote_cur.fetchone()
            id_personnel = teacher_row['id_personnel'] if teacher_row else 0

            # ── STEP 4c: Match punches to this slot ──
            # Reverse-lookup: id_etudiant → matricule
            id_to_matricule = {}
            remote_cur.execute("SELECT id_etudiant, matricule FROM etudiant WHERE id_etudiant IN (%s)" %
                               ','.join(str(i) for i in enrolled_ids))
            for row in remote_cur.fetchall():
                if row['matricule']:
                    id_to_matricule[row['id_etudiant']] = str(row['matricule']).strip()

            for eid in enrolled_ids:
                matricule = id_to_matricule.get(eid)
                if not matricule or matricule not in student_punches:
                    continue

                # Check if ANY punch falls within [debut, fin]
                matched_punch = None
                for p_time, p_terminal in student_punches[matricule]:
                    p_td = timedelta(hours=p_time.hour, minutes=p_time.minute,
                                     seconds=p_time.second)
                    if h_debut <= p_td <= h_fin:
                        matched_punch = (p_time, p_terminal)
                        break  # First match is enough

                if matched_punch:
                    p_time, p_terminal = matched_punch
                    
                    # Check duplicate in horaire_presence
                    remote_cur.execute("""
                        SELECT count(*) as cnt FROM horaire_presence
                        WHERE id_horaire = %s AND id_etudiant = %s
                    """, (h_id, eid))
                    if remote_cur.fetchone()['cnt'] == 0:
                        remote_cur.execute("""
                            INSERT INTO horaire_presence
                            (validation, id_horaire, id_etudiant, absent, motif_valable,
                             latitude, longitude, usedPhone, isSelfPlaced)
                            VALUES (1, %s, %s, 0, 0, 0, 0, %s, 1)
                        """, (h_id, eid, str(p_terminal or '')))
                        presence_count += 1

            # ── STEP 4d: Prestation (after slot ends) ──
            if now_td > h_fin:
                # Check duplicate
                remote_cur.execute("""
                    SELECT count(*) as cnt FROM prestation
                    WHERE id_horaire = %s
                """, (h_id,))
                if remote_cur.fetchone()['cnt'] == 0:
                    remote_cur.execute("""
                        INSERT INTO prestation
                        (validation, heureD, heureF, id_horaire, id_etudiant, id_personnel)
                        VALUES (1, %s, %s, %s, %s, %s)
                    """, (slot['debut'], slot['fin'], h_id, delegue_id, id_personnel))
                    prestation_count += 1

        # Commit all
        if presence_count > 0 or prestation_count > 0:
            remote_conn.commit()
        
        print(f"  Sync Complete: {presence_count} presences, {prestation_count} prestations inserted.")

        local_conn.close()
        remote_conn.close()

    except Exception as e:
        print(f"  ERROR: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    sync_student_attendance()
